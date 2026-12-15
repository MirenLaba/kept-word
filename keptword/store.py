"""Where KeptWord keeps its files, and small helpers for reading and writing them.

Everything lives in one folder, ``.keptword/`` inside your project root:

    .keptword/rules.json        your rules (or rules.yaml / rules.yml if PyYAML is installed)
    .keptword/journal.jsonl     one line per gate run (append-only)
    .keptword/blocks.jsonl      the queue of stops that must be reviewed
    .keptword/instructions.jsonl  the owner's instructions, recorded word for word
    .keptword/state.json        small state flags (for example "snapshot not yet reconciled")
    .keptword/.lock             empty; lets parallel runs write one after another
    .keptword/snapshots/        state snapshots taken before context compaction
"""
from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
import time
from typing import IO, Any, Callable, Dict, Iterator, List, Optional

GATES_DIR = ".keptword"
RULE_FILE_NAMES = ("rules.json", "rules.yaml", "rules.yml")
LOCK_SECONDS = 20.0

if os.name == "nt":
    import msvcrt

    def _try_lock(fh: IO[bytes]) -> bool:
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def _unlock(fh: IO[bytes]) -> None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def _try_lock(fh: IO[bytes]) -> bool:
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            return False

    def _unlock(fh: IO[bytes]) -> None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def now() -> str:
    """Local time with UTC offset, e.g. 2026-01-31T18:05:00+02:00."""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


class Store:
    def __init__(self, root: Optional[str] = None) -> None:
        root = (
            root
            or os.environ.get("KEPTWORD_ROOT")
            or os.environ.get("CLAUDE_PROJECT_DIR")
            or os.getcwd()
        )
        self.root = os.path.abspath(root)
        self.dir = os.path.join(self.root, GATES_DIR)
        self._locked = False

    def path(self, *parts: str) -> str:
        return os.path.join(self.dir, *parts)

    def rules_path(self) -> Optional[str]:
        for name in RULE_FILE_NAMES:
            p = self.path(name)
            if os.path.exists(p):
                return p
        return None

    def ensure(self) -> None:
        os.makedirs(self.dir, exist_ok=True)

    # --- safe access when several agents or hooks run at once -------------------
    @contextlib.contextmanager
    def lock(self) -> Iterator[None]:
        """One writer at a time. The system frees the lock if a process dies; nested use is fine."""
        if self._locked:
            yield
            return
        self.ensure()
        with io.open(self.path(".lock"), "a+b") as fh:
            deadline = time.monotonic() + LOCK_SECONDS
            while not _try_lock(fh):
                if time.monotonic() > deadline:
                    raise RuntimeError("%s is locked by another process" % self.dir)
                time.sleep(0.02)
            self._locked = True
            try:
                yield
            finally:
                self._locked = False
                _unlock(fh)

    def write_text(self, path: str, text: str) -> None:
        """Replace a file in one step: a reader sees the old or the new content, never a half."""
        with self.lock():
            tmp = path + ".tmp"
            with io.open(tmp, "w", encoding="utf-8", errors="backslashreplace") as fh:
                fh.write(text)
            _retry(lambda: os.replace(tmp, path))

    # --- JSON Lines -------------------------------------------------------
    def read_jsonl(self, name: str) -> List[Dict[str, Any]]:
        p = self.path(name)
        if not os.path.exists(p):
            return []
        rows = []
        with _retry(lambda: io.open(p, encoding="utf-8", errors="replace")) as fh:
            for line in fh:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue  # a damaged line must not stop the gate
                if isinstance(row, dict):
                    rows.append(row)
        return rows

    def append_jsonl(self, name: str, record: Dict[str, Any]) -> None:
        with self.lock():
            # backslashreplace writes a lone surrogate as a \u escape, which is valid JSON
            with _retry(lambda: io.open(self.path(name), "a", encoding="utf-8", errors="backslashreplace")) as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def write_jsonl(self, name: str, rows: List[Dict[str, Any]]) -> None:
        self.write_text(self.path(name), "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))

    def journal(self, event: str, **fields: Any) -> None:
        rec = {"ts": now(), "event": event}
        rec.update(fields)
        self.append_jsonl("journal.jsonl", rec)

    # --- state flags ----------------------------------------------------------
    def read_state(self) -> Dict[str, Any]:
        """The flags; a damaged file counts as "not reconciled", so it cannot open the gates."""
        p = self.path("state.json")
        if not os.path.exists(p):
            return {}
        try:
            with _retry(lambda: io.open(p, encoding="utf-8")) as fh:
                state = json.load(fh)
        except (OSError, ValueError):
            state = None
        return state if isinstance(state, dict) else {"pending_reconcile": True, "damaged": True}

    def update_state(self, **flags: Any) -> Dict[str, Any]:
        with self.lock():
            state = self.read_state()
            state.pop("damaged", None)
            state.update(flags)
            self.write_text(self.path("state.json"), json.dumps(state, ensure_ascii=False, indent=2))
        return state


def _retry(action: Callable[[], Any], seconds: float = 2.0) -> Any:
    """Windows refuses to open or replace a file for the moment another process is using it."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return action()
        except PermissionError:
            if os.name != "nt" or time.monotonic() > deadline:
                raise
            time.sleep(0.02)


def next_id(rows: List[Dict[str, Any]], prefix: str) -> str:
    n = 0
    for r in rows:
        rid = str(r.get("id", ""))
        if rid.startswith(prefix + "-"):
            try:
                n = max(n, int(rid.split("-", 1)[1]))
            except ValueError:
                pass
    return "%s-%04d" % (prefix, n + 1)
