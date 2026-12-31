"""A small JSON-Schema subset validator, standard library only.

Supported keywords: type (name or list of names), enum, const, required,
properties, additionalProperties (true | false | schema), x-unknown ("warn"),
items, minItems, maxItems, minLength, pattern, minimum, maximum, format
(date, date-time, uri), anyOf, oneOf and $ref to "#/$defs/<name>".

Messages never repeat a string value from the instance, except for enum and
const mismatches, so that a mistyped secret is not echoed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"

_TYPE_WORDS = {
    "object": "a table (object)",
    "array": "a list (array)",
    "string": "a string",
    "integer": "a whole number",
    "number": "a number",
    "boolean": "true or false",
    "null": "null",
}


@dataclass(frozen=True)
class Problem:
    """One finding: where it is, what is wrong, and whether it blocks."""

    path: str
    message: str
    level: str = "error"


def load_schema(name: str) -> dict:
    """Read schemas/<name>.schema.json; name may contain "/"."""
    with (SCHEMA_DIR / f"{name}.schema.json").open(encoding="utf-8") as handle:
        return json.load(handle)


def errors(problems: list[Problem]) -> list[Problem]:
    return [p for p in problems if p.level == "error"]


def warnings(problems: list[Problem]) -> list[Problem]:
    return [p for p in problems if p.level == "warning"]


def validate(instance, schema: dict, path: str = "") -> list[Problem]:
    """Validate instance against schema and return every problem found."""
    return _check(instance, schema, path, schema)


def _join(path: str, key: str) -> str:
    return f"{path}.{key}" if path else key


def _resolve_ref(schema: dict, root: dict) -> dict:
    while "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/$defs/"):
            raise ValueError(f"unsupported $ref: {ref}")
        schema = root["$defs"][ref[len("#/$defs/"):]]
    return schema


def _is_type(value, name: str) -> bool:
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "string":
        return isinstance(value, str)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "null":
        return value is None
    if isinstance(value, bool):
        return False
    if name == "integer":
        return isinstance(value, int) or (isinstance(value, float) and value.is_integer())
    if name == "number":
        return isinstance(value, (int, float))
    raise ValueError(f"unsupported type: {name}")


def _type_of(value) -> str:
    for name in ("null", "boolean", "integer", "number", "string", "array", "object"):
        if _is_type(value, name):
            return _TYPE_WORDS[name]
    return type(value).__name__


def _same(a, b) -> bool:
    """Equality that does not treat true as 1."""
    return isinstance(a, bool) == isinstance(b, bool) and a == b


def _expected(schema: dict, root: dict) -> str:
    """Plain words for what a schema accepts."""
    schema = _resolve_ref(schema, root)
    if "const" in schema:
        return f"the value {json.dumps(schema['const'])}"
    if "enum" in schema:
        return "one of: " + ", ".join(str(v) for v in schema["enum"])
    kinds = schema.get("type")
    if kinds:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        return " or ".join(_TYPE_WORDS[k] for k in kinds)
    return "a value"


def _check(value, schema: dict, path: str, root: dict) -> list[Problem]:
    schema = _resolve_ref(schema, root)
    out: list[Problem] = []
    kinds = schema.get("type")
    if kinds:
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if not any(_is_type(value, k) for k in kinds):
            return [Problem(path, f"expected {_expected(schema, root)}, got {_type_of(value)}")]
    if "const" in schema and not _same(value, schema["const"]):
        out.append(Problem(path, f"expected {_expected(schema, root)}, got {json.dumps(value, default=str)}"))
    if "enum" in schema and not any(_same(value, v) for v in schema["enum"]):
        out.append(Problem(path, f"expected {_expected(schema, root)}; got {json.dumps(value, default=str)}"))
    if isinstance(value, str):
        out += _check_string(value, schema, path)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        out += _check_number(value, schema, path)
    elif isinstance(value, list):
        out += _check_array(value, schema, path, root)
    elif isinstance(value, dict):
        out += _check_object(value, schema, path, root)
    for keyword in ("anyOf", "oneOf"):
        if keyword in schema:
            out += _check_branches(value, schema[keyword], keyword, path, root)
    return out


def _check_string(value: str, schema: dict, path: str) -> list[Problem]:
    out = []
    if len(value) < schema.get("minLength", 0):
        out.append(Problem(path, f"expected a string of at least {schema['minLength']} character(s)"))
    if "pattern" in schema and not re.search(schema["pattern"], value):
        wanted = schema.get("x-pattern-hint") or f"text matching {schema['pattern']}"
        out.append(Problem(path, f"expected {wanted}"))
    if "format" in schema and not _format_ok(value, schema["format"]):
        out.append(Problem(path, f"expected a value in {schema['format']} format"))
    return out


def _format_ok(value: str, name: str) -> bool:
    try:
        if name == "date":
            return len(value) == 10 and bool(date.fromisoformat(value))
        if name == "date-time":
            return "T" in value and bool(datetime.fromisoformat(value))
        if name == "uri":
            parts = urlsplit(value)
            return bool(parts.scheme and (parts.netloc or parts.path)) and " " not in value
    except ValueError:
        return False
    return True


def _check_number(value, schema: dict, path: str) -> list[Problem]:
    out = []
    if "minimum" in schema and value < schema["minimum"]:
        out.append(Problem(path, f"expected a number of at least {schema['minimum']}, got {value}"))
    if "maximum" in schema and value > schema["maximum"]:
        out.append(Problem(path, f"expected a number of at most {schema['maximum']}, got {value}"))
    return out


def _check_array(value: list, schema: dict, path: str, root: dict) -> list[Problem]:
    out = []
    if len(value) < schema.get("minItems", 0):
        out.append(Problem(path, f"expected at least {schema['minItems']} item(s), got {len(value)}"))
    if "maxItems" in schema and len(value) > schema["maxItems"]:
        out.append(Problem(path, f"expected at most {schema['maxItems']} item(s), got {len(value)}"))
    if "items" in schema:
        for index, item in enumerate(value):
            out += _check(item, schema["items"], f"{path}[{index}]", root)
    return out


def _check_object(value: dict, schema: dict, path: str, root: dict) -> list[Problem]:
    out = []
    props = schema.get("properties", {})
    for name in schema.get("required", []):
        if name not in value:
            wanted = _expected(props[name], root) if name in props else "a value"
            out.append(Problem(_join(path, name), f"missing required field; expected {wanted}"))
    extra = schema.get("additionalProperties", True)
    for key, item in value.items():
        where = _join(path, key)
        if key in props:
            out += _check(item, props[key], where, root)
        elif schema.get("x-unknown") == "warn":
            out.append(Problem(where, "unknown field; the engine ignores it", "warning"))
        elif extra is False:
            out.append(Problem(where, "unknown field; it is not allowed here"))
        elif isinstance(extra, dict):
            out += _check(item, extra, where, root)
    return out


def _check_branches(value, branches: list, keyword: str, path: str, root: dict) -> list[Problem]:
    results = [_check(value, branch, path, root) for branch in branches]
    passing = [r for r in results if not errors(r)]
    if not passing:
        closest = min(results, key=lambda r: len(errors(r)))
        wanted = " or ".join(_expected(b, root) for b in branches)
        if all(len(errors(r)) == 1 and errors(r)[0].path == path for r in results):
            return [Problem(path, f"expected {wanted}")]
        return closest
    if keyword == "oneOf" and len(passing) > 1:
        return [Problem(path, "matches more than one of the allowed forms; expected exactly one")]
    return warnings(passing[0])
