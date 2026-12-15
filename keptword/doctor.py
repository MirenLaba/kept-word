"""`kept-word doctor`: check the whole setup and say, in plain words, what to fix.

Each finding is ``(level, message)`` with level ``OK``, ``WARN`` or ``FAIL``.
Only ``FAIL`` makes the command exit with 1. Nothing is written anywhere.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
from typing import List, Tuple

from . import rules as rules_mod
from .store import Store

Finding = Tuple[str, str]

HOOK_EVENTS = {
    "PreToolUse": "pre-tool-use",
    "PreCompact": "pre-compact",
    "SessionStart": "session-start",
    "Stop": "stop",
}

# `kept-word hook x`, `kw hook x`, `python -m keptword hook x`, "C:/.../kept-word.exe" hook x
HOOK_COMMAND = re.compile(r"\b(?:kept-word|keptword|kw)(?:\.exe)?[\"']?\s+hook\s")


def _claude_hooks(root: str) -> List[str]:
    """Return the KeptWord hook events found in Claude Code settings of this project."""
    found = []
    for name in ("settings.json", "settings.local.json"):
        p = os.path.join(root, ".claude", name)
        if not os.path.exists(p):
            continue
        try:
            with io.open(p, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            continue
        for event, groups in (data.get("hooks") or {}).items():
            for g in groups or []:
                for h in (g or {}).get("hooks", []) or []:
                    cmd = str(h.get("command", ""))
                    if HOOK_COMMAND.search(cmd):
                        found.append(event)
    return sorted(set(found))


def run(store: Store) -> List[Finding]:
    out: List[Finding] = []
    v = sys.version_info
    out.append(("OK" if v >= (3, 9) else "FAIL", "Python %d.%d.%d%s" % (
        v[0], v[1], v[2], "" if v >= (3, 9) else " - KeptWord needs Python 3.9 or newer")))
    out.append(("OK" if shutil.which("kept-word") else "WARN",
                "the `kept-word` command is on PATH" if shutil.which("kept-word") else
                "the `kept-word` command is not on PATH - use `python -m keptword ...` in hooks, "
                "or install the package (`pip install -e <path-to-kept-word>`)"))
    out.append(("OK", "project root: %s" % store.root))
    path = store.rules_path()
    if not path:
        out.append(("FAIL", "no rules file in %s - run `kept-word init` in your project folder" % store.dir))
        return out
    try:
        data = rules_mod.load_file(path)
    except rules_mod.RulesError as e:
        out.append(("FAIL", str(e)))
        return out
    problems = rules_mod.validate(data)
    if problems:
        out += [("FAIL", "rules: " + p) for p in problems]
    else:
        n = len(data.get("rules", []))
        out.append(("OK", "rules file is valid: %s (%d rule(s))" % (path, n)))
    out += [("WARN", "rules: " + w) for w in rules_mod.warnings(data)]
    settings = data.get("settings") or {}
    hooks = _claude_hooks(store.root)
    if os.path.isdir(os.path.join(store.root, ".claude")):
        missing = [e for e in HOOK_EVENTS if e not in hooks]
        if not hooks:
            out.append(("WARN", "Claude Code settings found, but no KeptWord hook in them - gates run "
                                "only when something calls `kept-word before`"))
        elif missing:
            out.append(("WARN", "KeptWord hooks present for %s; not for %s"
                        % (", ".join(hooks), ", ".join(missing))))
        else:
            out.append(("OK", "Claude Code hooks: %s" % ", ".join(hooks)))
        if "PreToolUse" in hooks and not settings.get("hook_map"):
            out.append(("WARN", "the PreToolUse hook is on, but settings.hook_map is empty - "
                                "no tool call will be gated"))
    st = store.read_state()
    if st.get("pending_reconcile"):
        out.append(("WARN", "a snapshot waits for `kept-word reconcile --note ...` - every gate is closed "
                            "until then"))
    return out
