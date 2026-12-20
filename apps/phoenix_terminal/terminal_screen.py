"""Full-screen terminal client. Only the UI thread touches terminal widgets."""
import asyncio
from concurrent.futures import Future
from pathlib import Path
import sys
import threading

sys.path.insert(0, str(Path(__file__).with_name("terminal-ui.zip")))
from prompt_toolkit.application import Application
from prompt_toolkit.completion import WordCompleter
from prompt_toolkit.document import Document
from prompt_toolkit.filters import Condition
from prompt_toolkit.history import InMemoryHistory
from prompt_toolkit.key_binding import KeyBindings
from prompt_toolkit.layout import ConditionalContainer, HSplit, Layout, VSplit, Window
from prompt_toolkit.layout.controls import FormattedTextControl
from prompt_toolkit.layout.containers import WindowAlign
from prompt_toolkit.layout.processors import AfterInput, ConditionalProcessor
from prompt_toolkit.lexers import Lexer
from prompt_toolkit.styles import Style
from prompt_toolkit.widgets import TextArea

from cli import activity_label, readable, worker_label


ROLES = {"router": "D1 router", "gatekeeper": "Gatekeeper", "writer": "Writer",
         "root_cause": "Investigator", "edge_cases": "Edge cases", "reviewer": "Reviewer"}
STYLE = Style.from_dict({
    "": "bg:#111a27 #e0e6ef", "brand": "bold #ffb473", "bar": "bg:#1e3044 #aebed1",
    "section": "bold #becbd9", "muted": "#91a5ba", "active": "bold #62ddd9",
    "warn": "bold #ffa2a8", "user": "bold #e0e6ef", "reply": "bold #ffb473",
    "panel": "bg:#162335 #e0e6ef",
    "line": "#385069", "composer": "bg:#1a2a3d #f2f5f9", "footer": "bg:#182637 #a9bdcf",
})


class ChatColors(Lexer):
    def lex_document(self, document):
        def line(index):
            value = document.lines[index]
            for prefix, color in (("YOU", "user"), ("PHOENIX", "reply"), ("+", "active"), ("-", "warn")):
                if value == prefix or (len(prefix) == 1 and value.startswith(prefix)):
                    return [("class:" + color, value)]
            return [("", value)]
        return line


def label(content, style="", **kwargs):
    return Window(FormattedTextControl(content), style=style, char=" ", **kwargs)


class TerminalScreen:
    def __init__(self, root, demo=False):
        self.root = str(root)
        self.demo = demo
        self.cancel = threading.Event()
        self.activity, self.active_roles = [], set()  # per-turn transcript protocol
        self.last_diff = self.displayed_diff = ""
        self.jobs = {}
        self.status = "Ready"
        self.pending = None
        self.approval = False
        self.follow = True
        self.closed = False
        self.text = TextArea(read_only=True, focusable=False, wrap_lines=True, lexer=ChatColors())
        self.editor = TextArea(multiline=True, height=lambda: min(4, self.editor.text.count("\n") + 1), style="class:composer",
                               input_processors=[ConditionalProcessor(AfterInput([("class:muted", "Message Phoenix…")]),
                                                                      Condition(lambda: not self.editor.text))],
                               history=InMemoryHistory(), complete_while_typing=False,
                               completer=WordCompleter("/help /new /resume /status /test /diff /details /undo /exit".split(),
                                                      sentence=True))
        if demo:
            self.editor.buffer.document = Document("Fix the failing maintenance tests. Use a team of four workers.")
        self.keys = KeyBindings()
        self.bind_keys()
        wide = Condition(lambda: self.app.output.get_size().columns >= 92 and self.app.output.get_size().rows >= 20)
        rule = lambda: Window(height=1, char="─", style="class:line")
        side = HSplit([label("  ENGINE", "class:section", height=1),
                       label(self.engine_lines, height=4), rule(),
                       label(self.worker_heading, "class:section", height=1), label(self.worker_lines)],
                      width=33, style="class:panel")
        welcome = ("Press Enter to try a four-worker repair. You can review the patch first."
                   if demo else "Ask a question, or use /test to select a failing test.")
        chat = HSplit([ConditionalContainer(label(welcome, "class:muted", wrap_lines=True, dont_extend_height=True),
                                            Condition(lambda: not self.text.text)), self.text])
        body = VSplit([Window(width=2, char=" "), chat, ConditionalContainer(Window(width=1, char="│", style="class:line"), wide),
                       ConditionalContainer(side, wide)])
        compact = ConditionalContainer(label(self.compact_lines, "class:panel", height=lambda: len(self.jobs) + 1), ~wide)
        waiting = Condition(lambda: self.approval)
        composer = VSplit([label("  › ", "class:brand", width=4), self.editor], style="class:composer")
        project = "Practice project" if self.demo else Path(self.root).name or self.root
        header = VSplit([label("  ◆ Phoenix Terminal", "class:brand", width=21),
                         label(readable(project) + "  ", align=WindowAlign.RIGHT)], height=1, style="class:bar")
        layout = HSplit([header, rule(), body, compact, rule(),
                         ConditionalContainer(composer, ~waiting),
                         ConditionalContainer(label("  Apply this patch?   Y apply   N decline", "class:warn", height=1), waiting),
                         label(self.footer, "class:footer", height=1)])
        self.app = Application(layout=Layout(layout, self.editor), key_bindings=self.keys,
                               style=STYLE, full_screen=True, mouse_support=False)

    def footer(self):
        hint = "Y / N decide" if self.approval else ("Enter to send" if self.pending else "Ctrl+C to stop")
        return "  " + hint + "   /help   │   " + self.status

    def worker_heading(self):
        count = sum(self.jobs.get(role, {}).get("status") == "started" for role in list(ROLES)[2:])
        return f"  WORKERS   {count} / 4 active"

    def slot(self, role, compact=False):
        job = self.jobs.get(role, {})
        state = job.get("status", "idle")
        color = {"started": "active", "loading": "active", "unavailable": "warn"}.get(state, "muted")
        mark = {"started": "●", "loading": "◐", "completed": "✓", "unavailable": "!"}.get(state, "○")
        device = readable(job.get("device", "")).split(" · ")[0]
        device = device.removeprefix("NVIDIA GeForce ").removesuffix(" Laptop GPU")
        device = {"AMD Radeon(TM) Graphics": "Radeon iGPU", "Phoenix NPU1": "NPU"}.get(device, device)
        phase = job.get("phase", "")
        task = {"consult": "investigating", "review": "reviewing", "edit": "writing",
                "route": "routing", "chat": "replying"}.get(phase, "working") if state == "started" else state
        model = readable(job.get("model", ""))
        name = ROLES[role]
        row = ("class:" + color, f"  {mark} {name:<13} {task}")
        detail = " / ".join(x for x in (model, device) if x)
        if b := job.get("breath"):
            detail = f"{model} {device} · {b['mode']} · {b['available']}"
            if b['level']!='green': color='warn'
            row = ("class:" + color, row[1])
        if compact:
            return (row[0], row[1] + (" · " + detail if detail else ""))
        return [row, ("class:muted", "\n    " + detail)] if detail else [row]

    def group(self, roles):
        rows = []
        for role in roles:
            if rows:
                rows.append(("", "\n"))
            rows.extend(self.slot(role))
        return rows

    def engine_lines(self):
        return self.group(("router", "gatekeeper"))

    def worker_lines(self):
        rows = self.group(list(ROLES)[2:])
        readings = [(r,j['breath']) for r,j in self.jobs.items() if j.get('breath')]
        if readings:
            role,b=min(readings,key=lambda item:item[1]['available']/item[1]['capacity'])
            rows.extend([("class:section","\n\n  BREATH · "+ROLES[role]),
                         ("class:muted",f"\n  Last · {b['available']} free\n  {b['uncached']} new · {b['cached']} cached")])
        return rows

    def compact_lines(self):
        rows = [("class:section", self.worker_heading())]
        for role in ROLES:
            if role in self.jobs:
                rows.extend([("", "\n"), self.slot(role, True)])
        return rows

    def add_text(self, text):
        buf = self.text.buffer
        body = (buf.text + "\n\n" if buf.text else "") + readable(text)
        pos = len(body) if self.follow else min(buf.cursor_position, len(body))
        buf.set_document(Document(body, pos), bypass_readonly=True)

    def post(self, fn, *args):
        if not self.closed:
            self.loop.call_soon_threadsafe(fn, *args)

    def message(self, text):
        self.post(self.add_text, text)

    def reset(self):
        def clear():
            self.jobs.clear()
            self.text.buffer.set_document(Document(""), bypass_readonly=True)
            self.follow = True
        self.post(clear)

    def update(self, e):
        kind = e["type"]
        if kind == "model" and e.get("role") in ROLES:
            self.jobs[e["role"]] = e
        elif kind in ("team", "team_plan", "status"):
            self.status = readable(activity_label(e)).replace("\n", " ")
        elif kind == "diff":
            self.add_text("Proposed patch\n" + e["diff"])
        elif kind == "test":
            self.add_text(f"Test · {e['phase']} · exit {e.get('exit_code')}\n" +
                          "\n".join((e.get("output") or "").rstrip().splitlines()[-8:]))
        elif kind == "result":
            for role, job in self.jobs.items():
                if job.get("status") in ("started", "loading"):
                    self.jobs[role] = dict(job, status="stopped")
            self.add_text("PHOENIX\n" + (e.get("reply") or e.get("message") or e.get("error") or "Finished."))
        self.app.invalidate()

    def event(self, e):
        if e["type"] == "diff":
            self.last_diff = self.displayed_diff = e["diff"]
        if e["type"] in ("team", "team_plan", "status", "model"):
            self.activity.append(e)
        self.post(self.update, e)

    def details(self):
        rows = []
        for e in self.activity:
            rows.append(worker_label(e) if e["type"] == "model" else activity_label(e))
            capacity, prompt, generated = (e.get(k) for k in ("capacity", "prompt_tokens", "generated_tokens"))
            if all(isinstance(n, int) and n >= 0 for n in (capacity, prompt, generated)):
                rows.append(f"  {max(0, capacity - prompt - generated):,} of {capacity:,} context tokens left")
            if e.get("detail"):
                rows.append("  " + str(e["detail"]))
        self.message("\n".join(rows) or "No activity recorded yet.")

    def question(self, approve=False):
        answer = Future()
        def ready():
            if self.closed or (approve and self.cancel.is_set()):
                answer.set_result(False if approve else "/exit")
                return
            self.pending, self.approval = answer, approve
            self.status = "Awaiting approval" if approve else "Ready"
            self.app.invalidate()
        self.post(ready)
        return answer.result()

    def read(self):
        return self.question()

    def approve(self, diff, automatic):
        if not diff:
            return False
        if self.displayed_diff != diff:
            self.event({"type": "diff", "diff": diff})
        return automatic or self.question(True)

    def answer(self, value):
        future, self.pending = self.pending, None
        self.approval = False
        self.status = "Working"
        future.set_result(value)
        self.app.invalidate()

    def bind_keys(self):
        kb = self.keys
        normal = Condition(lambda: self.pending is not None and not self.approval)
        waiting = Condition(lambda: self.approval)

        @kb.add("enter", filter=normal)
        def submit(event):
            value = self.editor.text.strip()
            if value:
                self.editor.buffer.append_to_history()
                self.editor.buffer.reset()
                self.follow = True
                self.add_text("YOU\n" + value)
                if not value.startswith("/"):
                    self.jobs.clear()
                self.cancel.clear()
                self.answer(value)

        @kb.add("escape", "enter", filter=normal)
        def newline(event):
            self.editor.buffer.insert_text("\n")

        @kb.add("y", filter=waiting)
        def accept(event):
            self.answer(True)

        @kb.add("n", filter=waiting)
        @kb.add("escape", filter=waiting)
        def decline(event):
            self.answer(False)

        @kb.add("c-c")
        def cancel(event):
            if self.approval or self.pending is None:
                self.cancel.set()
                if self.approval:
                    self.answer(False)
                self.status = "Stopping"
            elif self.editor.text:
                self.editor.buffer.reset()
            else:
                self.answer("/exit")

        @kb.add("c-d", filter=normal)
        def exit_screen(event):
            self.answer("/exit")

        @kb.add("pageup")
        @kb.add("pagedown")
        def scroll(event):
            buf = self.text.buffer
            step = max(1, self.app.output.get_size().rows - 8)
            if event.key_sequence[-1].key == "pageup":
                buf.cursor_up(step)
                self.follow = False
            else:
                buf.cursor_down(step)
                self.follow = buf.document.on_last_line

    def run(self, controller):
        def start():
            self.loop = asyncio.get_running_loop()
            def serve():
                try:
                    controller(self)
                except Exception as error:
                    self.post(lambda exc=error: self.app.exit(exception=exc))
                else:
                    self.post(self.app.exit)
            threading.Thread(target=serve, name="phoenix-screen", daemon=True).start()
        try:
            self.app.run(pre_run=start)
        finally:
            self.closed = True
            self.cancel.set()
            if self.pending and not self.pending.done():
                self.pending.set_result(False if self.approval else "/exit")
        return 0
