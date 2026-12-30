"""The JSON-Schema subset validator."""

from __future__ import annotations

import pytest

from creo_seo import minischema


def messages(instance, schema):
    return [(p.path, p.level) for p in minischema.validate(instance, schema)]


@pytest.mark.parametrize("schema, good, bad", [
    ({"type": "string"}, "a", 1),
    ({"type": "integer"}, 3, True),
    ({"type": "number"}, 1.5, "1"),
    ({"type": "boolean"}, False, 0),
    ({"type": ["string", "null"]}, None, 2),
    ({"enum": ["a", "b"]}, "a", "c"),
    ({"const": 1}, 1, True),
    ({"type": "string", "minLength": 2}, "ab", "a"),
    ({"type": "string", "pattern": "^a"}, "ab", "ba"),
    ({"type": "integer", "minimum": 1, "maximum": 3}, 2, 4),
    ({"type": "integer", "minimum": 1}, 1, 0),
    ({"type": "array", "items": {"type": "string"}, "minItems": 1}, ["a"], []),
    ({"type": "array", "maxItems": 1}, [1], [1, 2]),
    ({"type": "string", "format": "date"}, "2026-01-31", "2026-02-31"),
    ({"type": "string", "format": "date-time"}, "2026-01-31T10:00:00Z", "2026-01-31"),
    ({"type": "string", "format": "uri"}, "https://example.com/a", "not a uri"),
    ({"anyOf": [{"type": "string"}, {"type": "null"}]}, None, 3),
    ({"oneOf": [{"type": "integer"}, {"type": "number"}]}, 1.5, 2),
    ({"$defs": {"n": {"type": "integer"}}, "$ref": "#/$defs/n"}, 1, "x"),
])
def test_keyword(schema, good, bad):
    assert minischema.validate(good, schema) == []
    assert minischema.errors(minischema.validate(bad, schema))


def test_required_names_the_field_and_what_was_expected():
    schema = {"type": "object", "required": ["url"], "properties": {"url": {"type": "string"}}}
    problem, = minischema.validate({}, schema, "site")
    assert problem.path == "site.url"
    assert "missing" in problem.message and "string" in problem.message


def test_paths_of_nested_items():
    schema = {"properties": {"site": {"properties": {"hosts": {"items": {"type": "string"}}}}}}
    assert messages({"site": {"hosts": [1]}}, schema) == [("site.hosts[0]", "error")]


def test_unknown_properties():
    props = {"a": {"type": "string"}}
    instance = {"a": "x", "b": 1}
    assert messages(instance, {"properties": props}) == []
    assert messages(instance, {"properties": props, "x-unknown": "warn"}) == [("b", "warning")]
    assert messages(instance, {"properties": props, "additionalProperties": False}) == [("b", "error")]
    assert messages(instance, {"properties": props, "additionalProperties": {"type": "string"}}) == [("b", "error")]


def test_string_values_are_not_echoed_for_pattern_failures():
    problem, = minischema.validate("hunter2", {"type": "string", "pattern": "^[0-9]+$"})
    assert "hunter2" not in problem.message


def test_load_schema_with_subfolder():
    assert minischema.load_schema("contract")["type"] == "object"
    assert minischema.load_schema("pointer")["required"] == ["contract"]
