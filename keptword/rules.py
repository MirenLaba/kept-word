"""Loading and validating the rules file.

A rules file has two top-level keys:

    {
      "settings": { ... optional, see README ... },
      "rules": [
        {
          "id": "MAIL-01",
          "severity": "stop",              # stop | warn | info
          "applies_to": ["send-mailing"],  # action names; "*" and shell-style patterns allowed
          "check": {"type": "file_exists", "path": "out/approved.flag"},   # optional
          "why": "What went wrong once, so this rule exists.",
          "text": "What the agent must do."
        }
      ]
    }

A rule without ``check`` is a reminder: it is always shown for its actions but never fails.
"""
from __future__ import annotations

import fnmatch
import io
import json
import os
import re
from typing import Any, Dict, List, Tuple

from . import schema
from .checks import _PLACEHOLDER

SEVERITIES = ("stop", "warn", "info")
CHECK_TYPES = ("file_exists", "file_fresh", "command_exit_zero", "regex_absent", "python")


class RulesError(Exception):
    pass


def load_file(path: str) -> Dict[str, Any]:
    try:
        with io.open(path, encoding="utf-8-sig") as fh:   # Windows editors may add a byte order mark
            raw = fh.read()
    except UnicodeDecodeError:
        raise RulesError("%s is not UTF-8 text - save it again with the encoding UTF-8" % path)
    if path.endswith((".yaml", ".yml")):
        try:
            import yaml  # type: ignore
        except ImportError:
            raise RulesError("%s is YAML, but PyYAML is not installed (pip install pyyaml) - "
                             "or use rules.json" % path)
        try:
            data = yaml.safe_load(raw) or {}
        except yaml.YAMLError as e:
            raise RulesError("%s is not valid YAML: %s" % (path, e))
    else:
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise RulesError("%s is not valid JSON: %s" % (path, e))
    if not isinstance(data, dict):
        raise RulesError("%s: top level must be an object with a 'rules' list" % path)
    return data


FORMAT_VERSION = 1


def _label(rules: Any, path: str) -> str:
    """Turn 'rules[3].check.path' into 'rule MAIL-01: check.path' for people."""
    m = re.match(r"rules\[(\d+)\](?:\.(.*))?$", path)
    if not m:
        return path
    i = int(m.group(1))
    rid = rules[i].get("id") if isinstance(rules, list) and isinstance(rules[i], dict) else None
    head = "rule %s" % rid if isinstance(rid, str) and rid else "rule #%d" % (i + 1)
    return head + (": " + m.group(2) if m.group(2) else "")


def _regex_problem(rx: str) -> str:
    """Compile a pattern the way checks will use it; {placeholders} are filled with a dummy value."""
    try:
        re.compile(_PLACEHOLDER.sub("x", rx))
    except re.error as e:
        return "not a valid regular expression (%s): %s" % (e, rx)
    return ""


def validate(data: Dict[str, Any]) -> List[str]:
    """Return a list of problems; an empty list means the file is usable.

    Two layers: the JSON Schema (schema/rules.schema.json) for structure, then
    checks a schema cannot express - duplicate ids, regular expressions that do
    not compile, an unsupported format version.
    """
    if not isinstance(data, dict):
        return ["top level must be an object with a 'rules' list"]
    rules = data.get("rules")
    problems = []
    for err in schema.rules_validator().errors(data):
        path, _, msg = err.partition(": ")
        problems.append("%s: %s" % (_label(rules, path), msg) if path != "(top level)" else err)
    if not isinstance(rules, list):
        return problems or ["'rules' must be a list"]
    seen = set()
    for i, r in enumerate(rules):
        if not isinstance(r, dict):
            continue
        where = _label(rules, "rules[%d]" % i)
        rid = r.get("id")
        if rid in seen:
            problems.append("%s: duplicate id" % where)
        seen.add(rid)
        chk = r.get("check")
        if isinstance(chk, dict) and chk.get("type") == "regex_absent":
            pats = chk.get("pattern")
            for rx in (pats if isinstance(pats, list) else [pats]) + [chk.get("only_if")]:
                if isinstance(rx, str):
                    bad = _regex_problem(rx)
                    if bad:
                        problems.append("%s: check: %s" % (where, bad))
    settings = data.get("settings")
    hm = settings.get("hook_map", []) if isinstance(settings, dict) else []
    for j, m in enumerate(hm if isinstance(hm, list) else []):
        if isinstance(m, dict):
            for key in ("tool", "pattern"):
                if isinstance(m.get(key), str):
                    bad = _regex_problem(m[key])
                    if bad:
                        problems.append("settings.hook_map[%d].%s: %s" % (j, key, bad))
    return problems


PLACEHOLDER_MARK = re.compile(r"<YOUR_[A-Z0-9_]+")


def warnings(data: Dict[str, Any]) -> List[str]:
    """Things that are valid but almost certainly not what the owner wants yet."""
    out = []
    text = json.dumps(data, ensure_ascii=False)
    marks = sorted(set(PLACEHOLDER_MARK.findall(text)))
    if marks:
        out.append("the rules still contain example placeholders (%s) - replace them with your own "
                   "paths, commands and reasons" % ", ".join(m + ">" for m in marks))
    rules = data.get("rules") if isinstance(data.get("rules"), list) else []
    if rules and not any(isinstance(r, dict) and r.get("severity") == "stop" and r.get("check")
                         for r in rules):
        out.append("no rule is a 'stop' with a check - nothing can actually block an action")
    settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    actions = {m.get("action") for m in settings.get("hook_map", []) or [] if isinstance(m, dict)}
    for a in sorted(x for x in actions if x):
        if not known([r for r in rules if isinstance(r, dict)], a):
            out.append("hook_map sends tool calls to action '%s', but no rule names it - "
                       "every such call will be blocked" % a)
    return out


def load(path: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    data = load_file(path)
    fmt = data.get("format", FORMAT_VERSION) if isinstance(data, dict) else FORMAT_VERSION
    if isinstance(fmt, int) and not isinstance(fmt, bool) and fmt > FORMAT_VERSION:
        raise RulesError("%s uses rules format %d, but this KeptWord understands format %d - "
                         "upgrade KeptWord" % (path, fmt, FORMAT_VERSION))
    problems = validate(data)
    if problems:
        raise RulesError("rules file %s has problems:\n  - %s" % (path, "\n  - ".join(problems)))
    return data.get("settings", {}) or {}, data["rules"]


def applies(rule: Dict[str, Any], action: str) -> bool:
    return any(fnmatch.fnmatchcase(action, pat) for pat in rule.get("applies_to", []))


def known(rules: List[Dict[str, Any]], action: str) -> bool:
    """Does any rule name this action? A bare "*" applies to everything, so it says nothing about the name."""
    return any(fnmatch.fnmatchcase(action, pat) for r in rules for pat in r.get("applies_to", [])
               if pat.strip("*"))


def rules_dir(path: str) -> str:
    return os.path.dirname(os.path.abspath(path))
