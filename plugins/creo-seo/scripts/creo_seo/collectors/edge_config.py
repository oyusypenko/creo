"""Turn an edge configuration record into a reading.

Rules enforced here: the engine only reads; a section that is not in the record
was not read (an empty list means "read, none"); a record with no section at all
is ``unavailable``; unknown fields are kept and named in the caveats.
"""

from __future__ import annotations

from ..minischema import errors, load_schema, validate as validate_schema, warnings
from . import BadInput, parse_day, reading

CAPABILITY = "edge_config"
ALLOWED_ACCESS = ("mcp", "browser", "export")
# The parts of a record that a check judges.
SECTIONS = ("bot_rules", "ai_crawlers", "managed_robots", "cache_rules", "redirect_rules",
            "challenges", "html_changes")


def check_record(record: object) -> list[str]:
    """Raise BadInput unless the record fits; return the names of unknown fields."""
    problems = validate_schema(record, load_schema(f"readings/{CAPABILITY}"))
    broken = errors(problems)
    if broken:
        detail = "; ".join(f"{p.path or '(record)'}: {p.message}" for p in broken[:8])
        raise BadInput(f"not an {CAPABILITY} record: {detail}")
    if parse_day(record["read_at"]) is None:
        raise BadInput(f"not an {CAPABILITY} record: read_at: not a date")
    return [p.path for p in warnings(problems)]


def missing_sections(record: dict) -> list[str]:
    return [name for name in SECTIONS if name not in record]


def to_reading(record: dict, access: str, unknown: list[str]) -> dict:
    """The envelope of one checked record; its single row is the record."""
    missing = missing_sections(record)
    caveats = list(record.get("caveats") or [])
    caveats += [f"unknown field kept, not judged: {name}" for name in unknown]
    if missing:
        caveats.append(f"not in the record, so not read: {', '.join(missing)}")
    more: dict = {"status": "partial" if missing else "ok"}
    if len(missing) == len(SECTIONS):
        more = {"status": "unavailable", "reason": "the record holds no edge setting"}
    return reading(CAPABILITY, [record], source=record["source"], access=access,
                   data_through=parse_day(record["read_at"]).isoformat(), caveats=caveats,
                   summary={}, **more)
