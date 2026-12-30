"""Check the JSON-LD of the served HTML against reference/structured-data-rules.json.

Only top-level objects, @graph members and mainEntity are judged; an object
nested as an author or a publisher is a reference, not a feature of the page.
"""

from __future__ import annotations

import json
from pathlib import Path

from .htmlmeta import PageFacts, extract

RULES_FILE = Path(__file__).resolve().parents[2] / "reference" / "structured-data-rules.json"


def load_rules() -> dict:
    return json.loads(RULES_FILE.read_text(encoding="utf-8"))


def _nodes(block):
    if isinstance(block, list):
        for item in block:
            yield from _nodes(item)
        return
    if not isinstance(block, dict):
        return
    yield block
    for key in ("@graph", "mainEntity"):
        if key in block:
            yield from _nodes(block[key])


def _present(node: dict, path: str) -> bool:
    """A dotted path has a non-empty value (in any item when a list is crossed)."""
    values = [node]
    for key in path.split("."):
        found = []
        for value in values:
            for item in value if isinstance(value, list) else [value]:
                if isinstance(item, dict) and key in item:
                    found.append(item[key])
        values = found
    return any(v not in (None, "", [], {}) for v in values)


def _finding(url, type_name, prop, level, message, source=None) -> dict:
    return {"url": url, "type": type_name, "property": prop, "level": level,
            "message": message, "source": source}


def _check_node(node: dict, type_name: str, rule: dict, url: str) -> list[dict]:
    out = []
    source = rule.get("source")
    for level in ("required", "recommended"):
        for prop in rule.get(level, []):
            if not _present(node, prop):
                out.append(_finding(url, type_name, prop, level,
                                    f"{type_name} lacks {level} property {prop}", source))
    for choices in rule.get("one_of", []):
        if not any(_present(node, prop) for prop in choices):
            name = "|".join(choices)
            out.append(_finding(url, type_name, name, "required",
                                f"{type_name} needs one of {', '.join(choices)}", source))
    items = rule.get("items")
    if items and _present(node, items["property"]):
        entries = node[items["property"]]
        entries = entries if isinstance(entries, list) else [entries]
        for index, entry in enumerate(entries):
            last = index == len(entries) - 1
            for prop in items["required"]:
                if last and prop in items.get("optional_on_last", []):
                    continue
                if not isinstance(entry, dict) or not _present(entry, prop):
                    name = f"{items['property']}[{index}].{prop}"
                    out.append(_finding(url, type_name, name, "required",
                                        f"{type_name} lacks required property {name}", source))
    order = {"required": 0, "recommended": 1}
    return sorted(out, key=lambda f: order[f["level"]])


def validate_facts(facts: PageFacts | dict, url: str, rules: dict | None = None) -> list[dict]:
    """Findings for the JSON-LD of one page; levels required, recommended, info."""
    rules = rules or load_rules()
    get = facts.get if isinstance(facts, dict) else lambda name: getattr(facts, name)
    out = [_finding(url, None, None, "required", f"JSON-LD does not parse: {error}")
           for error in get("jsonld_errors") or []]
    for block in get("jsonld") or []:
        for node in _nodes(block):
            declared = node.get("@type")
            for name in declared if isinstance(declared, list) else [declared]:
                if not isinstance(name, str):
                    continue
                if name in rules.get("no_rich_result", {}):
                    out.append(_finding(url, name, None, "info",
                                        f"{name} markup earns no Google rich result",
                                        rules["no_rich_result"][name]["source"]))
                rule = rules["types"].get(rules.get("aliases", {}).get(name, name))
                if rule and set(node) - {"@type", "@id", "@context"}:
                    out += _check_node(node, name, rule, url)
    return out


def validate_html(html: str, url: str, rules: dict | None = None) -> list[dict]:
    return validate_facts(extract(html, url), url, rules)
