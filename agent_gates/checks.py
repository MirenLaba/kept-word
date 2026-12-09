"""The check types a rule can use.

Every check receives a context dict and returns ``(ok, detail)``.
Strings in a check may contain ``{name}`` placeholders (name = letters, digits, _) that are filled from
``--param name=value`` (and from ``{action}`` / ``{root}``). A missing
parameter makes the check fail - a gate never guesses.

Any check may add ``"negate": true`` to invert its result.
"""
from __future__ import annotations

import glob
import importlib.util
import io
import os
import re
import subprocess
import time
from typing import Any, Dict, List, Tuple

Result = Tuple[bool, str]


_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class MissingParam(Exception):
    pass


class _Strict(dict):
    def __missing__(self, key: str) -> str:
        raise MissingParam(key)


def fill(value: Any, ctx: Dict[str, Any]) -> Any:
    if isinstance(value, str):
        values = _Strict(ctx.get("params", {}))
        values.setdefault("action", ctx.get("action", ""))
        values.setdefault("root", ctx.get("root", ""))
        # Only {identifier} is a placeholder; other braces (regex quantifiers, JSON) stay as they are.
        return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), value)
    if isinstance(value, list):
        return [fill(v, ctx) for v in value]
    return value


def _paths(pattern: str, root: str) -> List[str]:
    full = pattern if os.path.isabs(pattern) else os.path.join(root, pattern)
    if any(c in pattern for c in "*?["):
        return sorted(glob.glob(full, recursive=True))
    return [full] if os.path.exists(full) else []


def file_exists(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    path = fill(chk["path"], ctx)
    found = _paths(path, ctx["root"])
    return (bool(found), "found: %s" % found[0] if found else "not found: %s" % path)


def file_fresh(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    path = fill(chk["path"], ctx)
    found = _paths(path, ctx["root"])
    if not found:
        return False, "not found: %s" % path
    newest = max(found, key=os.path.getmtime)
    age_h = (time.time() - os.path.getmtime(newest)) / 3600.0
    limit = float(chk["max_age_hours"])
    if age_h <= limit:
        return True, "%s is %.1f h old (limit %s h)" % (newest, age_h, limit)
    return False, "%s is %.1f h old - older than %s h" % (newest, age_h, limit)


def command_exit_zero(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    cmd = chk["command"] if chk.get("literal") else fill(chk["command"], ctx)
    timeout = float(chk.get("timeout_seconds", 60))
    try:
        proc = subprocess.run(
            cmd, shell=isinstance(cmd, str), cwd=ctx["root"], capture_output=True,
            text=True, timeout=timeout, encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        return False, "command timed out after %ss" % timeout
    except OSError as e:
        return False, "command could not start: %s" % e
    tail = (proc.stdout + proc.stderr).strip().splitlines()
    last = tail[-1] if tail else ""
    if proc.returncode == 0:
        return True, "exit 0" + (": " + last if last else "")
    return False, "exit %d%s" % (proc.returncode, ": " + last if last else "")


def regex_absent(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    path = fill(chk["path"], ctx)
    pattern = fill(chk["pattern"], ctx)
    flags = re.IGNORECASE if "i" in str(chk.get("flags", "")) else 0
    rx = re.compile(pattern, flags | re.MULTILINE)
    files = [p for p in _paths(path, ctx["root"]) if os.path.isfile(p)]
    if not files:
        if chk.get("missing_ok"):
            return True, "no file matches %s (missing_ok)" % path
        return False, "no file to inspect: %s" % path
    for p in files:
        with io.open(p, encoding="utf-8", errors="replace") as fh:
            for n, line in enumerate(fh, 1):
                if rx.search(line):
                    return False, "%s:%d matches /%s/" % (p, n, pattern)
    return True, "pattern absent in %d file(s)" % len(files)


def python_check(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    spec_str = fill(chk["callable"], ctx)
    if ":" not in spec_str:
        return False, "callable must look like 'file.py:function'"
    file_part, func_name = spec_str.rsplit(":", 1)
    path = file_part if os.path.isabs(file_part) else os.path.join(ctx["rules_dir"], file_part)
    if not os.path.exists(path):
        return False, "python check file not found: %s" % path
    spec = importlib.util.spec_from_file_location("gates_custom_check", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        func = getattr(module, func_name)
        out = func(dict(ctx))
    except Exception as e:  # a broken check fails closed
        return False, "python check raised %s: %s" % (type(e).__name__, e)
    if isinstance(out, tuple):
        return bool(out[0]), str(out[1]) if len(out) > 1 else ""
    return bool(out), "returned %r" % (out,)


CHECKS = {
    "file_exists": file_exists,
    "file_fresh": file_fresh,
    "command_exit_zero": command_exit_zero,
    "regex_absent": regex_absent,
    "python": python_check,
}


def run(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    try:
        ok, detail = CHECKS[chk["type"]](chk, ctx)
    except MissingParam as e:
        return False, "parameter {%s} not given (use --param %s=...)" % (e.args[0], e.args[0])
    if chk.get("negate"):
        return (not ok), "negated: " + detail
    return ok, detail
