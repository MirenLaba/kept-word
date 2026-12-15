"""Adapters for Claude Code hooks.

Claude Code runs a hook command, passes a JSON object on stdin, and reads the
exit code: 0 = continue, 2 = block (stderr is shown to the agent). Stdout of a
SessionStart hook is added to the agent's context.

Each function here takes the parsed JSON and returns ``(exit_code, stdout, stderr)``
so it can be tested without a running agent.
"""
from __future__ import annotations

import io
import json
import re
from typing import Any, Dict, List, Optional, Tuple

from . import blocks, gate, memory
from .rules import RulesError
from .store import Store

Out = Tuple[int, str, str]

COMMAND_TOOLS = ("Bash", "PowerShell")
FILE_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def _settings(store: Store) -> Dict[str, Any]:
    try:
        return gate.load(store)[0]
    except RulesError:
        return {}


def _subject(tool: str, tool_input: Dict[str, Any], field: Optional[str]) -> str:
    if field:
        return str(tool_input.get(field, ""))
    if tool in COMMAND_TOOLS:
        return str(tool_input.get("command", ""))
    if tool in FILE_TOOLS:
        return str(tool_input.get("file_path") or tool_input.get("notebook_path") or "")
    return json.dumps(tool_input, ensure_ascii=False)


def _format_block(rep: Dict[str, Any]) -> str:
    lines = ["kept-word: '%s' is BLOCKED." % rep["action"]]
    for x in rep["results"]:
        if not x["ok"] and x["severity"] == "stop":
            lines.append("- [%s] %s" % (x["id"], x["text"]))
            lines.append("  check: %s" % x["detail"])
            lines.append("  why this rule exists: %s" % x["why"])
    lines.append("Do not work around this gate. Fix the cause, or tell the owner what is missing. "
                 "The stop is recorded in .keptword/blocks.jsonl for review.")
    return "\n".join(lines)


def pre_tool_use(store: Store, data: Dict[str, Any]) -> Out:
    if not store.rules_path():
        return 0, "", ""  # gates not set up in this project
    try:
        settings = gate.load(store)[0]
    except RulesError as e:
        # A broken rules file must not silently let everything through.
        return 2, "", "kept-word: rules file problem - fix it before acting:\n%s" % e
    tool = data.get("tool_name", "")
    tool_input = data.get("tool_input", {}) or {}
    for m, params in _matches(settings, tool, tool_input):
        rep = gate.before(store, m["action"], params)
        if rep["blocked"]:
            return 2, "", _format_block(rep)
    return 0, "", ""


def _matches(settings: Dict[str, Any], tool: str,
             tool_input: Dict[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, str]]]:
    """hook_map entries that match this tool call, each with the params its gate receives."""
    out = []
    for m in settings.get("hook_map", []) or []:
        if not re.fullmatch(m["tool"], tool):
            continue
        subject = _subject(tool, tool_input, m.get("field"))
        # A pattern written with forward slashes must also see a Windows path.
        if m.get("pattern") and not any(re.search(m["pattern"], s)
                                        for s in (subject, subject.replace("\\", "/"))):
            continue
        params = {"subject": subject}
        params.update({k: str(v) for k, v in tool_input.items() if isinstance(v, (str, int, float))})
        out.append((m, params))
    return out


def match(store: Store, tool: str, tool_input: Dict[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, str]]]:
    """Public helper for `kept-word hook-test`: raises RulesError if the rules file is broken."""
    return _matches(gate.load(store)[0], tool, tool_input)


def _user_texts(transcript_path: str) -> List[str]:
    texts = []
    try:
        fh = io.open(transcript_path, encoding="utf-8", errors="replace")
    except (OSError, TypeError):
        return texts
    with fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if rec.get("type") != "user":
                continue
            content = (rec.get("message") or {}).get("content")
            if isinstance(content, str):
                texts.append(content)
            elif isinstance(content, list):
                parts = [c.get("text", "") for c in content
                         if isinstance(c, dict) and c.get("type") == "text"]
                if parts and not any(isinstance(c, dict) and c.get("type") == "tool_result"
                                     for c in content):
                    texts.append("\n".join(parts))
    return texts


def stop(store: Store, data: Dict[str, Any]) -> Out:
    settings = _settings(store)
    if store.read_state().get("pending_reconcile"):
        return 2, "", ("kept-word: a snapshot taken before compaction is not reconciled. "
                       "Read .keptword/snapshots/latest.md, check it against the current state, then run: "
                       "kept-word reconcile --note \"what you checked\"")
    if settings.get("stop_requires_logged_instruction"):
        texts = _user_texts(data.get("transcript_path", ""))
        if texts and not memory.is_logged(store, texts[-1]):
            return 2, "", ("kept-word: the owner's last message is not in the instruction log. "
                           "Record it word for word: kept-word log-instruction \"<exact text>\"")
    return 0, "", ""


def user_prompt(store: Store, data: Dict[str, Any]) -> Out:
    text = data.get("prompt", "")
    if text and text.strip():
        memory.log_instruction(store, text, source="user-prompt-hook")
    return 0, "", ""


def pre_compact(store: Store, data: Dict[str, Any]) -> Out:
    path = memory.snapshot(store, _settings(store), reason="pre-compact (%s)" % data.get("trigger", "?"))
    return 0, "", "kept-word: snapshot saved to %s" % path


def session_start(store: Store, data: Dict[str, Any]) -> Out:
    out = []
    state = store.read_state()
    if state.get("pending_reconcile"):
        out.append("kept-word: CONTEXT WAS COMPACTED (or a snapshot is waiting). "
                   "Before any other work, read the snapshot below, verify it, then run "
                   "`kept-word reconcile --note \"...\"`. All gates stay closed until then.\n")
        try:
            with io.open(store.path("snapshots", "latest.md"), encoding="utf-8") as fh:
                out.append(fh.read())
        except OSError:
            out.append("(snapshot file not found: %s)" % state.get("snapshot"))
    ob = blocks.list_blocks(store)
    if ob:
        out.append("kept-word: %d stop(s) wait for review (kept-word blocks list)." % len(ob))
    last = memory.last_instructions(store, 3)
    if last:
        out.append("kept-word: owner's latest instructions (verbatim):")
        out.extend("- %s %s: %s" % (r["id"], r["ts"], r["text"]) for r in last)
    return 0, "\n".join(out), ""


HOOKS = {
    "pre-tool-use": pre_tool_use,
    "stop": stop,
    "user-prompt": user_prompt,
    "pre-compact": pre_compact,
    "session-start": session_start,
}
