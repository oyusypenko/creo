"""Reference data files must match their schemas and stay self-consistent."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NAMES = ("crawler-matrix", "channel-ruleset")
TYPES = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def _load(folder: str, filename: str) -> dict:
    return json.loads((ROOT / folder / filename).read_text(encoding="utf-8"))


def _data(name: str) -> dict:
    return _load("reference", f"{name}.json")


def check(value, schema: dict, path: str = "$") -> list[str]:
    """Check the keyword subset the two reference schemas use."""
    if "type" in schema:
        names = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(TYPES[name](value) for name in names):
            return [f"{path}: wrong type"]
    found = []
    if "enum" in schema and value not in schema["enum"]:
        found.append(f"{path}: not in enum")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            found.append(f"{path}: too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            found.append(f"{path}: pattern mismatch")
        if schema.get("format") == "date" and not _is_iso_date(value):
            found.append(f"{path}: not an ISO date")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        found += [f"{path}: missing {k}" for k in schema.get("required", []) if k not in value]
        for key, item in value.items():
            if key in props:
                found += check(item, props[key], f"{path}.{key}")
            elif schema.get("additionalProperties") is False:
                found.append(f"{path}: unknown key {key}")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            found.append(f"{path}: too few items")
        for index, item in enumerate(value):
            found += check(item, schema.get("items", {}), f"{path}[{index}]")
    return found


def _is_iso_date(value: str) -> bool:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("name", NAMES)
def test_matches_schema(name):
    assert check(_data(name), _load("schemas", f"{name}.schema.json")) == []


def test_checker_rejects_bad_data():
    schema = _load("schemas", "crawler-matrix.schema.json")
    data = _data("crawler-matrix")
    data["crawlers"][0]["class"] = "other"
    data["crawlers"][1]["last_verified"] = "yesterday"
    del data["crawlers"][2]["token"]
    assert len(check(data, schema)) == 3


def test_crawler_tokens_unique_and_dates_iso():
    rows = _data("crawler-matrix")["crawlers"]
    tokens = [row["token"].lower() for row in rows]
    assert len(tokens) == len(set(tokens))
    for row in rows:
        assert row["last_verified"] is None or _is_iso_date(row["last_verified"])
        if row["last_verified"] is None:
            assert row["notes"]


def test_no_host_in_two_channel_lists():
    rules = _data("channel-ruleset")
    hosts = [h for source in rules["ai_sources"] for h in source["hosts"]]
    hosts += rules["search_hosts"] + rules["social_hosts"]
    assert sorted({h for h in hosts if hosts.count(h) > 1}) == []
    assert not [h for h in hosts if h.startswith("www.")]


def test_ai_source_ids_and_utm_sources_unique():
    sources = _data("channel-ruleset")["ai_sources"]
    ids = [source["id"] for source in sources]
    utms = [u for source in sources for u in source["utm_sources"]]
    assert len(ids) == len(set(ids)) == 6
    assert len(utms) == len(set(utms))
