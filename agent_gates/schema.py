"""A small JSON Schema validator - just enough for ``rules.schema.json``.

agent-gates has no required dependencies, so it cannot rely on the ``jsonschema``
package. This module implements the subset of JSON Schema (draft 2020-12) that
the rules schema uses, and refuses any keyword it does not implement - so the
schema and the validator cannot silently drift apart.

Supported keywords: ``$ref`` (local ``#/$defs/...`` only), ``type``, ``enum``,
``const``, ``required``, ``properties``, ``patternProperties``,
``additionalProperties``, ``items``, ``minItems``, ``minLength``, ``pattern``,
``minimum``, ``exclusiveMinimum``, ``maximum``, ``anyOf``, ``oneOf``, ``allOf``,
``not``, ``if`` / ``then`` / ``else``. Annotation keywords (``$schema``, ``$id``,
``title``, ``description``, ``default``, ``examples``, ``$comment``,
``$defs``) are accepted and ignored.
"""
from __future__ import annotations

import io
import json
import os
import re
from typing import Any, Dict, List

SCHEMA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.schema.json")

ANNOTATIONS = {"$schema", "$id", "title", "description", "default", "examples", "$comment", "$defs"}
KEYWORDS = {
    "$ref", "type", "enum", "const", "required", "properties", "patternProperties",
    "additionalProperties", "items", "minItems", "minLength", "pattern", "minimum",
    "exclusiveMinimum", "maximum", "anyOf", "oneOf", "allOf", "not", "if", "then", "else",
}

_TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


class SchemaError(Exception):
    """The schema itself uses something this validator does not implement."""


def load_schema(path: str = SCHEMA_FILE) -> Dict[str, Any]:
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def unsupported_keywords(schema: Any, where: str = "#") -> List[str]:
    """List keywords in ``schema`` that this validator would not enforce."""
    out: List[str] = []
    if isinstance(schema, dict):
        for k, v in schema.items():
            if k in ("properties", "patternProperties", "$defs"):
                for name, sub in v.items():
                    out += unsupported_keywords(sub, "%s/%s/%s" % (where, k, name))
                continue
            if k not in KEYWORDS and k not in ANNOTATIONS:
                out.append("%s/%s" % (where, k))
            if isinstance(v, dict):
                out += unsupported_keywords(v, "%s/%s" % (where, k))
            elif isinstance(v, list) and k in ("anyOf", "oneOf", "allOf"):
                for i, sub in enumerate(v):
                    out += unsupported_keywords(sub, "%s/%s/%d" % (where, k, i))
    return out


def _path(base: str, key: Any) -> str:
    if isinstance(key, int):
        return "%s[%d]" % (base, key)
    return "%s.%s" % (base, key) if base else str(key)


def _show(v: Any) -> str:
    s = json.dumps(v, ensure_ascii=False)
    return s if len(s) <= 60 else s[:57] + "..."


class Validator:
    def __init__(self, schema: Dict[str, Any]) -> None:
        bad = unsupported_keywords(schema)
        if bad:
            raise SchemaError("schema uses keywords this validator does not implement: %s"
                              % ", ".join(bad))
        self.root = schema

    def _resolve(self, ref: str) -> Dict[str, Any]:
        if not ref.startswith("#/"):
            raise SchemaError("only local $ref is supported: %s" % ref)
        node: Any = self.root
        for part in ref[2:].split("/"):
            node = node[part]
        return node

    def errors(self, value: Any) -> List[str]:
        return self._check(value, self.root, "")

    def _check(self, v: Any, s: Dict[str, Any], at: str) -> List[str]:
        if "$ref" in s:
            errs = self._check(v, self._resolve(s["$ref"]), at)
            rest = {k: x for k, x in s.items() if k != "$ref"}
            return errs + (self._check(v, rest, at) if rest else [])
        where = at or "(top level)"
        errs: List[str] = []
        if "type" in s:
            types = s["type"] if isinstance(s["type"], list) else [s["type"]]
            if not any(_TYPES[t](v) for t in types):
                return ["%s: must be %s, got %s" % (where, " or ".join(types), _show(v))]
        if "const" in s and v != s["const"]:
            errs.append("%s: must be %s" % (where, _show(s["const"])))
        if "enum" in s and v not in s["enum"]:
            errs.append("%s: must be one of %s, got %s"
                        % (where, ", ".join(_show(e) for e in s["enum"]), _show(v)))
        if isinstance(v, str):
            if len(v) < s.get("minLength", 0):
                errs.append("%s: must not be empty" % where if s["minLength"] == 1
                            else "%s: shorter than %d characters" % (where, s["minLength"]))
            if "pattern" in s and not re.search(s["pattern"], v):
                errs.append("%s: %s does not match the required form /%s/" % (where, _show(v), s["pattern"]))
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if "minimum" in s and v < s["minimum"]:
                errs.append("%s: must be >= %s" % (where, s["minimum"]))
            if "exclusiveMinimum" in s and v <= s["exclusiveMinimum"]:
                errs.append("%s: must be > %s" % (where, s["exclusiveMinimum"]))
            if "maximum" in s and v > s["maximum"]:
                errs.append("%s: must be <= %s" % (where, s["maximum"]))
        if isinstance(v, list):
            if len(v) < s.get("minItems", 0):
                errs.append("%s: needs at least %d item(s)" % (where, s["minItems"]))
            if "items" in s:
                for i, item in enumerate(v):
                    errs += self._check(item, s["items"], _path(at, i))
        if isinstance(v, dict):
            for key in s.get("required", []):
                if key not in v:
                    errs.append("%s: missing required '%s'" % (where, key))
            props = s.get("properties", {})
            pprops = s.get("patternProperties", {})
            for key, item in v.items():
                matched = False
                if key in props:
                    matched = True
                    errs += self._check(item, props[key], _path(at, key))
                for rx, sub in pprops.items():
                    if re.search(rx, key):
                        matched = True
                        errs += self._check(item, sub, _path(at, key))
                if not matched and "additionalProperties" in s:
                    ap = s["additionalProperties"]
                    if ap is False:
                        errs.append("%s: unknown key '%s'" % (where, key))
                    elif isinstance(ap, dict):
                        errs += self._check(item, ap, _path(at, key))
        for sub in s.get("allOf", []):
            errs += self._check(v, sub, at)
        if "anyOf" in s:
            branch = [self._check(v, sub, at) for sub in s["anyOf"]]
            if all(branch):
                errs.append("%s: %s" % (where, s.get("description") or "matches none of the allowed forms"))
        if "oneOf" in s:
            ok = sum(1 for sub in s["oneOf"] if not self._check(v, sub, at))
            if ok != 1:
                errs.append("%s: %s" % (where, s.get("description") or "must match exactly one allowed form"))
        if "not" in s and not self._check(v, s["not"], at):
            errs.append("%s: %s" % (where, s["not"].get("description", "form is not allowed")))
        if "if" in s:
            if not self._check(v, s["if"], at):
                if "then" in s:
                    errs += self._check(v, s["then"], at)
            elif "else" in s:
                errs += self._check(v, s["else"], at)
        return errs


_cached: Dict[str, Validator] = {}


def rules_validator() -> Validator:
    if "rules" not in _cached:
        _cached["rules"] = Validator(load_schema())
    return _cached["rules"]
