"""The GEO track: access for AI agents, sampled visibility, off-site presence,
the assistant surface, integrity and the two scorecards.

Shared rules: every finding has an id, the catalog id when one applies, a value
state and its evidence; nothing here computes a composite score.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .. import runstore

MATRIX_FILE = Path(__file__).resolve().parents[3] / "reference" / "crawler-matrix.json"
CLASSES = ("training", "search", "user_triggered")
# Matrix tokens that only control use: no crawler sends them as a user agent.
CONTROL_TOKENS = frozenset(("google-extended", "applebot-extended"))


class GeoError(Exception):
    """A command cannot do its work: ``code`` 2 (bad input) or 3 (unavailable)."""

    def __init__(self, message: str, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


def matrix() -> list[dict]:
    """The crawler rows of reference/crawler-matrix.json."""
    return json.loads(MATRIX_FILE.read_text(encoding="utf-8"))["crawlers"]


def finding(check: str, level: str, message: str, evidence: str, *, catalog_id: str | None = None,
            state: str = "measured", family: str | None = None, n: int | None = None) -> dict:
    out = {"id": check, "catalog_id": catalog_id, "level": level, "family": family,
           "state": state, "evidence": evidence, "message": message}
    if n is not None:
        out["n"] = n
    return out


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def save_checks(contract, run_date: str, name: str, findings: list[dict],
                extra: dict | None = None) -> str | None:
    """Write checks/<name>.json of the run; None when the contract maps no run folder."""
    document = {"generated_at": now_iso(), "findings": findings, **(extra or {})}
    try:
        return str(runstore.save_json(contract, run_date, f"checks/{name}.json", document))
    except runstore.RunStoreError:
        return None


def read_source(source: str, view=None) -> str:
    """The text of a local file, or of a URL fetched under the project's policy."""
    if source.startswith(("http://", "https://")):
        from .. import live
        from ..fetch import FetchError, FetchRefused

        if view is None:
            raise GeoError(f"{source}: a URL cannot be read here")
        try:
            response, _ = live.get(source, view)
        except (FetchRefused, FetchError) as exc:
            raise GeoError(f"{source}: {exc}", 3) from None
        if response.status != 200:
            raise GeoError(f"{source}: HTTP {response.status}", 3)
        return response.text()
    try:
        return Path(source).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise GeoError(f"cannot read {source}: {exc.strerror}") from None
