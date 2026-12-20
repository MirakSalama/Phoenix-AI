"""Headless local process. No window, cloud credentials or LAN listener required."""
import hmac
import json
import os
import re
import secrets
import socketserver
import sys
import threading
import time
from contextlib import contextmanager

from coding import project_root, run_repair
from models import Models
from sessions import Sessions
from transport import app_path, receive, send, state_dir, host_name, installed_core


def chat_input(text):
    # Keep the original transcript. Drop the assistant's name from direct salutations sent to a model.
    return re.sub(r"^(\s*(?:hey|hello|hi|good morning|good evening))[,\s]+phoenix(?=\s*(?:[,!.?—:]|$))",
                  r"\1", text, count=1, flags=re.IGNORECASE)


@contextmanager
def instance_lock(folder):
    import msvcrt
    with (folder / (host_name() + ".lock")).open("a+b") as f:
        if f.tell() == 0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


class Engine(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def __init__(self, folder):
        super().__init__(("127.0.0.1", 0), Connection)
        self.key = secrets.token_hex(32)
        self.sessions = Sessions(folder)
        self.models = Models(app_path())
        self.core = None
        if port := os.getenv("PHOENIX_CORE_PORT"):
            from core_service import CoreService
            self.core = CoreService(port)
        elif installed_core():
            from core_service import CoreService
            self.core = CoreService(local=self.models)
        self.work = threading.Lock()
        self.guard = threading.Lock()
        self.clients = 0
        self.desktops = 0
        self.router_leases = 0
        self.warm_leases = 0
        self.active = set()
        self.stop = threading.Event()
        self.last_use = time.monotonic()
        self.timeout = .4


class Connection(socketserver.StreamRequestHandler):
    def handle(self):
        engine = self.server
        try:
            self.connection.settimeout(5)
            hello = receive(self.rfile)
            if hello.get("version") != 1 or not isinstance(hello.get("key"), str) or not hmac.compare_digest(hello["key"], engine.key):
                return
            send(self.connection, {"type": "ready"})
            command = receive(self.rfile)
            self.connection.settimeout(None)
        except (OSError, EOFError, ValueError):
            return
        op = command.get("op")
        with engine.guard:
            engine.clients += 1
            engine.last_use = time.monotonic()
        try:
            result = self.dispatch(engine, op, command) or {}
            send(self.connection, {"type": "result", "success": True, **result})
        except (OSError, EOFError, ValueError, RuntimeError, KeyError, TypeError) as error:
            try:
                send(self.connection, {"type": "result", "success": False, "reply": str(error), "message": str(error)})
            except OSError:
                pass
        finally:
            with engine.guard:
                engine.clients -= 1
                engine.last_use = time.monotonic()

    def dispatch(self, engine, op, cmd):
        if op == "status":
            return dict(pid=os.getpid(), running=True, active=len(engine.active), desktop_clients=engine.desktops,
                        **(engine.core.status() if engine.core else {}),
                        gatekeeper_pid=getattr(engine.models.bridge.process, "pid", None),
                        router_leases=engine.router_leases, router_warm=bool(engine.warm_leases and engine.models.router),
                        router_pid=getattr(engine.models.router, "pid", None),
                        router_server_pid=getattr(engine.models.router, "server_pid", None),
                        router_device=getattr(engine.models.router, "device", None),
                        router_placement=getattr(engine.models.router, "placement", None))
        if op == "d1_hold":
            # The socket keeps the on-demand host alive without polling. Acknowledge
            # before loading so CPU-only rules can run while Vulkan initializes.
            with engine.guard:
                engine.router_leases += 1
            try:
                send(self.connection, {"type": "d1_accepted"})
                engine.models.warm_router()
                with engine.guard:
                    engine.warm_leases += 1
                try:
                    self.rfile.read(1)
                finally:
                    with engine.guard:
                        engine.warm_leases -= 1
            finally:
                with engine.guard:
                    engine.router_leases -= 1
                    if not engine.router_leases:
                        engine.models.release_router()  # Never interrupt an active decision.
            return {}
        if op == "d1_release":
            return {"released": engine.models.release_router()}
        if op == "stop":
            with engine.guard:
                if engine.desktops or engine.router_leases:
                    raise ValueError("Close the connected Phoenix desktop before stopping the shared host.")
                for event in engine.active:
                    event.set()
                engine.stop.set()
            return {"message": "Phoenix stopped.", "pid": os.getpid()}
        if op == "desktop":
            with engine.guard:
                engine.desktops += 1
            try:
                send(self.connection, {"type": "bridge_ready", "data": engine.models.bridge.ready()})
                self.rfile.read(1)  # Lease ends when the desktop worker disconnects.
            finally:
                with engine.guard:
                    engine.desktops -= 1
                    release = not engine.desktops
                if release:
                    engine.models.bridge.close()
            return {}
        if op in ("resume", "undo"):
            root = project_root(cmd["root"])
            session = engine.sessions.select(root, cmd.get("session"), latest=True)
            if op == "resume":
                return dict(session=session, history=engine.sessions.history(session, 100))
            with engine.work:
                engine.sessions.undo(session, root)
            return dict(session=session, message="Restored the files from the last Phoenix edit.")
        if op not in ("turn", "bridge_job", "d1"):
            raise ValueError("Unknown Phoenix operation.")
        cancel, stop, consent = threading.Event(), threading.Event(), threading.Event()
        pending = {"id": None, "allow": False}
        with engine.guard:
            engine.active.add(cancel)

        def controls():
            try:
                while True:
                    action = receive(self.rfile)
                    if action.get("op") == "cancel":
                        break
                    if action.get("op") == "stop_recording":
                        stop.set()
                    if action.get("op") == "confirm" and pending["id"] and action.get("id") == pending["id"]:
                        pending["allow"] = action.get("allow") is True
                        consent.set()
            except (OSError, ValueError, EOFError):
                pass
            finally:
                cancel.set()
                consent.set()

        threading.Thread(target=controls, daemon=True).start()
        output_lock = threading.Lock()

        def emit(kind, **fields):
            if cancel.is_set():
                return
            try:
                with output_lock:
                    send(self.connection, {"type": kind, **fields})
            except OSError:
                cancel.set()

        def approve(diff):
            consent.clear()
            pending.update(id=secrets.token_hex(12), allow=False)
            emit("confirm", diff=diff, id=pending["id"])
            allowed = consent.wait(120) and pending["allow"] and not cancel.is_set()
            pending["id"] = None
            return allowed

        try:
            if op == "bridge_job":
                event = engine.models.bridge.request(cmd["job"], cancel, lambda e: emit("bridge", data=e), stop)
                return {"data": event}
            if op == "d1":
                return {"data": engine.models.systemone(cmd["query"], cancel, lambda *a, **kw: None)}
            root = project_root(cmd["root"])
            prompt, test = cmd["prompt"], cmd.get("test", [])
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 32768:
                raise ValueError("Enter a prompt of 1 to 32,768 characters.")
            if not isinstance(test, list):
                raise ValueError("The test command must be an argument list.")
            session = engine.sessions.select(root, cmd.get("session"))
            emit("status", message="Request received.", session=session)
            spoken = chat_input(prompt)
            greeting = spoken.strip().lower().strip("!.?, ") in ("hi", "hello", "hey", "good morning", "good evening")
            if engine.core and not test:
                with engine.work:
                    if cancel.is_set():
                        raise InterruptedError("Cancelled while queued.")
                    history = engine.sessions.history(session, 100)
                    if len(history)>=200:
                        raise ValueError("Conversation too long. Resume from an earlier checkpoint or start a new session.")
                    result = engine.core.turn(engine.models,spoken,history,cancel,emit)
            elif greeting and not test:
                result = dict(success=True, reply=engine.models.greet(spoken, cancel, emit))
            else:
                if not engine.work.acquire(blocking=False):
                    emit("status", message="Waiting for the current task to finish.")
                    while not engine.work.acquire(timeout=.2):
                        if cancel.is_set():
                            raise InterruptedError("Cancelled while queued.")
                try:
                    if test:
                        if engine.core:
                            engine.core.begin()
                        intent, count = engine.models.plan_repair(prompt, cancel, emit,
                            local_only=bool(engine.core and not engine.core.d1))
                        result = run_repair(root, prompt, test, engine.core or engine.models, cancel, emit, approve, team_size=count)
                        if engine.core:
                            result["budget"] = engine.core.budget.status()
                        result["planned_workers"] = count
                        result["reply"] = result["message"]
                    else:
                        intent = engine.models.plan(prompt, cancel, emit)
                        history = engine.sessions.history(session, 4)
                        messages = [{"role": "system", "content": "You are Phoenix, a local assistant. For requests to modify code, ask for the test command using /test. Only claim actions supported by a tool result."}]
                        messages.extend({**turn, "content": (chat_input(turn["content"]) if turn["role"] == "user"
                                                             else turn["content"])[:1200]} for turn in history)
                        messages.append({"role": "user", "content": spoken})
                        quick = intent == "quick" and sum(len(m["content"].encode("utf8")) for m in messages) <= 3000
                        answer = engine.models.quick if quick else engine.models.complete
                        result = dict(success=True, reply=answer(messages, cancel, emit))
                    result["intent"] = intent
                finally:
                    engine.work.release()
            engine.sessions.save(session, prompt, result["reply"], result.pop("undo", None))
            return dict(result, session=session)
        finally:
            with engine.guard:
                engine.active.discard(cancel)


def serve(on_demand=False):
    folder = state_dir()
    with instance_lock(folder) as owner:
        if not owner:
            return 0
        with Engine(folder) as engine:
            locator = folder / (host_name() + ".json")
            temp = locator.with_suffix(".new")
            temp.write_text(json.dumps(dict(port=engine.server_address[1], key=engine.key)), encoding="utf8")
            temp.replace(locator)
            try:
                while not engine.stop.is_set():
                    engine.handle_request()
                    with engine.guard:
                        if on_demand and not engine.clients and time.monotonic() - engine.last_use > 90:
                            break
            except KeyboardInterrupt:
                pass
            finally:
                with engine.guard:
                    for event in engine.active:
                        event.set()
                # Wait for an active repair to record approved edits before exiting.
                end = time.monotonic() + 8
                while engine.active and time.monotonic() < end:
                    time.sleep(.05)
                if engine.core: engine.core.close()
                engine.models.close()
                locator.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(serve("--on-demand" in sys.argv))
