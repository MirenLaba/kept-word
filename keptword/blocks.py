"""The review queue for stops.

A stop is not an obstacle to route around. It means the rules did not foresee
something. Every stop (and every override) is written here, and an entry can be
closed only by describing how the *system* was improved - the rule is refined,
never silently weakened.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .store import Store, next_id, now

FILE = "blocks.jsonl"
MIN_HOW = 15  # characters; "fixed" is not a description


def add(store: Store, source: str, detail: str, action: str = "", rule_id: str = "",
        override: Optional[str] = None) -> Dict[str, Any]:
    with store.lock():
        return _add(store, source, detail, action, rule_id, override)


def _add(store: Store, source: str, detail: str, action: str, rule_id: str,
         override: Optional[str]) -> Dict[str, Any]:
    rows = store.read_jsonl(FILE)
    if not override:
        for r in rows:
            if (r.get("status") == "open" and r.get("rule_id") == rule_id
                    and r.get("action") == action and rule_id and not r.get("override")):
                r["count"] = int(r.get("count", 1)) + 1
                r["last_seen"] = now()
                r["detail"] = detail
                store.write_jsonl(FILE, rows)
                return r
    rec = {
        "id": next_id(rows, "B"), "status": "open", "created": now(), "last_seen": now(),
        "count": 1, "source": source, "action": action, "rule_id": rule_id, "detail": detail,
    }
    if override:
        rec["override"] = override
    rows.append(rec)
    store.write_jsonl(FILE, rows)
    return rec


def list_blocks(store: Store, include_closed: bool = False) -> List[Dict[str, Any]]:
    rows = store.read_jsonl(FILE)
    return rows if include_closed else [r for r in rows if r.get("status") == "open"]


def close(store: Store, block_id: str, how: str, with_owner: bool = False) -> Dict[str, Any]:
    how = (how or "").strip()
    if len(how) < MIN_HOW:
        raise ValueError("--how must describe what was improved in the rules or the system "
                         "(at least %d characters)" % MIN_HOW)
    with store.lock():
        return _close(store, block_id, how, with_owner)


def _close(store: Store, block_id: str, how: str, with_owner: bool) -> Dict[str, Any]:
    rows = store.read_jsonl(FILE)
    for r in rows:
        if r.get("id") == block_id:
            if r.get("status") != "open":
                raise ValueError("%s is already closed" % block_id)
            r.update(status="closed", closed=now(), how=how, with_owner=bool(with_owner))
            store.write_jsonl(FILE, rows)
            store.journal("block-closed", id=block_id, how=how)
            return r
    raise KeyError(block_id)
