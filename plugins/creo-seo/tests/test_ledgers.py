"""Append-only ledgers: latest line wins, nothing is rewritten, damage is named."""

from __future__ import annotations

import pytest

from creo_seo import ledgers, resolver

ENTRY = {"at": "2026-12-30T10:00:00Z", "action": "indexnow.ping", "target": "https://www.example.org/",
         "result": "ok", "approval": None, "run_date": None, "note": ""}


def test_append_keeps_every_line_and_latest_id_wins(tmp_path):
    path = tmp_path / "new" / "changes.jsonl"
    base = {"id": "C-1", "opened": "2026-12-01", "family": "f", "statement": "s", "metric": "m",
            "predicted": {"direction": "up"}, "grade_on": "2026-12-29", "hold_until": "2026-12-29"}
    ledgers.append(path, base, "changes")
    first = path.read_text()
    ledgers.append(path, {**base, "verdict": "worked"}, "changes")
    assert path.read_text().startswith(first)
    assert len(ledgers.read_all(path)) == 2
    assert ledgers.current(path)["C-1"]["verdict"] == "worked"


def test_missing_file_is_empty(tmp_path):
    assert ledgers.read_all(tmp_path / "none.jsonl") == []


def test_invalid_record_writes_nothing(tmp_path):
    path = tmp_path / "console-actions.jsonl"
    with pytest.raises(ledgers.LedgerError, match="result"):
        ledgers.append(path, {k: v for k, v in ENTRY.items() if k != "result"}, "console-actions")
    assert not path.exists()


def test_unfinished_last_line_is_not_glued(tmp_path):
    path = tmp_path / "console-actions.jsonl"
    path.write_text('{"a": 1}')
    ledgers.append(path, ENTRY, "console-actions")
    assert [r.get("a", r.get("action")) for r in ledgers.read_all(path)] == [1, "indexnow.ping"]


@pytest.mark.parametrize("bad", ['{"id": ', "[1]", '{"baseline": NaN}'])
def test_corrupt_line_is_named_by_number(tmp_path, bad):
    path = tmp_path / "changes.jsonl"
    path.write_text('{"id": "C-1"}\n\n' + bad + "\n")
    with pytest.raises(ledgers.LedgerError, match="line 3"):
        ledgers.read_all(path)


def test_line_without_key_is_named(tmp_path):
    path = tmp_path / "changes.jsonl"
    path.write_text('{"x": 1}\n')
    with pytest.raises(ledgers.LedgerError, match="line 1"):
        ledgers.current(path)


def test_path_and_unknown_name(copy_fixture):
    contract = resolver.resolve(cwd=copy_fixture("content-locales")).contract
    assert ledgers.path(contract, "changes").name == "changes.jsonl"
    with pytest.raises(ledgers.LedgerError):
        ledgers.path(contract, "other")
    del contract.data["paths"]["ledgers_dir"]
    with pytest.raises(ledgers.LedgerError) as caught:
        ledgers.path(contract, "changes")
    assert caught.value.code == 3
