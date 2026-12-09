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
from typing import Any, Dict, List, Tuple

SEVERITIES = ("stop", "warn", "info")
CHECK_TYPES = ("file_exists", "file_fresh", "command_exit_zero", "regex_absent", "python")
REQUIRED = ("id", "severity", "applies_to", "why", "text")


class RulesError(Exception):
    pass


def load_file(path: str) -> Dict[str, Any]:
    with io.open(path, encoding="utf-8") as fh:
        raw = fh.read()
    if path.endswith((".yaml", ".yml")):
        try:
            import yaml  # type: ignore
        except ImportError:
            raise RulesError("%s is YAML, but PyYAML is not installed (pip install pyyaml) - "
                             "or use rules.json" % path)
        data = yaml.safe_load(raw) or {}
    else:
        try:
            data = json.loads(raw)
        except ValueError as e:
            raise RulesError("%s is not valid JSON: %s" % (path, e))
    if not isinstance(data, dict):
        raise RulesError("%s: top level must be an object with a 'rules' list" % path)
    return data


def validate(data: Dict[str, Any]) -> List[str]:
    """Return a list of problems; an empty list means the file is usable."""
    problems = []
    rules = data.get("rules")
    if not isinstance(rules, list):
        return ["'rules' must be a list"]
    seen = set()
    for i, r in enumerate(rules):
        where = "rule #%d" % (i + 1)
        if not isinstance(r, dict):
            problems.append("%s: must be an object" % where)
            continue
        rid = r.get("id")
        if rid:
            where = "rule %s" % rid
        for key in REQUIRED:
            if r.get(key) in (None, "", []):
                problems.append("%s: missing '%s'" % (where, key))
        if rid in seen:
            problems.append("%s: duplicate id" % where)
        seen.add(rid)
        if r.get("severity") not in SEVERITIES:
            problems.append("%s: severity must be one of %s" % (where, ", ".join(SEVERITIES)))
        at = r.get("applies_to")
        if at is not None and not (isinstance(at, list) and all(isinstance(a, str) for a in at)):
            problems.append("%s: 'applies_to' must be a list of action names" % where)
        chk = r.get("check")
        if chk is not None:
            if not isinstance(chk, dict) or chk.get("type") not in CHECK_TYPES:
                problems.append("%s: check.type must be one of %s" % (where, ", ".join(CHECK_TYPES)))
            else:
                problems.extend("%s: %s" % (where, p) for p in _check_fields(chk))
    hm = data.get("settings", {}).get("hook_map", [])
    for j, m in enumerate(hm if isinstance(hm, list) else []):
        if not isinstance(m, dict) or not m.get("action") or not m.get("tool"):
            problems.append("settings.hook_map #%d: needs 'tool' and 'action'" % (j + 1))
    return problems


def _check_fields(chk: Dict[str, Any]) -> List[str]:
    need = {
        "file_exists": ("path",),
        "file_fresh": ("path", "max_age_hours"),
        "command_exit_zero": ("command",),
        "regex_absent": ("path", "pattern"),
        "python": ("callable",),
    }[chk["type"]]
    return ["check.%s is required for %s" % (k, chk["type"]) for k in need if chk.get(k) in (None, "")]


def load(path: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    data = load_file(path)
    problems = validate(data)
    if problems:
        raise RulesError("rules file %s has problems:\n  - %s" % (path, "\n  - ".join(problems)))
    return data.get("settings", {}) or {}, data["rules"]


def applies(rule: Dict[str, Any], action: str) -> bool:
    return any(fnmatch.fnmatchcase(action, pat) for pat in rule.get("applies_to", []))


def rules_dir(path: str) -> str:
    return os.path.dirname(os.path.abspath(path))
