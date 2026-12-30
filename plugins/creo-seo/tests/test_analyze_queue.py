"""Eligibility and order of candidate work items; the command lines."""

from __future__ import annotations

import json

import pytest

from conftest import run_cli

from creo_seo.analyze import queue

from test_analyze_support import RUN, TODAY, project  # noqa: F401


def candidate(family="parts", **more):
    return {"family": family, "kind": "content", "evidence": "docs/seo/PLAN.md",
            "direction": "up", "effort_days": 2, **more}


def _build(project, items):
    return queue.build(project.resolved, RUN, TODAY, items)


def test_held_family_is_refused(project):
    found = _build(project, [candidate("guides", opportunity=1000), candidate(opportunity=10)])
    first, second = found["items"]
    assert first["family"] == "parts" and first["eligible"]
    assert not second["eligible"] and "on hold until 2027-01-11" in second["reasons"][0]


def test_order_uses_opportunity_confidence_fit_and_effort(project):
    found = _build(project, [candidate(opportunity=100), candidate(),
                             candidate(opportunity=100, confidence=0.5, icp_fit=3)])
    assert [e["id"] for e in found["items"]] == ["queue:3", "queue:1", "queue:2"]
    assert found["items"][0]["priority"]["value"] == 75
    assert found["items"][2]["priority"]["reason"] == "cannot rank: opportunity"


def test_ruled_out_disabled_and_undeclared(project):
    rules = project.root / "docs" / "seo" / "rules.md"
    rules.write_text(rules.read_text().replace(
        "- 2026-12-07: Do not ping", "- 2026-12-07: CNT-02 measured, no effect.\n- 2026-12-07: Do not ping"))
    found = _build(project, [candidate(catalog_id="CNT-02"), candidate(needs=["links"])])
    reasons = [r for e in found["items"] for r in e["reasons"]]
    assert any(r.startswith("CNT-02 is measured or ruled out") for r in reasons)
    assert "capability not declared: links" in reasons


def test_recovery_stop_condition(project):
    record = project.root / "docs" / "seo" / "runs" / "weekly.csv"
    lines = record.read_text().splitlines()
    head, row = lines[0].split(","), lines[1].split(",")
    updates = project.read("algorithm_updates")
    updates["rows"] = [{"name": "B", "start": "2026-12-01", "end": "2026-12-08", "kind": "ranking"},
                       {"name": "A", "start": "2026-11-01", "end": "2026-11-08", "kind": "ranking"}]
    project.write("algorithm_updates", updates)
    rows = []
    for day, data in (("10-30", "10-28"), ("11-23", "11-20"), ("12-21", "12-18")):
        row[head.index("run_date")] = f"2026-{day}"
        row[head.index("google_data_date")] = f"2026-{data}"
        rows.append(",".join(row))
    record.write_text("\n".join([lines[0], *rows]) + "\n")
    found = _build(project, [candidate()])
    assert found["stop_condition"]["state"] == "met"
    assert not found["items"][0]["eligible"]


def test_bad_candidates_are_a_usage_error(project):
    with pytest.raises(queue.QueueError):
        _build(project, [{"family": "parts"}])


def test_commands_write_their_lists(project, tmp_path):
    candidates = tmp_path / "queue.json"
    candidates.write_text(json.dumps([candidate("guides")]))
    commands = (["ai-reads"], ["exposure"], ["converting-pages"], ["opportunity"],
                ["loss", "--since", "2026-12-14"], ["queue", "--file", str(candidates)])
    for command in commands:
        args = ["--cwd", str(project.root), "analyze", *command, "--today", TODAY,
                "--run-date", RUN]
        code, out, err = run_cli(args)
        assert code == 0, err
        assert (project.path("x").parents[1] / "lists" / f"{command[0]}.json").is_file()
        assert out.startswith(command[0])
    code, out, _ = run_cli(["--cwd", str(project.root), "--json", "analyze", "queue", "--file",
                            str(candidates), "--today", TODAY])
    assert code == 0 and json.loads(out)["items"][0]["eligible"] is False
    code, _, err = run_cli(["--cwd", str(project.root), "analyze", "queue", "--file",
                            str(tmp_path / "missing.json"), "--today", TODAY])
    assert code == 2 and "cannot read" in err
