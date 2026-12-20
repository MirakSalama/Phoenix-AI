"""Phoenix's line-oriented terminal client."""

import argparse
import ctypes
import json
import os
from pathlib import Path
import queue
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import Future


def test_argv(command):
    """Split an explicitly supplied command for direct execution without a shell."""
    if not command or not command.strip():
        raise ValueError("Enter the test executable and its arguments.")
    if any(char in command for char in "\r\n\x00"):
        raise ValueError("Use one test command on one line.")
    windows = os.name == "nt"
    quote = None
    backslashes = 0
    for char in command:
        escaped = backslashes % 2 == 1 and (not windows or char == '"')
        if char == "\\" and (windows or quote != "'"):
            backslashes += 1
            continue
        if not escaped:
            if char == quote:
                quote = None
            elif quote is None:
                if char == '"' or (not windows and char == "'"):
                    quote = char
                elif char in "&|<>;^`$()%":
                    raise ValueError("Use an executable with arguments. Quote literal shell punctuation.")
        backslashes = 0
    if quote:
        raise ValueError("Close the quoted argument in the test command.")
    if not windows:
        argv = shlex.split(command)
    else:
        # A dummy first argument avoids CommandLineToArgvW's special argv[0] rules.
        from ctypes import wintypes
        split = ctypes.windll.shell32.CommandLineToArgvW
        split.argtypes = (wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int))
        split.restype = ctypes.POINTER(wintypes.LPWSTR)
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = (wintypes.HLOCAL,)
        free.restype = wintypes.HLOCAL
        count = ctypes.c_int()
        result = split("phoenix " + command.strip(), ctypes.byref(count))
        if not result:
            raise ValueError("Windows could not read the test command.")
        try:
            argv = [result[i] for i in range(1, count.value)]
        finally:
            free(result)
    if not argv or not argv[0]:
        raise ValueError("The test command needs an executable name.")
    return argv


BIDI_CONTROLS = frozenset("\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")


def readable(value):
    """Keep terminal control characters from changing the displayed transcript."""
    value = str(value).replace("\r\n", "\n")
    return "".join(
        ascii(char)[1:-1] if char in BIDI_CONTROLS or "\x7f" <= char <= "\x9f"
        or (char < " " and char not in "\n\t") else char
        for char in value
    )


def say(message="", *, file=None):
    print(readable(message), file=file or sys.stdout, flush=True)


def get_root(path):
    root = Path(path).expanduser().absolute()
    if not root.is_dir():
        raise ValueError(f"Project directory does not exist: {root}")
    return str(root)


def error_text(response):
    return response.get("error") or response.get("message") or response.get("reply") or "Request failed."


def worker_label(event):
    parts = [str(event.get("role") or "Model").replace("_", " ")]
    parts.extend(str(event[k]) for k in ("model", "device", "phase", "status") if event.get(k))
    if event.get("pid"):
        parts.append(f"PID {event['pid']}")
    if b := event.get("breath"):
        parts.append(f"{b['mode']} · {b['available']} tokens free after reserve · {b['cached']} cached")
    return " / ".join(parts)


def activity_label(event):
    if event["type"] == "model":
        return worker_label(event)
    if event["type"] == "team":
        line = f"Workers ready: {event['admitted']} of {event['requested']}"
        return f"{line}. {event['detail']}" if event.get("detail") else line
    return event.get("message", "")


class Transcript:
    def __init__(self, machine=False, interactive=False):
        self.machine = machine
        self.interactive = interactive
        self.live = (not machine and sys.stdout.isatty() and sys.stdin.isatty()
                     and os.environ.get("TERM") != "dumb")
        self.line_width = 0
        self.activity = []
        self.active_roles = set()
        self.last_diff = ""
        self.displayed_diff = None

    def live_line(self, message):
        # Restrict the transient row to single-column characters. Details retain Unicode.
        columns = max(0, shutil.get_terminal_size().columns - 1)
        text = " ".join(readable(message).split()).encode("ascii", "replace").decode()[:columns]
        old_width = min(self.line_width, columns)
        sys.stdout.write("\r" + text.ljust(old_width) + ("\r" if not text else ""))
        sys.stdout.flush()
        self.line_width = len(text)

    def clear_line(self):
        if self.line_width:
            self.live_line("")

    def details(self):
        if not self.activity:
            say("No activity recorded for this turn.")
        for event in self.activity:
            if event["type"] != "model":
                say(activity_label(event))
                continue
            say(worker_label(event))
            capacity, prompt, generated = (event.get(k) for k in ("capacity", "prompt_tokens", "generated_tokens"))
            if all(isinstance(n, int) and n >= 0 for n in (capacity, prompt, generated)):
                remaining = max(0, capacity - prompt - generated)
                say(f"  Context after this call: {remaining:,} of {capacity:,} tokens remaining.")
            if event.get("detail"):
                say("  " + str(event["detail"]))

    def event(self, event):
        kind = event.get("type")
        if kind == "diff":
            self.last_diff = event.get("diff") or ""
            self.displayed_diff = self.last_diff
        if self.machine:
            print(json.dumps(event, ensure_ascii=True), flush=True)
            return
        if kind in ("status", "team", "team_plan", "model"):
            self.activity.append(event)
            label = activity_label(event)
            if self.live:
                if kind == "model" and event.get("phase") in ("consult", "review", "edit"):
                    role = event["role"].replace("_", " ")
                    if event.get("status") == "started":
                        self.active_roles.add(role)
                    else:
                        self.active_roles.discard(role)
                    if self.active_roles:
                        label = f"{len(self.active_roles)} working | " + ", ".join(sorted(self.active_roles))
                self.live_line("Activity: " + label)
            else:
                say(label)
            return
        self.clear_line()
        if kind == "test":
            phase = event.get("phase") or "project"
            code = event.get("exit_code")
            say(f"Test ({phase})" + (f" · exit {code}" if code is not None else ""))
            lines = (event.get("output") or "").rstrip().splitlines()
            if len(lines) > 8:
                say(f"  ... {len(lines) - 8} earlier lines")
            for line in lines[-8:]:
                say("  " + line)
        elif kind == "diff" and self.last_diff:
            say("Proposed changes")
            say(self.last_diff.rstrip("\n"))
        elif kind == "result":
            message = event.get("reply") or event.get("message") or event.get("error")
            if message:
                say("Phoenix> " + str(message))
            if self.live and self.interactive and self.activity:
                roles = dict.fromkeys(e["role"] for e in self.activity if e.get("role"))
                summary = ", ".join(roles) if roles else "task status"
                say(f"Activity: {summary}  [/details]")

    def approve(self, diff, automatic):
        if not diff:
            return False
        if self.displayed_diff != diff:
            self.event({"type": "diff", "diff": diff})
        self.clear_line()
        if automatic:
            return True
        if not sys.stdin.isatty():
            say("Patch skipped. Use --yes to approve a proposed patch in a scripted run.", file=sys.stderr)
            return False
        print("Apply these changes? [y/N] ", end="", file=sys.stderr, flush=True)
        try:
            return input().strip().casefold() in ("y", "yes")
        except EOFError:
            return False


def run_turn(root, prompt, test, session, automatic, transcript, cancel=None):
    from transport import stream_turn

    pending = queue.Queue()
    cancel = cancel if cancel is not None else threading.Event()
    transcript.activity.clear()
    transcript.active_roles.clear()
    transcript.displayed_diff = None
    final_event = {}

    def approve(diff):
        if cancel.is_set():
            return False
        answer = Future()
        pending.put(("approval", (diff, answer)))
        return answer.result()

    def worker():
        try:
            result = stream_turn(root=root, prompt=prompt, test=test, session=session,
                                 approve=approve, on_event=lambda e: pending.put(("event", e)),
                                 cancel=cancel)
        except Exception as exc:
            result = {"success": False, "error": str(exc)}
        pending.put(("done", result))

    thread = threading.Thread(target=worker, name="phoenix-turn", daemon=True)
    try:
        thread.start()
    except KeyboardInterrupt:
        cancel.set()
        if thread.ident is None:
            result = {"type": "result", "success": False, "cancelled": True, "message": "Stopped."}
            transcript.event(result)
            return result
        say("\nStopping this turn. Press Ctrl+C again to exit.", file=sys.stderr)
    while True:
        try:
            # A finite wait keeps Ctrl+C responsive on the Windows console.
            action, item = pending.get(timeout=0.15)
            if action == "done":
                result = {**final_event, **item, "type": "result"}
                if cancel.is_set():
                    result["cancelled"] = True
                transcript.event(result)
                return result
            if action == "event":
                if item.get("type") == "result":
                    final_event = item
                else:
                    transcript.event(item)
            elif action == "approval":
                diff, answer = item
                accepted = False
                try:
                    accepted = not cancel.is_set() and transcript.approve(diff, automatic)
                finally:
                    answer.set_result(accepted)
        except queue.Empty:
            continue
        except KeyboardInterrupt:
            if cancel.is_set():
                raise
            cancel.set()
            transcript.clear_line()
            say("\nStopping this turn. Press Ctrl+C again to exit.", file=sys.stderr)


def request_service(op, **fields):
    from transport import request

    return request(op, **fields)


def service_result(op, machine=False):
    response = request_service(op)
    failed = response.get("success") is False or bool(response.get("error"))
    if machine:
        print(json.dumps(response, ensure_ascii=True), flush=True)
    elif failed:
        say(error_text(response), file=sys.stderr)
    elif op == "stop":
        say(response.get("message") or "Service stop requested.")
    else:
        if response.get("running"):
            say("Phoenix is running.")
        for key, value in response.items():
            if key not in ("type", "success", "running"):
                if isinstance(value, (dict, list)):
                    value = json.dumps(value, ensure_ascii=False)
                say(f"{key.replace('_', ' ')}: {value}")
    return int(failed)


def resume(root, wanted, display=False, *, show=say):
    result = request_service("resume", root=root, session=wanted, auto_start=True)
    if not result.get("session") or result.get("success") is False:
        raise ValueError(error_text(result))
    if display:
        show(f"Resumed {result['session']}")
        for turn in result.get("history") or []:
            role = "You" if turn.get("role") == "user" else "Phoenix"
            show(f"{role}> {turn.get('content', '')}")
    return result["session"]


HELP = """Enter a task and press Enter. Use Ctrl+C to stop a running turn.
/test COMMAND   Set a unittest or pytest command for the next task
/test           Show the next task's test command
/test off       Clear the test command
/diff           Show the last proposed patch
/details        Expand the last turn's activity, workers and reported context
/undo           Undo the last applied patch in this session
/resume [ID]    Open a saved session (latest in this project by default)
/new            Start a new session in this project
/status         Show service status
/exit           Close the terminal"""


def show_next_test(test, show=say):
    command = subprocess.list2cmdline(test) if os.name == "nt" else shlex.join(test)
    show("Test for next task: " + (command or "unset"))


def interactive(root, test, session, *, demo=False):
    if os.environ.get("TERM") != "dumb" and sys.stdin.isatty() and sys.stdout.isatty():
        try:
            sys.stdin.fileno()
            sys.stdout.fileno()
        except (AttributeError, OSError):
            pass
        else:
            from terminal_screen import TerminalScreen
            return TerminalScreen(root, demo).run(lambda screen: chat_loop(root, test, session, screen))
    return chat_loop(root, test, session)


def chat_loop(root, test, session, screen=None):
    transcript = screen or Transcript(interactive=True)
    show = screen.message if screen else say
    if not screen:
        say(f"Phoenix   {root}")
        say("Enter a task. /help for commands. Ctrl+C stops a turn.")
    if test:
        show_next_test(test, show)
    if session is not None:
        session = resume(root, session or None, display=True, show=show)
    while True:
        try:
            prompt = (screen.read() if screen else input("You> ")).strip()
        except (EOFError, KeyboardInterrupt):
            if not screen:
                say()
            return 0
        if not prompt:
            continue
        command, _, tail = prompt.partition(" ")
        arg = tail.strip()
        try:
            if command in ("/exit", "/quit"):
                return 0
            if command == "/help":
                show(HELP)
            elif command == "/test":
                if arg:
                    test = [] if arg.casefold() == "off" else test_argv(arg)
                show_next_test(test, show)
            elif command == "/diff":
                show(transcript.last_diff or "No patch has been proposed in this terminal session.")
            elif command == "/details":
                transcript.details()
            elif command == "/new":
                session = None
                test = []
                transcript.last_diff = ""
                transcript.activity.clear()
                if screen:
                    screen.reset()
                show("Started a new session.")
            elif command == "/resume":
                session = resume(root, arg or None, display=True, show=show)
                test = []
                transcript.last_diff = ""
                transcript.activity.clear()
            elif command == "/undo":
                if not session:
                    show("Run a task or resume a session first.")
                    continue
                result = request_service("undo", root=root, session=session, auto_start=True)
                show(result.get("message") or result.get("reply") or result.get("error") or
                    ("Patch undone." if result.get("success") else "Undo failed."))
            elif command == "/status":
                if screen:
                    result = request_service("status")
                    show(error_text(result) if result.get("success") is False else
                         "\n".join(f"{k}: {v}" for k, v in result.items() if k not in ("type", "success")))
                else:
                    service_result("status")
            elif command.startswith("/") and "/" not in command[1:]:
                show("Unknown command. Type /help for commands.")
            else:
                next_test, test = test, []
                result = run_turn(root, prompt, next_test, session, False, transcript,
                                  **({"cancel": screen.cancel} if screen else {}))
                session = result.get("session") or session
        except (ValueError, OSError, EOFError, RuntimeError) as exc:
            show(str(exc))


def options(parser):
    parser.add_argument("--project", metavar="PATH", default=argparse.SUPPRESS,
                        help="project folder (default: current directory)")
    parser.add_argument("--test-command", metavar="COMMAND", default=argparse.SUPPRESS,
                        help="project test command, e.g. \"python -m unittest\"")
    parser.add_argument("--resume", metavar="ID", nargs="?", const="", default=argparse.SUPPRESS,
                        help="resume a saved session, or omit ID for the latest")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="phoenix", description="Open the Phoenix terminal, or run one task.",
        epilog="Launch with App/phoenix.cmd, or add App to PATH and use phoenix. "
               "In the terminal, /help lists commands.")
    options(parser)
    sub = parser.add_subparsers(dest="action")
    batch = sub.add_parser("batch", help="answer up to four independent prompts on the NPU")
    batch.add_argument("prompts", nargs="+", help="one quoted prompt per conversation")
    batch.add_argument("--model", choices=["lfm230","lfm3","gemma"], default="lfm230")
    batch.add_argument("--max-tokens", type=int, default=32)
    batch.add_argument("--gguf", type=Path, help="verified LFM2.5 230M Q4_K_M file")
    batch.add_argument("--json", action="store_true")
    run = sub.add_parser("run", help="run one task and exit")
    run.add_argument("task", help="task to send to Phoenix")
    options(run)
    run.add_argument("--yes", action="store_true", help="approve the proposed project patch")
    run.add_argument("--json", action="store_true", help="emit events and the final result as JSON Lines")
    sub.add_parser("serve", help="run the local service in the foreground")
    sub.add_parser("demo", help="open a fresh sample repair project")
    for op, description in (("status", "show service status"), ("stop", "stop the local service")):
        action = sub.add_parser(op, help=description)
        action.add_argument("--json", action="store_true", help="emit a JSON object")
    args = parser.parse_args(argv)
    try:
        if args.action == "batch":
            from transport import app_path
            sys.path.insert(0, str(app_path() / "experiments"))
            from phoenix_batch import answer
            result = answer(args.model, args.prompts, args.max_tokens, args.gguf)
            if args.json:
                print(json.dumps(result))
            else:
                say(f"{args.model} · NPU · {result['mode']}")
                if result.get("fallback"):
                    say(result["fallback"])
                for i, row in enumerate(result["replies"], 1):
                    say(f"{i}. {row['response']}" + (" [limit reached]" if not row["complete"] else ""))
            return 0
        if args.action == "demo":
            from transport import app_path
            fixture = app_path() / "apps" / "phoenix_terminal" / "demo_project"
            with tempfile.TemporaryDirectory(prefix="Phoenix-Terminal-Demo-") as folder:
                shutil.copytree(fixture, folder, dirs_exist_ok=True)
                say("Try this task: Fix the failing maintenance tests. Use a team of four workers.")
                say("This practice project is temporary. Phoenix will show you the proposed edit for approval.")
                return interactive(folder, ["python", "-m", "unittest", "-v", "test_maintenance"], None, demo=True)
        if args.action == "serve":
            from host import serve
            return serve()
        if args.action in ("status", "stop"):
            return service_result(args.action, args.json)
        root = get_root(getattr(args, "project", "."))
        test = test_argv(args.test_command) if hasattr(args, "test_command") else []
        session = None
        if hasattr(args, "resume"):
            session = args.resume if args.action is None else resume(root, args.resume or None)
        if args.action is None:
            return interactive(root, test, session)
        if not args.task.strip():
            raise ValueError("Enter a task.")
        result = run_turn(root, args.task, test, session, args.yes, Transcript(args.json))
        if result.get("cancelled"):
            return 130
        return 0 if result.get("success") else 1
    except KeyboardInterrupt:
        if getattr(args, "json", False):
            print(json.dumps({"type": "result", "success": False, "cancelled": True, "message": "Stopped."}))
        return 130
    except (ValueError, OSError, EOFError, RuntimeError) as exc:
        if getattr(args, "json", False):
            print(json.dumps({"type": "result", "success": False, "error": str(exc)}))
        else:
            say(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
