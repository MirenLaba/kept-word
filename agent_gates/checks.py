"""The check types a rule can use.

Every check receives a context dict and returns ``(ok, detail)``.
Strings in a check may contain ``{name}`` placeholders (name = letters, digits, _) that are filled from
``--param name=value``, from ``{action}`` / ``{root}``, and from the built-in dates
``{today}`` (2026-01-31), ``{yesterday}`` and ``{now}`` (2026-01-31T18:05:00).
A date placeholder may carry a strftime format: ``{today:%d.%m.%Y}``.
A missing parameter makes the check fail - a gate never guesses.

Any check may add ``"negate": true`` to invert its result.
The exact behaviour of every check is specified in docs/SPEC.md.
"""
from __future__ import annotations

import datetime
import glob
import html as htmlmod
import importlib.util
import io
import os
import re
import subprocess
import time
import zipfile
from typing import Any, Dict, List, Optional, Tuple

Result = Tuple[bool, str]


_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([^{}]*))?\}")
DATE_NAMES = ("today", "yesterday", "now")


class MissingParam(Exception):
    pass


def _date_value(name: str, fmt: Optional[str]) -> str:
    now = datetime.datetime.now()
    if name == "now":
        return now.strftime(fmt) if fmt else now.isoformat(timespec="seconds")
    day = now.date() - datetime.timedelta(days=1 if name == "yesterday" else 0)
    return day.strftime(fmt) if fmt else day.isoformat()


def fill(value: Any, ctx: Dict[str, Any]) -> Any:
    if isinstance(value, str):
        params = dict(ctx.get("params", {}))
        params.setdefault("action", ctx.get("action", ""))
        params.setdefault("root", ctx.get("root", ""))

        def one(m: "re.Match[str]") -> str:
            name, fmt = m.group(1), m.group(2)
            if name in params:
                return str(params[name])
            if name in DATE_NAMES:
                return _date_value(name, fmt)
            raise MissingParam(name)
        # Only {identifier} or {identifier:format} is a placeholder; other braces
        # (regex quantifiers such as {2,3}, JSON) stay as they are.
        return _PLACEHOLDER.sub(one, value)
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


_TAG = re.compile(r"<[^>]+>")
_SKIP_BLOCKS = re.compile(r"(?is)<(script|style|head)\b.*?</\1\s*>")
_BREAKS = re.compile(r"(?i)<\s*(br|/p|/div|/li|/tr|/h[1-6]|/table|p|div|li|tr)\b[^>]*>")


def html_text(raw: str) -> str:
    """Visible text of an HTML document: no tags, scripts or styles; entities decoded."""
    t = _SKIP_BLOCKS.sub(" ", raw)
    t = _BREAKS.sub("\n", t)
    t = _TAG.sub(" ", t)
    t = htmlmod.unescape(t).replace("\xa0", " ")
    return "\n".join(" ".join(line.split()) for line in t.splitlines() if line.strip())


_RUN = re.compile(r"(?s)<w:tab/>|<w:t(?: [^>]*)?>(.*?)</w:t>")


def docx_text(path: str) -> str:
    """Text of a .docx file (body, headers, footers, footnotes), one paragraph per line."""
    out = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if re.match(
            r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$", n)]
        for n in sorted(names, key=lambda x: (x != "word/document.xml", x)):
            xml = z.read(n).decode("utf-8", errors="replace")
            for para in re.findall(r"(?s)<w:p[ >].*?</w:p>", xml):
                parts = [m.group(1) if m.group(1) is not None else "\t" for m in _RUN.finditer(para)]
                line = htmlmod.unescape("".join(parts))
                if line.strip():
                    out.append(line)
    return "\n".join(out)


def _extract(path: str, mode: str) -> str:
    if mode == "auto":
        low = path.lower()
        mode = "html" if low.endswith((".html", ".htm")) else "docx" if low.endswith(".docx") else "raw"
    if mode == "docx":
        return docx_text(path)
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    return html_text(raw) if mode == "html" else raw


def _first_match(text: str, rxs: List["re.Pattern[str]"], scope: str) -> Optional[Tuple[int, str, str]]:
    """(line number, pattern, matched fragment) of the first match, or None."""
    if scope == "text":
        best = None
        for rx in rxs:
            m = rx.search(text)
            if m and (best is None or m.start() < best[0].start()):
                best = (m, rx.pattern)
        if best is None:
            return None
        m = best[0]
        return text.count("\n", 0, m.start()) + 1, best[1], m.group(0)
    for n, line in enumerate(text.splitlines(), 1):
        for rx in rxs:
            m = rx.search(line)
            if m:
                return n, rx.pattern, m.group(0)
    return None


def _snippet(s: str, limit: int = 60) -> str:
    s = " ".join(s.split())
    return s if len(s) <= limit else s[:limit - 3] + "..."


def regex_absent(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    pats = chk["pattern"] if isinstance(chk["pattern"], list) else [chk["pattern"]]
    flags = (re.IGNORECASE if "i" in str(chk.get("flags", "")) else 0) | re.MULTILINE
    rxs = [re.compile(fill(p, ctx), flags) for p in pats]
    cond = re.compile(fill(chk["only_if"], ctx), flags) if chk.get("only_if") else None
    scope = chk.get("scope", "line")
    if "value" in chk:
        text = fill(chk["value"], ctx)
        if cond and not cond.search(text):
            return True, "only_if pattern not found in the value - rule does not apply"
        hit = _first_match(text, rxs, scope)
        if hit:
            return False, "value %r matches /%s/: %r" % (_snippet(text), hit[1], _snippet(hit[2]))
        return True, "pattern absent in the value"
    path = fill(chk["path"], ctx)
    files = [p for p in _paths(path, ctx["root"]) if os.path.isfile(p)]
    if not files:
        if chk.get("missing_ok"):
            return True, "no file matches %s (missing_ok)" % path
        return False, "no file to inspect: %s" % path
    skipped = 0
    for p in files:
        try:
            text = _extract(p, chk.get("extract", "raw"))
        except (OSError, zipfile.BadZipFile, KeyError) as e:
            return False, "could not read %s: %s" % (p, e)   # unreadable = not inspected = fail closed
        if cond and not cond.search(text):
            skipped += 1
            continue
        hit = _first_match(text, rxs, scope)
        if hit:
            return False, "%s:%d matches /%s/: %r" % (p, hit[0], hit[1], _snippet(hit[2]))
    note = " (%d skipped: only_if not found)" % skipped if skipped else ""
    return True, "pattern absent in %d file(s)%s" % (len(files), note)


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
    except Exception as e:  # any failure inside a check is a failed check - never a pass
        return False, "check could not run (%s: %s)" % (type(e).__name__, e)
    if chk.get("negate"):
        return (not ok), "negated: " + detail
    return ok, detail
