"""Private, loopback-only transport shared by the terminal and desktop bridge."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time


def app_path():
    here = Path(__file__).resolve().parents[2]
    if (here / "phoenix-portable.release").is_file():
        return here
    return here / "dist" / "Phoenix-AI-Portable-win-x64" / "App"


def installed_core():
    app = app_path()
    if os.getenv("PHOENIX_CORE_DISABLE") == "1" or not (app / "phoenix-core-1.0").is_file():
        return None
    return app.parents[3] / "Phoenix Core"


def state_dir():
    # Independent installs may contain different runtime/model versions.
    ident = hashlib.sha256(os.path.normcase(str(app_path())).encode()).hexdigest()[:16]
    if os.getenv("PHOENIX_CORE_PORT"):
        ident += "-core-" + str(int(os.environ["PHOENIX_CORE_PORT"]))
    base = os.environ.get("PHOENIX_TERMINAL_STATE") or str(
        Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PhoenixAI" / "Terminal")
    path = Path(base) / ident
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def host_name():
    return "core-1" if installed_core() and not os.getenv("PHOENIX_CORE_PORT") else "host"


def send(sock, message):
    data = json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode()
    if len(data) >= 12 << 20:
        raise ValueError("Phoenix message exceeds the transfer limit.")
    sock.sendall(data + b"\n")


def receive(reader):
    data = reader.readline(12 << 20)
    if not data:
        raise EOFError("Phoenix disconnected.")
    if not data.endswith(b"\n"):
        raise ValueError("Incomplete or oversized Phoenix message.")
    msg = json.loads(data)
    if not isinstance(msg, dict):
        raise ValueError("Expected a Phoenix message.")
    return msg


def connect(auto_start=False, wait_for_host=False):
    locator = state_dir() / (host_name() + ".json")
    deadline = time.monotonic() + 12
    started = False
    while True:
        try:
            config = json.loads(locator.read_text(encoding="utf8"))
            sock = socket.create_connection(("127.0.0.1", int(config["port"])), timeout=2)
            try:
                send(sock, {"key": config["key"], "version": 1})
                stream = sock.makefile("rb")
                if receive(stream).get("type") != "ready":
                    stream.close()
                    raise OSError("Unexpected Phoenix host.")
                sock.settimeout(None)
                return sock, stream
            except BaseException:
                sock.close()
                raise
        except (OSError, ValueError, KeyError, EOFError) as error:
            if not (auto_start or wait_for_host) or time.monotonic() >= deadline:
                raise ConnectionError("Phoenix host is offline or unreachable.") from error
            if auto_start and not started:
                cmd = [sys.executable, "-E", "-s", "-B", "-X", "utf8",
                       str(Path(__file__).with_name("host.py")), "--on-demand"]
                with (state_dir() / "startup.log").open("ab") as log:
                    options = dict(stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                   cwd=app_path(), close_fds=True)
                    hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    # Desktop workers are in a kill-on-close job. The shared host
                    # has an independent lifetime when the launcher permits it.
                    try:
                        subprocess.Popen(cmd, creationflags=hidden | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0), **options)
                    except PermissionError:
                        subprocess.Popen(cmd, creationflags=hidden, **options)
                started = True
            time.sleep(.12)


@contextmanager
def channel(auto_start=False, wait_for_host=False):
    sock, reader = connect(auto_start, wait_for_host)
    try:
        yield sock, reader
    finally:
        reader.close()
        sock.close()


def request(op, *, auto_start=False, **fields):
    with channel(auto_start) as (sock, reader):
        send(sock, {"op": op, **fields})
        result = receive(reader)
    if op == "stop" and result.get("success") and result.get("pid") and os.name == "nt":
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL("kernel32", use_last_error=True)
        api.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        api.OpenProcess.restype = wintypes.HANDLE
        api.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        api.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = api.OpenProcess(0x00100000, False, result["pid"])
        if handle:
            try:
                if api.WaitForSingleObject(handle, 18000) != 0:
                    raise TimeoutError("Phoenix is still shutting down.")
            finally:
                api.CloseHandle(handle)
    return result


def exchange(op, fields, cancel, on_event, approve=None, stop=None):
    with channel(True) as (sock, reader):
        lock = threading.Lock()
        done = threading.Event()

        def write(msg):
            with lock:
                send(sock, msg)

        def forward_signals():
            sent_stop = False
            while not done.wait(.08):
                try:
                    if cancel.is_set():
                        write({"op": "cancel"})
                        return
                    if stop is not None and stop.is_set() and not sent_stop:
                        write({"op": "stop_recording"})
                        sent_stop = True
                except OSError:
                    return

        write({"op": op, **fields})
        watcher = threading.Thread(target=forward_signals, daemon=True)
        watcher.start()
        try:
            while True:
                msg = receive(reader)
                if msg.get("type") == "confirm":
                    answer = bool(approve and approve(msg["diff"]))
                    write({"op": "confirm", "id": msg["id"], "allow": answer})
                elif msg.get("type") == "result":
                    return msg
                else:
                    on_event(msg)
        finally:
            done.set()
            watcher.join(1)


def stream_turn(*, root, prompt, test, approve, on_event, cancel, session=None):
    return exchange("turn", dict(root=str(root), prompt=prompt, test=test, session=session),
                    cancel, on_event, approve)
