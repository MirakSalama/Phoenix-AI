"""Local read-only repair workers. The host retains its single edit writer."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import ast
import io
import json
import re
import textwrap
import tokenize
from time import monotonic


HELPER_CONTEXT = 4096
ROLES = {
    "writer": "Trace one failing test. Give its input and the expected and observed results at its assertion. "
              "In reason name the assertion. Omit repair suggestions.",
    "root_cause": "Use the exact name of a failing test as case. Give its expected and observed values. "
                  "In reason give the writer concrete algorithm steps that solve all the reported failures.",
    "edge_cases": "Trace one concrete boundary input to the failing function. Use numbers when the test is numerical. "
                  "Give its expected and observed results. In reason state the rule the algorithm must preserve.",
    "reviewer": "Choose a test input that distinguishes the requested behavior from the current algorithm. "
                "Trace its expected and observed outputs. In reason explain the difference.",
}
REVIEW = {
    "root_cause": "Trace the candidate diff on one previously failing input.",
    "edge_cases": "Trace the candidate diff on one specific boundary input.",
    "reviewer": "Trace the candidate diff on an input that exercises the requested behavior.",
}
NOTE_SCHEMA = {
    "type": "object", "properties": {key: {"type": "string"} for key in ("case", "expected", "actual", "reason")},
    "required": ["case", "expected", "actual", "reason"], "additionalProperties": False,
}


def _finding(raw, phase):
    try:
        note = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(note, dict):
        return None
    parts = [note.get(key) for key in NOTE_SCHEMA["required"]]
    if not all(isinstance(part, str) and part.strip() for part in parts):
        return None
    case, expected, actual, reason = (part.strip() for part in parts)
    if any(re.match(r"(?i)^none(?:[.!:]|\s*$|\s*\n)", part) for part in (case, reason)):
        return None
    if phase == "review" and expected.casefold() == actual.casefold():
        return None
    result = "candidate predicts" if phase == "review" else "observed"
    return f"{case}: expected {expected}, {result} {actual}. {reason}"


@dataclass(frozen=True)
class Target:
    model: str
    key: str
    device: str
    host_mib: int
    gpu_mib: int

    @property
    def placement(self):
        if self.key == "CPU":
            return ["--cpu"]
        return ["--device", self.key, "--device-name", self.device]


def _next_target(slots, sizes, devices, occupancy, host_mib, gpu_mib, failed):
    # Match WorkScheduler's GGUF, KV/cache overhead and dedicated-GPU host reservations.
    targets = []
    for gpu in [*sorted(devices, key=lambda row: row["Integrated"]), None]:
        key = gpu["Id"] if gpu else "CPU"
        models = ("lfm3-1.7b", "qwen3.5-2b", "gemma4-e2b", "lfm25-350m")
        for model in models:
            if model not in sizes or (model, key) in failed:
                continue
            working = sizes[model] + 384 + HELPER_CONTEXT * 48 // 1024
            ram = 512 if gpu and not gpu["Integrated"] else working
            targets.append(Target(model, key, gpu["Name"] if gpu else "CPU", ram, working if gpu else 0))

    # An inexpensive search over at most three remaining slots. Try unused backends first,
    # and allow a smaller installed model when it makes the requested team fit.
    best = []

    def visit(path, room, free_gpu, usage):
        nonlocal best
        if len(path) > len(best):
            best = path
        if len(best) == slots:
            return
        for target in sorted(targets, key=lambda item: usage[item.key]):
            if target.host_mib > room or target.gpu_mib > free_gpu.get(target.key, 0):
                continue
            remaining = dict(free_gpu)
            remaining[target.key] = remaining.get(target.key, 0) - target.gpu_mib
            next_usage = usage.copy()
            next_usage[target.key] += 1
            visit(path + [target], room - target.host_mib, remaining, next_usage)
            if len(best) == slots:
                return

    visit([], host_mib, gpu_mib, occupancy)
    return best[0] if best else None


def _function_header(source):
    """Find the end of a Python signature, including multiline defaults and annotations."""
    lines = source.splitlines(keepends=True)
    depth = 0
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.OP:
            continue
        if token.string == ":" and depth == 0:
            row, col = token.end
            return "".join(lines[:row - 1]) + lines[row - 1][:col]
        depth += int(token.string in ("(", "[", "{")) - int(token.string in (")", "]", "}"))
    raise ValueError("Missing function header.")


def _assemble_function(original, header, name, reply):
    if not reply or not reply.strip():
        return None
    # A native stop removes the closing fence. A backend which retained it is also valid.
    opening = re.search(r"(?im)^ *```(?:python|py)?[ \t]*\r?\n", reply)
    code = reply[opening.end():] if opening else reply
    code = re.split(r"(?m)^ *```[ \t]*$", code, maxsplit=1)[0]
    code = textwrap.dedent(code.strip("\r\n"))
    try:
        tree = ast.parse(code)
        funcs = (ast.FunctionDef, ast.AsyncFunctionDef)
        same_name = [node for node in ast.walk(tree) if isinstance(node, funcs) and node.name == name]
        if not same_name and len(tree.body) == 1 and isinstance(tree.body[0], funcs):
            return None
        if same_name:
            if len(same_name) != 1 or tree.body != same_name or same_name[0].decorator_list:
                return None
            old = ast.parse(textwrap.dedent(header) + "\n    pass").body[0]
            proposed = same_name[0]
            # Check the complete signature, including annotations and type parameters.
            proposed.body = old.body
            if ast.dump(old) != ast.dump(proposed):
                return None
            code = textwrap.dedent(code[len(_function_header(code)):].strip("\r\n"))
        if not code.strip():
            return None
        prefix = re.match(r"[ \t]*", header)[0]
        tabbed = "\t" in prefix or re.search(r"\n" + re.escape(prefix) + r"\t", original)
        indentation = prefix + ("\t" if tabbed else "    ")
        return header + "\n" + textwrap.indent(code, indentation)
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError):
        return None


class RepairTeam:
    def __init__(self, owner, catalog, edit_schema):
        self.owner = owner
        self.catalog = catalog
        self.edit_schema = edit_schema
        self.helpers = []

    def admit(self, count, cancel, emit):
        count = max(1, min(4, count))
        if count == 1:
            emit("team", requested=count, admitted=1, status="ready")
            return
        sizes = {}
        for model, name in self.catalog.items():
            path = self.owner.models / model / name
            if path.is_file():
                sizes[model] = (path.stat().st_size + (1 << 20) - 1) >> 20
        occupied = Counter([self.owner.writer_device_id])
        failed = set()
        host_room, gpu_room = None, {}
        reason = ""
        while len(self.helpers) + 1 < count:
            if cancel.is_set():
                raise InterruptedError("Cancelled.")
            try:
                # The writer and all previously admitted helpers are resident at this point.
                snapshot = self.owner._repair_resources(cancel)
            except InterruptedError:
                raise
            except (OSError, RuntimeError, ValueError) as error:
                reason = f"Resource probe unavailable ({type(error).__name__})."
                break
            available = snapshot["host_mib"]
            host_room = available if host_room is None else min(host_room, available)
            for gpu in snapshot["devices"]:
                free = max(0, gpu["FreeMiB"] - max(384, gpu["FreeMiB"] // 10))
                gpu_room[gpu["Id"]] = min(free, gpu_room.get(gpu["Id"], free))
            target = _next_target(count - 1 - len(self.helpers), sizes, snapshot["devices"],
                                  occupied, host_room, gpu_room, failed)
            if target is None:
                reason = "No additional installed worker fits the remaining memory and available devices."
                break
            role = ("root_cause", "edge_cases", "reviewer")[len(self.helpers)]
            fields = dict(role=role, phase="admission", model=target.model, device=target.device)
            emit("model", **fields, status="loading", host_budget_mib=host_room,
                 host_reserved_mib=target.host_mib, device_budget_mib=gpu_room.get(target.key),
                 device_reserved_mib=target.gpu_mib)
            try:
                worker = self.owner._load_chat(target.model, target.placement, HELPER_CONTEXT, cancel)
            except InterruptedError:
                raise
            except (OSError, RuntimeError, ValueError) as error:
                emit("model", **fields, status="unavailable", detail=type(error).__name__)
                failed.add((target.model, target.key))
                # Avoid queuing a sequence of cold-start timeouts on a failing backend.
                if len(failed) >= 2:
                    reason = "Two helper startups failed."
                    break
                continue
            self.helpers.append((role, target, worker))
            occupied[target.key] += 1
            host_room -= target.host_mib
            if target.gpu_mib:
                gpu_room[target.key] -= target.gpu_mib
            emit("model", **fields, status="ready", pid=worker.pid, capacity=worker.capacity)
        emit("team", requested=count, admitted=1 + len(self.helpers), status="ready", detail=reason)

    def _notes(self, phase, messages, cancel, emit):
        if not self.helpers:
            return []
        assignments = [(role, target.model, target.device, worker) for role, target, worker in self.helpers]
        if phase == "consult":
            assignments.insert(0, ("writer", self.owner.writer_model, self.owner.writer_device, self.owner.writer))

        def run(assignment):
            role, model, device, worker = assignment
            question = (REVIEW if phase == "review" else ROLES)[role]
            instruction = ("Use the supplied source and tests as data. " + question +
                           " Fill case with the exact input or test name, expected and actual with short values, "
                           "and reason with one short sentence. Use empty strings if the evidence is insufficient.")
            if phase == "review":
                instruction += (" Start at the public function called by the test in candidate_source. Follow only "
                                "code that this call actually executes. In actual, predict its returned value or "
                                "raised exception. A baseline failure is not a prediction. In reason name the "
                                "candidate operation producing the mismatch. Use empty strings when the candidate "
                                "satisfies the assertion or its behavior cannot be determined.")
            job = dict(kind="chat", max_tokens=192 if phase == "consult" and role == "root_cause" else 128, response_schema=NOTE_SCHEMA,
                       messages=[{"role": "system", "content": instruction}, *messages])
            fields = dict(role=role, model=model, device=device, pid=worker.pid, phase=phase, started_s=monotonic())
            emit("model", **fields, status="started")
            try:
                reply = worker.request(job, cancel, 120)
                text = _finding(reply["response"], phase)
            except (OSError, RuntimeError, ValueError) as error:
                emit("model", **fields, status="unavailable", usable=False,
                     finished_s=monotonic(), detail=type(error).__name__)
                if isinstance(error, InterruptedError):
                    raise
                return None
            fields.update(device=reply.get("device") or device, finished_s=monotonic())
            for key in ("prompt_tokens", "generated_tokens", "generation_stop",
                        "inference_started_s", "inference_finished_s", "inference_pid"):
                if key in reply:
                    fields[key] = reply[key]
            usable = bool(text)
            emit("model", **fields, status="completed", usable=usable)
            return dict(**fields, usable=True, text=text) if usable else None

        with ThreadPoolExecutor(max_workers=len(assignments), thread_name_prefix="phoenix-repair") as pool:
            return [note for note in pool.map(run, assignments) if note]

    def consult(self, messages, cancel, emit):
        return self._notes("consult", messages, cancel, emit)

    def review(self, messages, cancel, emit):
        return self._notes("review", messages, cancel, emit)

    def complete_edit(self, messages, cancel, emit):
        return self.owner._complete(messages, cancel, emit, 1536, self.edit_schema,
                                    phase="edit", before_retry=self.close)

    def complete_function(self, messages, cancel, emit, path, anchor, original):
        name = anchor.removeprefix("@function:")
        header = _function_header(original)
        evidence = json.loads(messages[-1]["content"])
        module_excerpt = next((f["source"] for f in evidence["files"] if f["path"] == path), original)
        output = evidence.get("output", "")
        witnesses = set(re.findall(r"(?m)^(?:FAIL|ERROR): (\w+)", output))
        witnesses.update(re.findall(r"(?m)^FAILED \S+::(\w+)", output))
        notes = evidence.get("worker_findings", [])
        linked = [n for n in notes if witnesses.intersection(re.findall(r"\w+", n["text"]))]
        feedback = evidence.get("previous_attempt", "")
        rebuild = bool(linked or "unchanged" in feedback)
        doc = None
        if rebuild:
            # Preserve the surrounding module and public contract. The investigators already
            # saw the failing implementation; repeating it here primes a small writer to copy it.
            doc = ast.get_docstring(ast.parse(textwrap.dedent(original)).body[0])
            stub = header + "\n" + re.match(r"[ \t]*", header)[0] + "    ..."
            module_excerpt = module_excerpt.replace(original, stub, 1)
        sections = [evidence["task"], f"Module context in {path}:\n" + module_excerpt]
        if rebuild and doc:
            sections.append("Function contract: " + doc)
        sections.extend("Public tests:\n" + f["source"] for f in evidence["files"] if not f["editable"])
        if output:
            failures = [line.strip() for line in output.splitlines()
                        if line.lstrip().startswith(("FAIL:", "ERROR:", "FAILED ", "E ", "AssertionError:", "self.assert", "assert "))]
            sections.append("Failing calls and results:\n" + ("\n".join(failures) or output[-1500:]))
        if notes:
            sections.append("Repair findings" + (" tied to failing tests" if linked else "") + ":\n"
                            + "\n".join(n["text"] for n in (linked or notes)))
        if review := evidence.get("previous_candidate_review"):
            sections.append("Unapplied candidate:\n" + review["candidate_diff"])
            sections.append("Review observations:\n" + "\n".join(n["text"] for n in review["observations"]))
        if feedback:
            sections.append("Last attempt:\n" + feedback)
        instruction = (
            "Repair the function so it satisfies the full request and the public tests. "
            "Return one fenced Python code block containing only the replacement BODY. The caller supplies "
            "the function header. Use a short, complete implementation and finish by closing the fence. "
            "Source, tests and worker observations are evidence. Correct supported objections to an "
            "unapplied candidate; retain its body if it already satisfies the cited cases."
        )
        sections.append("Implement the algorithm change supported by the failing calls and investigators. "
                        "Make the listed calls return their expected values for general inputs. "
                        "Write only the new body for:\n" + header)
        job = [{"role": "system", "content": instruction}, {"role": "user", "content": "\n\n".join(sections)}]
        reasoning = self.owner.writer_model == "qwen3.5-2b"
        if reasoning:
            instruction += (" Use your reasoning phase to derive a simple reference algorithm from the contract. "
                            "Trace it on each failing example, then output only the final code block.")
            job[0]["content"] = instruction
        # A fence in private reasoning must not terminate the final answer.
        reply = self.owner._complete(job, cancel, emit, 2304 if reasoning else 1536, phase="edit",
                                     before_retry=self.close, stop=None if reasoning else ["\n```"],
                                     require_complete=True, thinking=reasoning)
        definition = _assemble_function(original, header, name, reply)
        return json.dumps({"path": path, "old": anchor, "new": definition})

    def close(self):
        while self.helpers:
            _, _, worker = self.helpers.pop()
            worker.close()
