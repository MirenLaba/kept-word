"""The gates themselves: `before <action>` and `check-finish`."""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional, Tuple

from . import blocks, checks, memory
from . import rules as rules_mod
from .store import Store

FINISH = "finish"   # the special action of check-finish; it needs no rules of its own

RECONCILE_RULE = {
    "id": "GATES-RECONCILE",
    "severity": "stop",
    "why": "After context compaction an agent continues from a summary and loses details.",
    "text": "A snapshot was taken before compaction and has not been reconciled. "
            "Read .keptword/snapshots/latest.md, check it, then run: kept-word reconcile --note \"...\"",
}

UNKNOWN_RULE = {
    "id": "GATES-UNKNOWN-ACTION",
    "severity": "stop",
    "why": "A misspelled or forgotten action name would otherwise pass without a single check.",
    "text": "No rule names this action. Check the spelling, or ask the owner for a rule whose "
            "applies_to names it (a rule without a check is enough).",
}
BUILT_IN = {RECONCILE_RULE["id"], UNKNOWN_RULE["id"]}   # never overridable


def load(store: Store) -> Tuple[Dict[str, Any], List[Dict[str, Any]], str]:
    path = store.rules_path()
    if not path:
        raise rules_mod.RulesError("no rules file in %s (run: kept-word init)" % store.dir)
    settings, rules = rules_mod.load(path)
    return settings, rules, rules_mod.rules_dir(path)


def evaluate(store: Store, action: str, params: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    settings, rules, rdir = load(store)
    ctx = {"root": store.root, "rules_dir": rdir, "action": action, "params": dict(params or {})}
    results = []
    state = store.read_state()
    if state.get("pending_reconcile"):
        results.append(dict(RECONCILE_RULE, ok=False, kind="built-in",
                            detail="state.json is damaged - treated as not reconciled"
                            if state.get("damaged") else "snapshot not reconciled"))
    if action != FINISH and not rules_mod.known(rules, action):
        results.append(dict(UNKNOWN_RULE, ok=False, detail="unknown action: %s" % action, kind="built-in"))
    for r in rules:
        if not rules_mod.applies(r, action):
            continue
        chk = r.get("check")
        if chk:
            ok, detail = checks.run(chk, ctx)
            kind = chk["type"]
        else:
            ok, detail, kind = True, "reminder", "reminder"
        results.append({"id": r["id"], "severity": r["severity"], "ok": ok, "detail": detail,
                        "text": r["text"], "why": r["why"], "kind": kind})
    stops = [x for x in results if not x["ok"] and x["severity"] == "stop"]
    return {"action": action, "params": ctx["params"], "results": results,
            "blocked": bool(stops), "stops": [x["id"] for x in stops], "settings": settings}


def before(store: Store, action: str, params: Optional[Dict[str, str]] = None,
           override: Optional[str] = None) -> Dict[str, Any]:
    rep = evaluate(store, action, params)
    rep["overridden"] = False
    if rep["blocked"]:
        if override and rep["settings"].get("allow_override", False) \
                and not BUILT_IN.intersection(rep["stops"]):
            for x in rep["results"]:
                if not x["ok"] and x["severity"] == "stop":
                    blocks.add(store, "override", x["detail"], action, x["id"], override=override)
            rep["overridden"] = True
            rep["blocked"] = False
        else:
            for x in rep["results"]:
                if not x["ok"] and x["severity"] == "stop":
                    blocks.add(store, "gate", x["detail"], action, x["id"])
    store.journal("before", action=action, params=rep["params"],
                  result="BLOCKED" if rep["blocked"] else ("OVERRIDDEN" if rep["overridden"] else "PASS"),
                  failed=[x["id"] for x in rep["results"] if not x["ok"]], override=override,
                  files=file_hashes(store, rep["params"]))
    return rep


def file_hashes(store: Store, params: Dict[str, str]) -> Dict[str, str]:
    """sha256 of every parameter that names an existing file: proof of WHICH version was checked."""
    out = {}
    for k, v in sorted(params.items()):
        if not isinstance(v, str) or not v or len(v) > 1024:
            continue
        p = v if os.path.isabs(v) else os.path.join(store.root, v)
        try:
            if os.path.isfile(p):
                h = hashlib.sha256()
                with open(p, "rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 16), b""):
                        h.update(chunk)
                out[k] = h.hexdigest()
        except (OSError, ValueError):
            continue
    return out


def check_finish(store: Store, task: str, evidence: List[str], evidence_cmds: List[str],
                 instruction: Optional[str]) -> Dict[str, Any]:
    problems = []
    if not task or not task.strip():
        problems.append("--task is empty: say what is being finished")
    if not evidence and not evidence_cmds:
        problems.append("no evidence: give --evidence <file> or --evidence-cmd <command>")
    for e in evidence:
        p = e if os.path.isabs(e) else os.path.join(store.root, e)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            problems.append("evidence file missing or empty: %s" % e)
    for c in evidence_cmds:
        ok, detail = checks.run({"type": "command_exit_zero", "command": c, "literal": True},
                                {"root": store.root, "params": {}})
        if not ok:
            problems.append("evidence command failed (%s): %s" % (detail, c))
    instr = None
    if not instruction:
        problems.append("no owner instruction linked: give --instruction <id> or --instruction latest "
                        "(record it first with: kept-word log-instruction \"...\")")
    else:
        instr = memory.find_instruction(store, instruction)
        if not instr:
            problems.append("instruction %s is not in the log" % instruction)
    rep = evaluate(store, FINISH)
    for x in rep["results"]:
        if not x["ok"] and x["severity"] == "stop":
            problems.append("rule %s: %s (%s)" % (x["id"], x["text"], x["detail"]))
            blocks.add(store, "finish", x["detail"], FINISH, x["id"])
    ok = not problems
    store.journal("finish", task=task, result="PASS" if ok else "BLOCKED", evidence=evidence,
                  evidence_cmds=evidence_cmds, instruction=instr["id"] if instr else instruction,
                  problems=problems)
    return {"ok": ok, "problems": problems, "instruction": instr, "results": rep["results"]}
