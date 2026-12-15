"""Command line: `kept-word <command>` (or `python -m keptword <command>`).

Exit codes: 0 = pass, 2 = blocked, 1 = configuration or runtime error.
argparse usage errors exit with 2 as well, but print "usage:" on stderr and
write nothing to .keptword/ - see docs/SPEC.md, "Exit codes".
"""
from __future__ import annotations

import argparse
import io
import json
import os
import sys
from typing import Dict, List, Optional

from . import __version__, blocks, doctor, gate, hooks, memory, schema
from .rules import RulesError, load_file, validate, warnings
from .store import Store

STARTER_RULES = {
    "settings": {
        "allow_override": False,
        "stop_requires_logged_instruction": False,
        "hook_map": [],
        "snapshot_include": [],
        "reconcile_checklist": [],
    },
    "rules": [
        {
            "id": "EXAMPLE-01",
            "severity": "stop",
            "applies_to": ["send-mailing"],
            "check": {"type": "file_exists", "path": "<YOUR_APPROVAL_FILE>"},
            "why": "<YOUR_REASON: what went wrong once, so that this rule exists>",
            "text": "<YOUR_RULE: what the agent must do before this action>",
        }
    ],
}


def _utf8() -> None:
    """UTF-8 on all streams. Without this, Windows reads hook input in its legacy code page."""
    for s, encoding, errors in ((sys.stdin, "utf-8-sig", "strict"),
                                (sys.stdout, "utf-8", "backslashreplace"),
                                (sys.stderr, "utf-8", "backslashreplace")):
        try:
            s.reconfigure(encoding=encoding, errors=errors)  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass


def _params(items: List[str]) -> Dict[str, str]:
    out = {}
    for it in items or []:
        if "=" not in it:
            raise SystemExit("--param must be name=value, got: %s" % it)
        k, v = it.split("=", 1)
        out[k.strip()] = v
    return out


def _print_report(rep: Dict, dry_run: bool = False, override: Optional[str] = None) -> None:
    print("gate: before %s" % rep["action"])
    for x in rep["results"]:
        mark = "ok  " if x["ok"] else {"stop": "STOP", "warn": "WARN", "info": "info"}[x["severity"]]
        if x["kind"] == "reminder":
            mark = "note"
        print("  [%s] %s: %s" % (mark, x["id"], x["text"]))
        if not x["ok"]:
            print("         check: %s" % x["detail"])
            print("         why:   %s" % x["why"])
    if override and rep["blocked"]:
        print('  --override was not applied: it needs "allow_override": true in the settings, '
              "and it never opens a built-in stop (GATES-...)")
    if rep["blocked"] and dry_run:
        print("RESULT: BLOCKED - do not proceed. (dry run: nothing was recorded)")
    elif rep["blocked"]:
        print("RESULT: BLOCKED - do not proceed. The stop is queued for review (kept-word blocks list).")
    elif rep.get("overridden"):
        print("RESULT: OVERRIDDEN - allowed once; the override is queued for review.")
    else:
        print("RESULT: PASS")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kept-word", description="Rules checked as gates before an AI agent acts.")
    p.add_argument("--root", help="project root (default: $KEPTWORD_ROOT, $CLAUDE_PROJECT_DIR or cwd)")
    p.add_argument("--version", action="version", version="kept-word " + __version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create .keptword/rules.json with a starter rule")
    v = sub.add_parser("validate", help="check the rules file against the schema")
    v.add_argument("--strict", action="store_true", help="treat warnings (e.g. <YOUR_...> left) as errors")
    v.add_argument("--json", action="store_true")
    v.add_argument("--file", help="validate this file instead of .keptword/rules.*")
    sub.add_parser("schema", help="print the JSON Schema of the rules file")
    sub.add_parser("doctor", help="check the whole setup and say what to fix")
    ht = sub.add_parser("hook-test", help="show which gate a tool call would trigger (records nothing)")
    ht.add_argument("--tool", required=True, help="tool name, e.g. Bash or Write")
    ht.add_argument("--input", default="{}", help="tool input as JSON, e.g. '{\"command\": \"rm -r x\"}'")
    sub.add_parser("status", help="show open stops, snapshot state, last instructions")

    b = sub.add_parser("before", help="run the gate before an action")
    b.add_argument("action")
    b.add_argument("--param", action="append", default=[], metavar="NAME=VALUE")
    b.add_argument("--override", metavar="REASON",
                   help="pass a failed stop once, if settings.allow_override is true; queued for review")
    b.add_argument("--json", action="store_true")
    b.add_argument("--dry-run", action="store_true",
                   help="evaluate only: write nothing to the journal or the review queue")

    f = sub.add_parser("check-finish", help="allow 'done' only with evidence and a recorded instruction")
    f.add_argument("--task", required=True)
    f.add_argument("--evidence", action="append", default=[], metavar="FILE")
    f.add_argument("--evidence-cmd", action="append", default=[], metavar="COMMAND")
    f.add_argument("--instruction", metavar="ID|latest")

    li = sub.add_parser("log-instruction", help="record an owner instruction word for word")
    li.add_argument("text", help="the exact text, or - to read from stdin")
    li.add_argument("--source", default="owner")

    ins = sub.add_parser("instructions", help="show recorded instructions")
    ins.add_argument("--last", type=int, default=10)

    s = sub.add_parser("snapshot", help="save a state snapshot (run before compaction)")
    s.add_argument("--reason", default="manual")

    rc = sub.add_parser("reconcile", help="confirm the snapshot was checked after compaction")
    rc.add_argument("--note", required=True)

    bl = sub.add_parser("blocks", help="the review queue for stops")
    bsub = bl.add_subparsers(dest="bcmd", required=True)
    bls = bsub.add_parser("list")
    bls.add_argument("--all", action="store_true")
    blc = bsub.add_parser("close")
    blc.add_argument("id")
    blc.add_argument("--how", required=True, help="what was improved in the rules or the system")
    blc.add_argument("--with-owner", action="store_true", help="the solution was found with the owner")
    bla = bsub.add_parser("add")
    bla.add_argument("--source", required=True)
    bla.add_argument("--detail", required=True)
    bla.add_argument("--action", default="")

    h = sub.add_parser("hook", help="entry point for Claude Code hooks (reads JSON on stdin)")
    h.add_argument("event", choices=sorted(hooks.HOOKS))
    return p


def main(argv: Optional[List[str]] = None, stdin: Optional[io.TextIOBase] = None) -> int:
    _utf8()
    args = build_parser().parse_args(argv)
    try:
        return _dispatch(args, Store(args.root), stdin or sys.stdin)
    except UnicodeDecodeError as e:
        print("kept-word: the input is not UTF-8 text (%s)" % e, file=sys.stderr)
    except RulesError as e:
        print("kept-word: %s" % e, file=sys.stderr)
    except (ValueError, KeyError) as e:
        print("kept-word: %s" % (e.args[0] if e.args else e), file=sys.stderr)
    except Exception as e:  # an unexpected error must never look like "go ahead"
        print("kept-word: internal error %s: %s" % (type(e).__name__, e), file=sys.stderr)
    # Claude Code treats exit 1 of a PreToolUse hook as "continue"; only 2 blocks the call.
    return 2 if args.cmd == "hook" and args.event == "pre-tool-use" else 1


def _dispatch(args: argparse.Namespace, store: Store, stdin) -> int:
    if args.cmd == "init":
        store.ensure()
        target = store.path("rules.json")
        if store.rules_path():
            print("rules file already exists: %s" % store.rules_path())
            return 0
        with io.open(target, "w", encoding="utf-8") as fh:
            json.dump(STARTER_RULES, fh, ensure_ascii=False, indent=2)
        print("created %s - replace the <YOUR_...> placeholders with your own rule" % target)
        return 0

    if args.cmd == "validate":
        path = args.file or store.rules_path()
        if not path:
            print("no rules file in %s (run: kept-word init)" % store.dir, file=sys.stderr)
            return 1
        data = load_file(path)
        problems, warns = validate(data), warnings(data)
        failed = bool(problems) or (args.strict and bool(warns))
        if args.json:
            print(json.dumps({"file": path, "ok": not failed, "problems": problems, "warnings": warns},
                             ensure_ascii=False, indent=2))
            return 1 if failed else 0
        for pr in problems:
            print("- " + pr)
        for w in warns:
            print("! warning: " + w)
        if not failed:
            print("OK: %s%s" % (path, " (%d warning(s))" % len(warns) if warns else ""))
        else:
            print("%d problem(s), %d warning(s)%s" % (len(problems), len(warns),
                                                     " - --strict counts warnings" if args.strict else ""))
        return 1 if failed else 0

    if args.cmd == "schema":
        with io.open(schema.SCHEMA_FILE, encoding="utf-8") as fh:
            print(fh.read().rstrip("\n"))
        return 0

    if args.cmd == "doctor":
        rows = doctor.run(store)
        for level, msg in rows:
            print("[%s] %s" % (level, msg))
        bad = sum(1 for level, _ in rows if level == "FAIL")
        print("doctor: %s" % ("everything needed is in place" if not bad else "%d thing(s) to fix" % bad))
        return 1 if bad else 0

    if args.cmd == "hook-test":
        try:
            tool_input = json.loads(args.input)
        except ValueError as e:
            raise ValueError("--input is not valid JSON: %s" % e)
        hits = hooks.match(store, args.tool, tool_input)
        if not hits:
            print("no hook_map entry matches tool %r with this input - the call would NOT be gated"
                  % args.tool)
            return 0
        worst = 0
        for m, params in hits:
            rep = gate.evaluate(store, m["action"], params)
            print("hook_map: tool /%s/ pattern /%s/ -> action '%s'" % (m["tool"], m.get("pattern", ""), m["action"]))
            _print_report(rep, dry_run=True)
            worst = max(worst, 2 if rep["blocked"] else 0)
        return worst

    if args.cmd == "before":
        if args.dry_run:
            rep = gate.evaluate(store, args.action, _params(args.param))
            rep["overridden"] = False
        else:
            rep = gate.before(store, args.action, _params(args.param), args.override)
        if args.json:
            rep = {k: v for k, v in rep.items() if k != "settings"}
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            _print_report(rep, args.dry_run, args.override)
        return 2 if rep["blocked"] else 0

    if args.cmd == "check-finish":
        res = gate.check_finish(store, args.task, args.evidence, args.evidence_cmd, args.instruction)
        if res["ok"]:
            print("FINISH: PASS - '%s' has evidence and is linked to instruction %s"
                  % (args.task, res["instruction"]["id"]))
            return 0
        print("FINISH: BLOCKED - '%s' cannot be called done yet:" % args.task)
        for pr in res["problems"]:
            print("  - " + pr)
        return 2

    if args.cmd == "log-instruction":
        text = stdin.read() if args.text == "-" else args.text
        rec = memory.log_instruction(store, text, args.source)
        store.journal("instruction", id=rec["id"])
        print("recorded %s at %s" % (rec["id"], rec["ts"]))
        return 0

    if args.cmd == "instructions":
        for r in memory.last_instructions(store, args.last):
            print("%s  %s  [%s]\n    %s" % (r["id"], r["ts"], r["source"], r["text"]))
        return 0

    if args.cmd == "snapshot":
        settings = gate.load(store)[0] if store.rules_path() else {}
        print("snapshot saved: %s" % memory.snapshot(store, settings, args.reason))
        return 0

    if args.cmd == "reconcile":
        memory.reconcile(store, args.note)
        print("reconciled - gates are open again")
        return 0

    if args.cmd == "status":
        st = store.read_state()
        print("root:      %s" % store.root)
        print("rules:     %s" % (store.rules_path() or "none (run: kept-word init)"))
        print("snapshot:  %s" % ("WAITING FOR RECONCILE: " + str(st.get("snapshot") or "state.json is damaged")
                                 if st.get("pending_reconcile") else "nothing pending"))
        ob = blocks.list_blocks(store)
        print("open stops: %d" % len(ob))
        for b in ob:
            print("  %s  x%s  %s %s - %s" % (b["id"], b.get("count", 1), b.get("rule_id") or b["source"],
                                          b.get("action", ""), b.get("detail", "")))
        return 0

    if args.cmd == "blocks":
        if args.bcmd == "list":
            rows = blocks.list_blocks(store, args.all)
            if not rows:
                print("no open stops" if not args.all else "queue is empty")
            for b in rows:
                print("%s  %-6s x%s  %s  %s %s\n    %s%s" % (
                    b["id"], b["status"], b.get("count", 1), b["created"], b.get("rule_id") or b["source"],
                    b.get("action", ""), b.get("detail", ""),
                    ("\n    override: " + b["override"]) if b.get("override") else ""))
                if b.get("how"):
                    print("    improved: %s" % b["how"])
            return 0
        if args.bcmd == "close":
            blocks.close(store, args.id, args.how, args.with_owner)
            print("closed %s" % args.id)
            return 0
        if args.bcmd == "add":
            rec = blocks.add(store, args.source, args.detail, args.action)
            print("queued %s" % rec["id"])
            return 0

    if args.cmd == "hook":
        raw = stdin.read()
        try:
            data = json.loads(raw) if raw.strip() else {}
        except ValueError:
            data = None
        if not isinstance(data, dict):
            if args.event == "pre-tool-use" and store.rules_path():
                print("kept-word: the hook input is not a JSON object, so the tool call cannot be "
                      "checked - blocked", file=sys.stderr)
                return 2
            data = {}
        code, out, err = hooks.HOOKS[args.event](store, data)
        if out:
            print(out)
        if err:
            print(err, file=sys.stderr)
        return code
    return 1
