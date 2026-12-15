"""The check types a rule can use.

Every check receives a context dict and returns ``(ok, detail)``.
Strings in a check may contain ``{name}`` placeholders (name = letters, digits, _) that are filled from
``--param name=value``, from ``{action}`` / ``{root}``, and from the built-in dates
``{today}`` (2026-01-31), ``{yesterday}`` and ``{now}`` (2026-01-31T18:05:00).
A date placeholder may carry a strftime format: ``{today:%d.%m.%Y}``.
A missing parameter makes the check fail - a gate never guesses.

Any check may add ``"negate": true`` to invert its answer. A check that could not be
carried out raises ``CannotDecide``: it has no answer, so it fails with or without ``negate``.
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
import signal
import subprocess
import tempfile
import time
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

Result = Tuple[bool, str]


_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)(?::([^{}]*))?\}")
DATE_NAMES = ("today", "yesterday", "now")


class CannotDecide(Exception):
    """The check could not be carried out, so neither "passed" nor "failed" is known."""


class MissingParam(CannotDecide):
    def __init__(self, name: str) -> None:
        super().__init__("parameter {%s} not given (use --param %s=...)" % (name, name))


def _date_value(name: str, fmt: Optional[str]) -> str:
    now = datetime.datetime.now()
    if name == "now":
        return now.strftime(fmt) if fmt else now.isoformat(timespec="seconds")
    day = now.date() - datetime.timedelta(days=1 if name == "yesterday" else 0)
    return day.strftime(fmt) if fmt else day.isoformat()


def fill(value: Any, ctx: Dict[str, Any], guard: Optional[Callable[[str, str], str]] = None) -> Any:
    """Replace placeholders; ``guard(name, value)`` may change or refuse a value that comes from the caller."""
    if isinstance(value, str):
        given = ctx.get("params", {})
        params = dict(given)
        params.setdefault("action", ctx.get("action", ""))
        params.setdefault("root", ctx.get("root", ""))

        def one(m: "re.Match[str]") -> str:
            name, fmt = m.group(1), m.group(2)
            if name in params:
                if guard and (name in given or name == "action"):
                    return guard(name, str(params[name]))
                return str(params[name])
            if name in DATE_NAMES:
                return _date_value(name, fmt)
            raise MissingParam(name)
        # Only {identifier} or {identifier:format} is a placeholder; other braces
        # (regex quantifiers such as {2,3}, JSON) stay as they are.
        return _PLACEHOLDER.sub(one, value)
    if isinstance(value, list):
        return [fill(v, ctx, guard) for v in value]
    return value


def _paths(template: str, ctx: Dict[str, Any]) -> Tuple[str, List[str]]:
    """The filled path and the files it matches. Only the rule's own ``*``, ``?``, ``[...]`` are a
    pattern: a caller who passes ``*`` as a value must not match every file."""
    path = fill(template, ctx)
    if any(c in _PLACEHOLDER.sub("", template) for c in "*?["):
        root = glob.escape(ctx["root"])
        pattern = fill(template, dict(ctx, root=root), lambda name, value: glob.escape(value))
        return path, sorted(glob.glob(os.path.join(root, pattern), recursive=True))
    full = os.path.join(ctx["root"], path)
    return path, [full] if os.path.exists(full) else []


def file_exists(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    path, found = _paths(chk["path"], ctx)
    return (bool(found), "found: %s" % found[0] if found else "not found: %s" % path)


def file_fresh(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    path, found = _paths(chk["path"], ctx)
    if not found:
        raise CannotDecide("not found: %s" % path)
    newest = max(found, key=os.path.getmtime)
    age_h = (time.time() - os.path.getmtime(newest)) / 3600.0
    limit = float(chk["max_age_hours"])
    if age_h <= limit:
        return True, "%s is %.1f h old (limit %s h)" % (newest, age_h, limit)
    return False, "%s is %.1f h old - older than %s h" % (newest, age_h, limit)


# Letters, digits and signs that no shell treats specially. Anything else in a value would be
# read as shell code, and quoting cannot be made safe for both sh and cmd.exe.
_SHELL_SAFE = re.compile(r"[\w@+=:,./\\-]*" if os.name == "nt" else r"[\w@+=:,./-]*")


def _shell_guard(name: str, value: str) -> str:
    if not _SHELL_SAFE.fullmatch(value):
        raise CannotDecide("the value of {%s} has spaces or signs that a shell would interpret - "
                           'write the command as a list: ["program", "{%s}"]' % (name, name))
    return value


def _kill_tree(proc: "subprocess.Popen[bytes]") -> None:
    """Stop the command together with the processes it started (a shell only passes them on)."""
    if os.name == "nt":
        taskkill = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")
        try:
            subprocess.run([taskkill, "/F", "/T", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait()


def command_exit_zero(chk: Dict[str, Any], ctx: Dict[str, Any]) -> Result:
    shell = isinstance(chk["command"], str)
    cmd = chk["command"] if chk.get("literal") else fill(chk["command"], ctx, _shell_guard if shell else None)
    timeout = float(chk.get("timeout_seconds", 60))
    # Output goes to a file, not a pipe: a pipe kept open by a child would outlive the timeout.
    with tempfile.TemporaryFile() as out:
        try:
            proc = subprocess.Popen(cmd, shell=shell, cwd=ctx["root"], stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, start_new_session=os.name != "nt")
        except OSError as e:
            raise CannotDecide("command could not start: %s" % e)
        try:
            code = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_tree(proc)
            raise CannotDecide("command timed out after %ss" % timeout)
        out.seek(0)
        tail = out.read().decode("utf-8", errors="replace").strip().splitlines()
    detail = "exit %d%s" % (code, ": " + tail[-1] if tail else "")
    if shell and code in (126, 127, 9009):   # the shell's own "cannot run" / "not found"
        raise CannotDecide("command could not start: " + detail)
    return code == 0, detail


_TAG = re.compile(r"<[^>]+>")
_BLOCK_START = re.compile(r"(?i)<(script|style|head)\b")
_BLOCK_END = {name: re.compile(r"(?i)</%s\s*>" % name) for name in ("script", "style", "head")}
_BREAKS = re.compile(r"(?i)<\s*(br|/p|/div|/li|/tr|/h[1-6]|/table|p|div|li|tr)\b[^>]*>")


def _drop_blocks(raw: str) -> str:
    """Remove <script>, <style> and <head> with their content; an unclosed one stays and is inspected."""
    out, kept, pos, unclosed = [], 0, 0, set()
    while True:
        m = _BLOCK_START.search(raw, pos)
        if not m:
            return "".join(out) + raw[kept:]
        name, pos = m.group(1).lower(), m.end()
        end = None if name in unclosed else _BLOCK_END[name].search(raw, pos)
        if end:
            out.append(raw[kept:m.start()] + " ")
            kept = pos = end.end()
        else:
            unclosed.add(name)     # no closing tag ahead: do not search the rest again


def html_text(raw: str) -> str:
    """Visible text of an HTML document: no tags, scripts or styles; entities decoded."""
    t = _drop_blocks(raw)
    t = _BREAKS.sub("\n", t)
    t = _TAG.sub(" ", t)
    t = htmlmod.unescape(t).replace("\xa0", " ")
    return "\n".join(" ".join(line.split()) for line in t.splitlines() if line.strip())


_WORD_TOKEN = re.compile(r"(?s)<w:p(?:\s[^>]*)?>|</w:p>|<w:tab/>|<w:t(?:\s[^>]*)?(?<!/)>(.*?)</w:t>")


def _paragraphs(xml: str) -> List[str]:
    """Text of each <w:p>. Paragraphs nest: a text box sits inside the paragraph it is anchored to."""
    paragraphs: List[List[str]] = []
    open_now: List[List[str]] = []
    for m in _WORD_TOKEN.finditer(xml):
        token = m.group(0)
        if re.match(r"<w:p[\s>]", token):
            if not token.endswith("/>"):
                paragraphs.append([])
                open_now.append(paragraphs[-1])
        elif token == "</w:p>":
            if open_now:
                open_now.pop()
        elif open_now:
            open_now[-1].append("\t" if m.group(1) is None else m.group(1))
    return [htmlmod.unescape("".join(parts)) for parts in paragraphs]


def docx_text(path: str) -> str:
    """Text of a .docx file (body, headers, footers, footnotes), one paragraph per line."""
    out = []
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if re.match(
            r"word/(document|header\d*|footer\d*|footnotes|endnotes)\.xml$", n)]
        for n in sorted(names, key=lambda x: (x != "word/document.xml", x)):
            out += [p for p in _paragraphs(z.read(n).decode("utf-8", errors="replace")) if p.strip()]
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
    path, found = _paths(chk["path"], ctx)
    files = [p for p in found if os.path.isfile(p)]
    if not files:
        if chk.get("missing_ok"):
            return True, "no file matches %s (missing_ok)" % path
        raise CannotDecide("no file to inspect: %s" % path)
    skipped = 0
    for p in files:
        try:
            text = _extract(p, chk.get("extract", "raw"))
        except (OSError, zipfile.BadZipFile, KeyError) as e:
            raise CannotDecide("could not read %s: %s" % (p, e))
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
        raise CannotDecide("callable must look like 'file.py:function'")
    file_part, func_name = spec_str.rsplit(":", 1)
    path = file_part if os.path.isabs(file_part) else os.path.join(ctx["rules_dir"], file_part)
    if not os.path.exists(path):
        raise CannotDecide("python check file not found: %s" % path)
    spec = importlib.util.spec_from_file_location("keptword_custom_check", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        func = getattr(module, func_name)
        out = func(dict(ctx))
    except (Exception, SystemExit) as e:  # sys.exit(0) in a check must not end the gate with "pass"
        raise CannotDecide("python check raised %s: %s" % (type(e).__name__, e))
    ok, detail = out if isinstance(out, tuple) and len(out) == 2 else (out, "returned %r" % (out,))
    if not isinstance(ok, bool):
        raise CannotDecide('python check must return True, False or (True/False, "detail"), got %r' % (out,))
    return ok, str(detail)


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
    except CannotDecide as e:
        return False, str(e)
    except Exception as e:  # any failure inside a check is a failed check - never a pass
        return False, "check could not run (%s: %s)" % (type(e).__name__, e)
    if chk.get("negate"):
        return (not ok), "negated: " + detail
    return ok, detail
