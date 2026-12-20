"""Local model workers shared by the Phoenix host. Models load on first use."""

from collections import deque
from contextlib import contextmanager
from http.client import HTTPConnection, HTTPException
import json
import os
import re
from pathlib import Path
from queue import Empty, Queue
import runpy
import secrets
import socket
import subprocess
import sys
from threading import Event, RLock, Thread
from time import monotonic, sleep

if __package__:
    from . import decision
    from .model_process import ProcessTree
    from .repair_workers import RepairTeam
    from .shared_bridge import SharedBridge
else:
    import decision
    from model_process import ProcessTree
    from repair_workers import RepairTeam
    from shared_bridge import SharedBridge


WRITERS = {
    "qwen3.5-2b": "Qwen3.5-2B-Q4_K_M.gguf",
    "gemma4-e2b": "gemma-4-E2B-it-Q4_0.gguf",
    "lfm3-1.7b": "LFM3-1.7B-QAD-Q4_0.gguf",
    "lfm25-350m": "LFM2.5-350M-Q4_K_M.gguf",
}
D1 = "d1-omni-600m"
WORK = {
    "quick": "Greeting, straightforward fact, tiny rewrite, or short routine answer.",
    "standard": "Ordinary explanation, summary, or creative writing with one main task.",
    "deep": "Complex technical reasoning, planning, debugging, or detailed analysis.",
    "split": "Several independent items to analyze or compare before combining the results.",
    "verify": "The user asks to audit, double-check, or independently verify a result or reasoning.",
}
STAFF = {
    "one": "One self-contained fix that one writer can finish.",
    "two": "A writer and an independent check.",
    "three": "A writer and two substantial, independent investigations.",
    "four": "A writer and three independent investigations or reviews, or four explicitly requested workers.",
}
_WORKER_REQUEST = re.compile(
    r"\b(?:use|assign|run|with)\s+(?:a team of\s+)?(?:(up to|at most)\s+)?"
    r"(one|two|three|four|[1-4])\s+(?:(?:local|parallel|independent)\s+)?workers?\b", re.I)
EDIT_SCHEMA = {
    "type": "object", "properties": {k: {"type": "string"} for k in ("path", "old", "new")},
    "required": ["path", "old", "new"], "additionalProperties": False,
}


def _check(cancel):
    if cancel.is_set():
        raise InterruptedError("Cancelled.")


@contextmanager
def _take(lock, cancel):
    while not lock.acquire(timeout=.1):
        _check(cancel)
    try:
        _check(cancel)
        yield
    finally:
        lock.release()


class _Worker:
    """Runs the bundled bridge protocol with bounded waits and diagnostic retention."""

    def __init__(self, app, models, mode, *args):
        env = dict(os.environ, PHOENIX_MODEL_DIR=str(models))
        python = app / "runtime/python/python.exe"
        cmd = [str(python), "-E", "-s", "-B", "-X", "utf8", str(Path(__file__).resolve()),
               mode, str(app), *map(str, args)]
        self.tree = ProcessTree(cmd, app, env)
        self.events = Queue()
        self.errors = deque(maxlen=6)
        self.pid = self.tree.process.pid
        self.sequence = 0
        self.capacity = 0
        Thread(target=self._read, args=(self.tree.process.stdout,), daemon=True).start()
        Thread(target=self._errors, args=(self.tree.process.stderr,), daemon=True).start()

    def _read(self, stream):
        try:
            for line in stream:
                value = json.loads(line)
                if isinstance(value, list) or value.get("kind") != "chunk":
                    self.events.put(value)
        except (OSError, ValueError, AttributeError) as error:
            self.errors.append(str(error))
        finally:
            self.events.put(None)

    def _errors(self, stream):
        try:
            for line in stream:
                if line.strip():
                    self.errors.append(line.strip()[-350:])
        except (ValueError, OSError):
            pass

    def wait(self, kind, cancel, seconds, request_id=None):
        deadline = monotonic() + seconds
        while monotonic() < deadline:
            _check(cancel)
            try:
                event = self.events.get(timeout=.1)
            except Empty:
                continue
            if event is None:
                detail = self.errors[-1] if self.errors else "No diagnostic was returned."
                raise RuntimeError(f"Local model process stopped. {detail}")
            if isinstance(event, list) and kind == "devices":
                return event
            if not isinstance(event, dict):
                raise RuntimeError("Unexpected local model response.")
            if event.get("kind") == "fatal":
                raise RuntimeError(event.get("text") or "Local model startup failed.")
            if request_id is not None and event.get("id") != request_id:
                continue
            if event.get("kind") == "error":
                raise ValueError(event.get("text") or "Local model rejected the request.")
            if event.get("kind") == kind:
                return event
        raise TimeoutError(f"Local model timed out waiting for {kind}.")

    def request(self, job, cancel, seconds):
        _check(cancel)
        self.sequence += 1
        pipe = self.tree.process.stdin
        pipe.write(json.dumps(dict(job, id=self.sequence), ensure_ascii=True) + "\n")
        pipe.flush()
        return self.wait("reply", cancel, seconds, self.sequence)

    def close(self):
        self.tree.close()


class Models:
    def __init__(self, app_dir):
        app = Path(app_dir).resolve()
        for path in (app, app / "App", app / "dist/Phoenix-AI-Portable-win-x64/App"):
            if (path / "runtime/python/python.exe").is_file():
                app = path
                break
        self.app = app
        self.models = app.parent / "Models" if (app / "phoenix-compact.release").is_file() else app / "cache"
        self.bridge = SharedBridge(app)
        self.router = self.writer = None
        self.router_lock, self.writer_lock = RLock(), RLock()
        self.devices = None
        self.writer_model = self.writer_device = None
        self.writer_device_id = None

    def greet(self, text, cancel, emit):
        messages = [{"role": "system", "content": "Your name is Phoenix. Reply to the greeting in one short sentence."},
                    {"role": "user", "content": text}]
        return self.quick(messages, cancel, emit, limit=40)

    def quick(self, messages, cancel, emit, limit=160):
        try:
            _check(cancel)
            job = dict(kind="chat", gatekeeper=True, messages=messages, max_tokens=limit)
            reply = self.bridge.request(job, cancel, lambda event: None, on_dispatch=lambda:
                emit("model", role="gatekeeper", model="lfm25-230m", device="NPU", phase="chat", status="started"))
            answer = reply["response"].strip()
            if not answer:
                raise ValueError("The NPU returned an empty reply.")
            emit("model", role="gatekeeper", model="lfm25-230m", device=reply.get("device") or "NPU",
                 status="completed", generated_tokens=reply.get("generated_tokens"),
                 prompt_tokens=reply.get("prompt_tokens"))
            return answer
        except InterruptedError:
            raise
        except (OSError, RuntimeError, ValueError) as error:
            emit("model", role="gatekeeper", model="lfm25-230m", device="NPU", status="unavailable", detail=str(error))
        return self._complete(messages, cancel, emit, limit=limit, phase="chat")

    def systemone(self, query, cancel, emit):
        _check(cancel)
        return decision.decide(query,lambda payload:self._predict_d1(payload,cancel,emit))

    def warm_router(self):
        # Use the same lock and inference path as a real request. A user request
        # that arrives first already warmed this worker.
        with self.router_lock:
            if self.router is None:
                q = decision.query("Name a city in Italy", ["local", "web"])
                self.systemone(q, Event(), lambda *a, **kw: None)

    def _predict_d1(self, query, cancel, emit):
        with _take(self.router_lock, cancel):
            try:
                if self.router is None:
                    model = self.models / D1 / "d1-omni-600M-Q8_0.gguf"
                    if not model.is_file():
                        raise FileNotFoundError("The local D1 router weights are missing.")
                    self.router = _Worker(self.app, self.models, "router", model)
                    ready=self.router.wait("ready", cancel, 40)
                    self.router.device=ready['device']
                    self.router.server_pid=ready['server_pid']
                    self.router.placement=ready['placement']
                fields=dict(role='router',model=D1,device=self.router.device,pid=self.router.server_pid)
                emit("model", **fields, phase="route", status="started")
                reply = self.router.request({"query": query}, cancel, 25)
                emit("model", **fields, status="completed")
                return dict(reply["result"],device=self.router.device,source='d1')
            except BaseException:
                if self.router:
                    self.router.close()
                    self.router = None
                raise

    def _plan_answers(self, text, cancel, emit, *, repair, autonomy=False):
        questions = {"work": {"type": "choice", "instructions": "Classify the work needed to answer this user request.", "criteria": WORK}}
        if autonomy:
            questions['autonomy'] = dict(type='choice', instructions='Recommend how much guidance the worker needs. Never grant permissions.',
                criteria=dict(guided='Unfamiliar, sensitive or ambiguous task.', assisted='Clear goal with multiple possible steps.',
                              independent='Routine, fully specified task with a checkable answer.'))
        if repair:
            questions["workers"] = {"type": "choice", "instructions": "How many independent workers would be useful, including one writer? Honor explicit team sizes.", "criteria": STAFF}
        try:
            result = self.systemone({"state": text, "questions": questions}, cancel, emit)
            return result["answers"]
        except InterruptedError:
            raise
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            emit("model", role="router", model=D1, device="RTX Vulkan", status="unavailable", detail=str(error))
        return {}

    @staticmethod
    def _choice(answers, key, choices):
        answer = answers.get(key) if isinstance(answers, dict) else None
        if isinstance(answer, dict) and isinstance(answer.get("choice"), str) and answer["choice"] in choices:
            score = answer.get("confidence")
            if isinstance(score, (int, float)) and 0 <= score <= 1:
                return answer["choice"], score
        return None, 0

    def plan_agent(self, text, cancel, emit):
        answers = self._plan_answers(text, cancel, emit, repair=False, autonomy=True)
        intent, confidence = self._choice(answers, 'work', WORK)
        mode, score = self._choice(answers, 'autonomy', ('guided','assisted','independent'))
        return (intent if confidence >= .65 else 'standard', mode if score >= .65 else 'guided')

    def plan(self, text, cancel, emit):
        answers = self._plan_answers(text, cancel, emit, repair=False)
        work, score = self._choice(answers, "work", WORK)
        return work if score >= .65 else "standard"

    def plan_repair(self, text, cancel, emit, *, local_only=False):
        answers = {} if local_only else self._plan_answers(text, cancel, emit, repair=True)
        work, score = self._choice(answers, "work", WORK)
        intent = work if score >= .65 else "standard"
        choice, confidence = self._choice(answers, "workers", STAFF)
        sizes = {name: index for index, name in enumerate(STAFF, 1)}
        native = sizes.get(choice)
        # Staffing is a bounded preference. A majority can pick the team size;
        # device availability and memory still determine how many actually run.
        if native and confidence > .5:
            count, source = native, "D1"
        else:
            count = {"deep": 3, "split": 4, "verify": 2}.get(intent, 1)
            source = "intent fallback"
        requested = None
        match = _WORKER_REQUEST.search(text)
        if match:
            word = match[2].lower()
            requested = int(word) if word.isdigit() else sizes[word]
            capped = bool(match[1])
            if requested < count or (requested > count and not capped):
                count, source = requested, "user limit" if capped else "user request"
        emit("team_plan", intent=intent, work_choice=work, work_confidence=score,
             d1_workers=native, confidence=confidence, requested_workers=requested,
             planned_workers=count, source=source,
             message=f"Repair team: {count} planned ({source}).")
        return intent, count

    def _targets(self, model, cancel):
        if self.devices is None:
            probe = _Worker(self.app, self.models, "vulkan", "--probe")
            try:
                devices = probe.wait("devices", cancel, 29)
            except InterruptedError:
                raise
            except (TimeoutError, RuntimeError):
                devices = []
            finally:
                probe.close()
            self.devices = devices
        weight_mib = (self.models / model / WRITERS[model]).stat().st_size / (1024 * 1024)
        eligible = [d for d in self.devices if d["FreeMiB"] >= weight_mib + 384]
        if eligible:
            gpu = max(eligible, key=lambda d: (not d["Integrated"], d["FreeMiB"]))
            yield gpu["Name"], ["--device", gpu["Id"], "--device-name", gpu["Name"]]
        yield "CPU", ["--cpu"]

    def _load_chat(self, model, placement, context, cancel):
        worker = _Worker(self.app, self.models, "vulkan", model, *placement, "--context-limit", str(context))
        try:
            ready = worker.wait("ready", cancel, 140)
            worker.capacity = ready["capacity"]
            return worker
        except BaseException:
            worker.close()
            raise

    def _repair_resources(self, cancel):
        probe = _Worker(self.app, self.models, "resources")
        try:
            return probe.wait("resources", cancel, 29)
        finally:
            probe.close()

    def _start_writer(self, cancel, emit, cpu_only=False):
        model = next((m for m, filename in WRITERS.items() if (self.models / m / filename).is_file()), None)
        if model is None:
            raise FileNotFoundError("No supported local writer GGUF is installed in Phoenix Models.")
        targets = [("CPU", ["--cpu"])] if cpu_only else self._targets(model, cancel)
        for device, placement in targets:
            _check(cancel)
            emit("model", role="writer", model=model, device=device, status="loading")
            try:
                options = [*placement, "--reasoning-budget", "768"] if model == "qwen3.5-2b" else placement
                worker = self._load_chat(model, options, 8192, cancel)
            except BaseException as error:
                if device == "CPU" or isinstance(error, InterruptedError) or not isinstance(error, (OSError, RuntimeError)):
                    raise
                emit("model", role="writer", model=model, device=device, status="unavailable", detail=str(error))
                continue
            self.writer, self.writer_model, self.writer_device = worker, model, device
            self.writer_device_id = placement[1] if placement[0] == "--device" else "CPU"
            return

    def _complete(self, messages, cancel, emit, limit, schema=None, phase=None, before_retry=None,
                  *, stop=None, require_complete=False, thinking=False):
        with _take(self.writer_lock, cancel):
            if self.writer is None:
                self._start_writer(cancel, emit)
            job = dict(kind="chat", messages=messages, max_tokens=limit)
            if thinking:
                job["thinking"] = True
            if schema is not None:
                job["response_schema"] = schema
            if stop is not None:
                job["stop"] = stop
            if require_complete:
                job["require_complete"] = True

            def request():
                fields = dict(role="writer", model=self.writer_model, device=self.writer_device, pid=self.writer.pid)
                if phase:
                    fields.update(phase=phase, started_s=monotonic())
                    emit("model", **fields, status="started")
                try:
                    reply = self.writer.request(job, cancel, 200)
                    incomplete = require_complete and reply.get("generation_stop") in ("limit", "context")
                    text = reply["response"]
                    if not incomplete and not text.strip():
                        raise ValueError("The local writer returned an empty answer.")
                except BaseException as error:
                    if phase:
                        emit("model", **fields, status="unavailable", usable=False,
                             finished_s=monotonic(), detail=type(error).__name__)
                    raise
                fields.update(device=reply.get("device") or self.writer_device,
                              capacity=reply.get("capacity") or self.writer.capacity)
                if phase:
                    fields["finished_s"] = monotonic()
                if phase or require_complete:
                    fields["usable"] = not incomplete
                for key in ("prompt_tokens", "generated_tokens", "thinking_tokens", "generation_stop", "inference_started_s",
                            "inference_finished_s", "inference_pid"):
                    if key in reply:
                        fields[key] = reply[key]
                emit("model", **fields, status="completed")
                if incomplete:
                    return ""
                return text if require_complete else text.strip()

            try:
                try:
                    return request()
                except (OSError, RuntimeError) as error:
                    if isinstance(error, InterruptedError) or self.writer_device == "CPU":
                        raise
                    self.writer.close()
                    self.writer = None
                    if before_retry:
                        before_retry()
                    if not phase:
                        emit("model", role="writer", model=self.writer_model, device=self.writer_device,
                             status="unavailable", detail=str(error))
                    self._start_writer(cancel, emit, cpu_only=True)
                    return request()
            except BaseException:
                if self.writer:
                    self.writer.close()
                    self.writer = None
                raise

    def complete(self, messages, cancel, emit):
        return self._complete(messages, cancel, emit, 1536, phase="chat")

    def complete_edit(self, messages, cancel, emit):
        return self._complete(messages, cancel, emit, 1536, EDIT_SCHEMA, phase="edit")

    @contextmanager
    def repair_team(self, count, cancel, emit):
        with _take(self.writer_lock, cancel):
            if self.writer is None:
                self._start_writer(cancel, emit)
            team = RepairTeam(self, WRITERS, EDIT_SCHEMA)
            try:
                team.admit(count, cancel, emit)
                yield team
            finally:
                team.close()
                if cancel.is_set() and self.writer:
                    self.writer.close()
                    self.writer = None

    def release_router(self):
        if not self.router_lock.acquire(blocking=False):
            return False
        try:
            if self.router:
                self.router.close()
                self.router = None
            return True
        finally:
            self.router_lock.release()

    def close(self):
        self.bridge.close()
        with self.router_lock:
            if self.router:
                self.router.close()
                self.router = None
        with self.writer_lock:
            if self.writer:
                self.writer.close()
                self.writer = None


def _d1_worker(app, model):
    exe=app / "cache/llama-vulkan/llama-server.exe"
    adapter,name=decision.vulkan_rtx(exe)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    key = secrets.token_hex(32)
    args = [exe, "-m", model, "--device", adapter,
            "-ngl", "99", "--fit", "off", "-c", "4096", "-b", "4096", "-ub", "4096", "-np", "1",
            "--host", "127.0.0.1", "--port", str(port), "--api-key", key, "--offline", "--no-ui", "--verbosity", "4"]
    child = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    # Retain placement only. Never log prompts, keys, or inference server output.
    placement={}
    loaded=Event()
    def inspect_placement():
        for raw in child.stdout:
            line=raw.decode('utf8','replace')
            if match:=re.search(r'offloaded (\d+)/(\d+) layers to GPU',line):
                if match[1]==match[2] and int(match[1]):placement['layers']=int(match[1])
            if match:=re.search(adapter+r' model buffer size\s*=\s*([\d.]+) MiB',line):
                placement['mib']=float(match[1])
            if placement.get("layers") and placement.get("mib"):loaded.set()
    Thread(target=inspect_placement,daemon=True).start()

    def request(path, data=None, timeout=18):
        connection = HTTPConnection("127.0.0.1", port, timeout=timeout)
        try:
            connection.request("GET" if data is None else "POST", path,
                               None if data is None else json.dumps(data).encode(),
                               {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            response = connection.getresponse()
            if not 200 <= response.status < 300:
                raise RuntimeError(f"D1 {path} returned HTTP {response.status}.")
            return json.load(response)
        finally:
            connection.close()

    try:
        deadline = monotonic() + 35
        while True:
            if child.poll() is not None:
                raise RuntimeError(f"D1 exited with code {child.returncode}.")
            if monotonic() >= deadline:
                raise TimeoutError("D1 startup timed out.")
            try:
                if request("/health", timeout=1).get("status") == "ok":
                    break
            except (OSError, HTTPException, RuntimeError):
                pass
            sleep(.12)
        if not loaded.wait(1):
            raise RuntimeError('D1 full RTX offload could not be verified.')
        print(json.dumps(dict(kind='ready',device=f'{name.strip()} / {adapter}',
                              server_pid=child.pid,placement=placement)),flush=True)
        for line in sys.stdin:
            job = json.loads(line)
            if job.get("kind") == "shutdown":
                break
            result = request("/v1/systemone", job["query"])
            print(json.dumps({"kind": "reply", "id": job["id"], "result": result}), flush=True)
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=5)


def _worker_main():
    if sys.stdin.readline() != "start\n":
        return
    mode, directory, *args = sys.argv[1:]
    app = Path(directory)
    if mode == "router":
        _d1_worker(app, args[0])
    elif mode == "resources":
        sys.path.insert(0, str(app / "experiments"))
        from gguf_context import host_budget
        from llama_vulkan_chat import discover_devices
        try:
            devices = discover_devices()
        except (OSError, ValueError, subprocess.SubprocessError):
            devices = []
        print(json.dumps(dict(kind="resources", host_mib=host_budget(False), devices=devices)), flush=True)
    elif mode == "core":
        from transport import installed_core
        home = installed_core()
        if not home or not (home / "winui.py").is_file():
            raise RuntimeError("Phoenix Core binding is unavailable.")
        script = home / "winui.py"
        sys.path.insert(0, str(home))
        sys.argv = [str(script), "auto"]
        runpy.run_path(str(script), run_name="__main__")
    elif mode == "vulkan":
        script = app / "experiments/llama_vulkan_chat.py"
        sys.path.insert(0, str(script.parent))
        sys.argv = [str(script), *args]
        runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    try:
        _worker_main()
    except Exception as error:
        print(json.dumps({"kind": "fatal", "text": str(error)}), flush=True)
        sys.exit(1)
