"""Project-scoped local session history and undo records."""
import base64
from contextlib import closing
import hashlib
import json
import os
import sqlite3
import time
import uuid

from coding import replace_checked, safe_path


class Sessions:
    def __init__(self, folder):
        self.file = folder / "sessions.sqlite3"
        with closing(sqlite3.connect(self.file)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, root TEXT NOT NULL, updated REAL NOT NULL);
                CREATE TABLE IF NOT EXISTS turns(id INTEGER PRIMARY KEY, session TEXT NOT NULL,
                    prompt TEXT NOT NULL, reply TEXT NOT NULL, undo TEXT);
                CREATE INDEX IF NOT EXISTS turns_session ON turns(session, id);
            """)

    def select(self, root, session, latest=False):
        root = os.path.normcase(str(root))
        with closing(sqlite3.connect(self.file)) as db, db:
            if session or latest:
                row = (db.execute("SELECT id FROM sessions WHERE root=? AND id=?", (root, session)) if session else
                       db.execute("SELECT id FROM sessions WHERE root=? ORDER BY updated DESC LIMIT 1", (root,))).fetchone()
                if not row:
                    raise ValueError("No matching saved session in this project.")
                return row[0]
            session = uuid.uuid4().hex
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (session, root, time.time()))
            return session

    def history(self, session, limit):
        with closing(sqlite3.connect(self.file)) as db, db:
            turns = list(db.execute("SELECT prompt, reply FROM turns WHERE session=? ORDER BY id DESC LIMIT ?", (session, limit)))
        return [{"role": role, "content": text} for pair in reversed(turns)
                for role, text in zip(("user", "assistant"), pair)]

    def save(self, session, prompt, reply, undo):
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("INSERT INTO turns(session,prompt,reply,undo) VALUES(?,?,?,?)",
                       (session, prompt, reply, json.dumps(undo) if undo else None))
            db.execute("UPDATE sessions SET updated=? WHERE id=?", (time.time(), session))

    def undo(self, session, root):
        with closing(sqlite3.connect(self.file)) as db, db:
            row = db.execute("SELECT id, undo FROM turns WHERE session=? AND undo IS NOT NULL ORDER BY id DESC LIMIT 1", (session,)).fetchone()
            if not row:
                raise ValueError("This session has no remaining edits to undo.")
            changes = json.loads(row[1])
            for item in changes:
                path = safe_path(root, item["path"])
                if hashlib.sha256(path.read_bytes()).hexdigest() != item["after_sha256"]:
                    raise ValueError(f"{item['path']} has changed since Phoenix edited it. Your edit was preserved.")
            # Each completed restoration is journaled so a partial undo is retryable.
            while changes:
                item = changes[0]
                replace_checked(root, item["path"], item["after_sha256"], base64.b64decode(item["before_b64"], validate=True))
                changes.pop(0)
                db.execute("UPDATE turns SET undo=? WHERE id=?", (json.dumps(changes) if changes else None, row[0]))
                db.commit()
