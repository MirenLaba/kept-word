"""Owner instructions (word for word), snapshots before compaction, reconciliation after."""
from __future__ import annotations

import hashlib
import io
import os
from typing import Any, Dict, List, Optional

from . import blocks
from .store import Store, next_id, now

INSTR = "instructions.jsonl"


def _norm(text: str) -> str:
    return " ".join((text or "").split())


def _digest(text: str) -> str:
    return hashlib.sha256(_norm(text).encode("utf-8", "surrogatepass")).hexdigest()


def log_instruction(store: Store, text: str, source: str = "owner") -> Dict[str, Any]:
    if not text or not text.strip():
        raise ValueError("instruction text is empty")
    digest = _digest(text)
    with store.lock():
        rows = store.read_jsonl(INSTR)
        # The same message recorded twice in a row (by a hook and by the agent) is one entry. An
        # older equal text ("yes") is not: the new one must become the latest.
        if rows and rows[-1].get("sha256") == digest:
            return rows[-1]
        rec = {"id": next_id(rows, "I"), "ts": now(), "source": source, "text": text, "sha256": digest}
        store.append_jsonl(INSTR, rec)
        return rec


def is_logged(store: Store, text: str) -> bool:
    d = _digest(text)
    return any(r.get("sha256") == d for r in store.read_jsonl(INSTR))


def find_instruction(store: Store, ref: str) -> Optional[Dict[str, Any]]:
    rows = store.read_jsonl(INSTR)
    if not rows:
        return None
    if ref == "latest":
        return rows[-1]
    for r in rows:
        if r.get("id") == ref:
            return r
    return None


def last_instructions(store: Store, n: int = 10) -> List[Dict[str, Any]]:
    return store.read_jsonl(INSTR)[-n:]


def _head(path: str, lines: int) -> str:
    try:
        with io.open(path, encoding="utf-8", errors="replace") as fh:
            out = []
            for i, line in enumerate(fh):
                if i >= lines:
                    out.append("... (truncated)\n")
                    break
                out.append(line)
            return "".join(out)
    except OSError as e:
        return "(could not read: %s)\n" % e


DEFAULT_CHECKLIST = [
    "Re-read the owner's last instructions above - word for word, not from memory.",
    "Compare the open stops above with what you are about to do.",
    "Check that every task you were about to call 'done' has evidence.",
]


def snapshot(store: Store, settings: Dict[str, Any], reason: str = "manual") -> str:
    store.ensure()
    os.makedirs(store.path("snapshots"), exist_ok=True)
    ts = now()
    parts = ["# State snapshot", "", "- Taken: %s" % ts, "- Reason: %s" % reason, ""]
    parts += ["## Owner's last instructions (verbatim)", ""]
    instr = last_instructions(store, int(settings.get("snapshot_instructions", 10)))
    parts += ["- %s (%s): %s" % (r["id"], r["ts"], r["text"]) for r in instr] or ["- none recorded"]
    parts += ["", "## Open stops waiting for review", ""]
    ob = blocks.list_blocks(store)
    parts += ["- %s [%s] %s - %s" % (b["id"], b.get("rule_id") or b.get("source"),
                                    b.get("action", ""), b.get("detail", "")) for b in ob] or ["- none"]
    parts += ["", "## Recent gate runs", ""]
    for j in store.read_jsonl("journal.jsonl")[-int(settings.get("snapshot_journal", 15)):]:
        parts.append("- %s %s %s %s" % (j.get("ts"), j.get("event"), j.get("action", ""),
                                        j.get("result", "")))
    for rel in settings.get("snapshot_include", []) or []:
        p = rel if os.path.isabs(rel) else os.path.join(store.root, rel)
        parts += ["", "## File: %s" % rel, "", "```", _head(p, 60).rstrip("\n"), "```"]
    parts += ["", "## After compaction: verify before continuing", ""]
    for item in DEFAULT_CHECKLIST + list(settings.get("reconcile_checklist", []) or []):
        parts.append("- [ ] %s" % item)
    parts += ["", "Then run: kept-word reconcile --note \"what you checked and what you found\"", ""]
    body = "\n".join(parts)
    stamp = ts.replace(":", "").replace("-", "")[:15]
    path = store.path("snapshots", "SNAPSHOT-%s.md" % stamp)
    for target in (path, store.path("snapshots", "latest.md")):
        store.write_text(target, body)
    store.update_state(pending_reconcile=True, snapshot=path, snapshot_ts=ts)
    store.journal("snapshot", reason=reason, path=path)
    return path


MIN_NOTE = 15


def reconcile(store: Store, note: str) -> Dict[str, Any]:
    note = (note or "").strip()
    if len(note) < MIN_NOTE:
        raise ValueError("--note must say what you checked and what you found "
                         "(at least %d characters)" % MIN_NOTE)
    if not store.read_state().get("pending_reconcile"):
        raise ValueError("nothing to reconcile: no snapshot is waiting")
    state = store.update_state(pending_reconcile=False, reconciled=now(), reconcile_note=note)
    store.journal("reconcile", note=note, snapshot=state.get("snapshot"))
    return state
