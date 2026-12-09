"""Where KeptWord keeps its files, and small helpers for reading and writing them.

Everything lives in one folder, ``.keptword/`` inside your project root:

    .keptword/rules.json        your rules (or rules.yaml / rules.yml if PyYAML is installed)
    .keptword/journal.jsonl     one line per gate run (append-only)
    .keptword/blocks.jsonl      the queue of stops that must be reviewed
    .keptword/instructions.jsonl  the owner's instructions, recorded word for word
    .keptword/state.json        small state flags (for example "snapshot not yet reconciled")
    .keptword/snapshots/        state snapshots taken before context compaction
"""
from __future__ import annotations

import datetime
import io
import json
import os
from typing import Any, Dict, List, Optional

GATES_DIR = ".keptword"
RULE_FILE_NAMES = ("rules.json", "rules.yaml", "rules.yml")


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

    # --- JSON Lines -------------------------------------------------------
    def read_jsonl(self, name: str) -> List[Dict[str, Any]]:
        p = self.path(name)
        if not os.path.exists(p):
            return []
        rows = []
        with io.open(p, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue  # a damaged line must not stop the gate
        return rows

    def append_jsonl(self, name: str, record: Dict[str, Any]) -> None:
        self.ensure()
        with io.open(self.path(name), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def write_jsonl(self, name: str, rows: List[Dict[str, Any]]) -> None:
        self.ensure()
        tmp = self.path(name + ".tmp")
        with io.open(tmp, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path(name))

    def journal(self, event: str, **fields: Any) -> None:
        rec = {"ts": now(), "event": event}
        rec.update(fields)
        self.append_jsonl("journal.jsonl", rec)

    # --- state flags ----------------------------------------------------------
    def read_state(self) -> Dict[str, Any]:
        p = self.path("state.json")
        if not os.path.exists(p):
            return {}
        try:
            with io.open(p, encoding="utf-8") as fh:
                return json.load(fh)
        except ValueError:
            return {}

    def write_state(self, state: Dict[str, Any]) -> None:
        self.ensure()
        with io.open(self.path("state.json"), "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)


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
