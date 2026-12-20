"""One serialized Phoenix NPU and speech worker per host."""
import json
import os
from pathlib import Path
import queue
import sys
import threading
import time
from model_process import ProcessTree


class SharedBridge:
    def __init__(self, app_dir):
        self.app = Path(app_dir)
        self.lock = threading.RLock()
        self.process = None
        self.tree = None
        self.events = None
        self.info = None
        self.sequence = 0

    def ready(self):
        with self.lock:
            if self.process and self.process.poll() is None and self.info:
                return self.info
            self.close()
            models = self.app.parent / "Models" if (self.app / "phoenix-compact.release").exists() else self.app / "cache"
            env = dict(os.environ, PHOENIX_HOST_BRIDGE="1", PHOENIX_MODEL_DIR=str(models),
                       PHOENIX_NPU_PROGRAMS=str(self.app / "cache/phoenix-portable-programs"),
                       PHOENIX_VOICE_PYTHON=str(self.app / "runtime/voice-python/python.exe"),
                       NPU_DICTATE_BUNDLE=str(models / "parakeet"), NPU_CHAT_X8_MODEL="lfm25-230m",
                       PHOENIX_CPU_DICTATE=str(models / "parakeet/encoder-model.int8.onnx"),
                       PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1")
            if "PHOENIX_VOICE_SETTINGS" not in env and env.get("LOCALAPPDATA"):
                env["PHOENIX_VOICE_SETTINGS"] = str(Path(env["LOCALAPPDATA"]) / "NpuChat/voice-settings.json")
            for key in ("PYTHONHOME", "PYTHONPATH"):
                env.pop(key, None)
            cmd = [str(self.app / "runtime/python/python.exe"), "-X", "utf8",
                   str(self.app / "experiments/winui_bridge.py")]
            self.tree = ProcessTree(cmd + ["--host-worker"], self.app, env)
            self.process = self.tree.process
            events = self.events = queue.Queue()

            def read(pipe):
                try:
                    for line in pipe:
                        events.put(json.loads(line))
                except (ValueError, OSError):
                    pass
                finally:
                    events.put(None)

            threading.Thread(target=read, args=(self.process.stdout,), daemon=True).start()
            def drain(pipe):
                try:
                    for line in pipe:
                        if sys.stderr is not None:
                            sys.stderr.write(line)
                except (ValueError, OSError):
                    pass
            threading.Thread(target=drain, args=(self.process.stderr,), daemon=True).start()
            limit = time.monotonic() + 60
            try:
                while time.monotonic() < limit:
                    try:
                        event = events.get(timeout=max(.1, limit - time.monotonic()))
                    except queue.Empty:
                        break
                    if event is None or event.get("kind") == "fatal":
                        raise RuntimeError((event or {}).get("text") or "NPU worker exited during startup.")
                    if event.get("kind") == "ready":
                        self.info = event
                        return event
                raise TimeoutError("NPU startup timed out.")
            except BaseException:
                self.close()
                raise

    def write(self, job):
        self.process.stdin.write(json.dumps(job, ensure_ascii=True) + "\n")
        self.process.stdin.flush()

    def request(self, job, cancel, callback, stop=None, *, on_dispatch=None):
        terminals = {"chat": "reply", "listen": "heard", "speak": "spoken",
                     "web_speak": "web_audio", "web_dictate": "web_transcript", "release_voice": None}
        action = job.get("kind")
        if action not in terminals:
            raise ValueError("Unknown NPU bridge operation.")
        with self.lock:
            if cancel.is_set():
                raise InterruptedError("Cancelled.")
            self.ready()
            self.sequence += 1
            request_id = self.sequence
            self.write(dict(job, id=request_id))
            if on_dispatch:
                on_dispatch()
            if terminals[action] is None:
                return {"kind": "released"}
            stopped = False
            limit = time.monotonic() + (360 if action in {"speak", "web_speak"} else 120)
            while time.monotonic() < limit:
                if cancel.is_set():
                    self.write({"kind": "cancel"})
                    raise InterruptedError("Cancelled.")
                if stop is not None and stop.is_set() and not stopped:
                    self.write({"kind": "stop"})
                    stopped = True
                try:
                    event = self.events.get(timeout=.1)
                except queue.Empty:
                    continue
                if event is None or event.get("kind") == "fatal":
                    raise RuntimeError((event or {}).get("text") or "NPU worker stopped.")
                if event.get("id") != request_id:
                    continue
                if event["kind"] == "error":
                    raise RuntimeError(event.get("text", "NPU operation failed."))
                event["id"] = job.get("id")
                callback(event)
                if event["kind"] == terminals[action]:
                    return event
            self.close()
            raise TimeoutError("NPU operation timed out.")

    def close(self):
        with self.lock:
            tree, self.tree, self.process, self.info = self.tree, None, None, None
            if tree is not None:
                tree.close()
