"""The prompt panel: rates with n and an interval, no trend where intervals overlap."""

from __future__ import annotations

import json
import sys

import pytest

from creo_seo.geo import panel
from test_geo_common import DATA, cli, project

ENGINES, PROMPTS = ("chatgpt", "perplexity"), ("p01", "p02")


def answer(engine, prompt, run, mentions=False, cited=False, **more) -> dict:
    return {"panel_version": 1, "prompt_id": prompt, "run_n": run, "engine": engine,
            "model": "not shown", "at": "2026-01-15T10:00:00Z", "web_search": "yes",
            "answer_text": "Try Partsbin." if mentions else "Try Widgetly.",
            "cited_urls": ["https://www.example.com/guides/a/"] if cited
            else ["https://reviews.example.net/best"], **more}


def fill(root, run_date: str, mentioned: int) -> None:
    """20 canned answers, the first ``mentioned`` per engine naming the brand."""
    folder = root / "docs" / "seo" / "runs" / run_date / "panel"
    folder.mkdir(parents=True)
    for engine in ENGINES:
        number = 0
        for prompt in PROMPTS:
            for run in range(1, 6):
                number += 1
                record = answer(engine, prompt, run, number <= mentioned, number <= mentioned)
                (folder / f"{engine}.{prompt}.{run}.json").write_text(json.dumps(record))


def test_wilson():
    assert panel.wilson(5, 10) == (0.2366, 0.7634)
    low, high = panel.wilson(0, 10)
    assert low == 0.0 and 0.27 < high < 0.29
    with pytest.raises(ValueError):
        panel.wilson(1, 0)


def test_report_has_n_interval_and_no_change_where_intervals_overlap(copy_fixture):
    root = project(copy_fixture)
    fill(root, "2025-12-15", 2)
    fill(root, "2026-01-15", 4)
    result = cli(root, "panel", "report")
    for block in (*result["engines"].values(), result["overall"]):
        rate = block["mention_rate"]
        assert rate["state"] == "sampled" and rate["n"] == block["n"] > 0
        assert rate["interval"][0] < rate["value"] < rate["interval"][1]
        assert block["change"] == {"mention_rate": "no change shown",
                                   "citation_rate": "no change shown"}
    assert result["previous_run"] == "2025-12-15"
    assert result["engines"]["chatgpt"]["mention_rate"]["value"] == 0.4
    saved = json.loads((root / "docs/seo/runs/2026-01-15/readings/ai_panel.json").read_text())
    assert saved["summary"]["panel_n"]["value"] == 20
    assert saved["summary"]["panel_mention_rate"] == {"value": 0.4, "state": "sampled", "n": 20,
                                                      "reason": "n=20"}
    row = cli(root, "weekly", "record", "--dry-run", code=None)["row"]
    assert (row["panel_mention_rate"], row["panel_n"], row["panel_version"]) == ("0.4", "20", "1")


def test_change_only_when_intervals_separate(copy_fixture):
    root = project(copy_fixture)
    fill(root, "2025-12-15", 0)
    fill(root, "2026-01-15", 10)
    result = cli(root, "panel", "report")
    assert result["engines"]["chatgpt"]["change"]["mention_rate"] == "up"


def test_other_web_search_mode_is_not_compared(copy_fixture):
    root = project(copy_fixture)
    fill(root, "2025-12-15", 0)
    fill(root, "2026-01-15", 10)
    for path in (root / "docs/seo/runs/2025-12-15/panel").glob("*.json"):
        path.write_text(json.dumps({**json.loads(path.read_text()), "web_search": "no"}))
    result = cli(root, "panel", "report")
    assert result["overall"]["change"]["mention_rate"].startswith("not comparable")


def test_engine_without_answers_is_not_read(copy_fixture):
    root = project(copy_fixture)
    cli(root, "panel", "ingest", "--file", str(DATA / "answer.json"))
    result = cli(root, "panel", "report")
    assert result["engines"]["perplexity"]["mention_rate"]["value"] is None
    assert result["engines"]["perplexity"]["mention_rate"]["state"] == "not_read"
    assert result["engines"]["chatgpt"]["citation_rate"]["count"] == 1


def test_plan_ingest_and_monthly_cap(copy_fixture):
    root = project(copy_fixture)
    plan = cli(root, "panel", "plan")
    assert len(plan["items"]) == 20 and plan["how"]["recipe"].endswith("ai-assistants.md")
    cli(root, "panel", "ingest", "--file", str(DATA / "answer.json"))
    cli(root, "panel", "ingest", "--file", str(DATA / "answer.json"))
    folder = root / "docs/seo/runs/2026-01-15/panel"
    assert len(list(folder.glob("chatgpt.p01.1*.json"))) == 2  # nothing is overwritten
    ledger = (root / "docs/seo/ledgers/console-actions.jsonl").read_text()
    assert ledger.count('"panel.run"') == 1
    assert len(cli(root, "panel", "plan")["items"]) == 19  # the same run may be resumed
    later = cli(root, "panel", "plan", "--run-date", "2026-01-22", code=1)
    assert later["items"] == [] and "cap" in later["decision"]["reason"]


def test_refused_answer_is_kept(copy_fixture, tmp_path):
    root = project(copy_fixture)
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(answer("chatgpt", "p99", 1)))
    result = cli(root, "panel", "ingest", "--file", str(bad), code=2)
    assert "p99" not in result["message"] and "prompt_id" in result["message"]
    assert len(list((root / "docs/seo/runs/2026-01-15/panel/rejected").glob("*.json"))) == 1


def test_undeclared_panel_is_unavailable(copy_fixture):
    root = project(copy_fixture, access="none")
    cli(root, "panel", "plan", code=3)


PROVIDER = """import argparse, json
p = argparse.ArgumentParser()
for name in ("engine", "prompt-id", "run-n", "panel-version", "prompt"):
    p.add_argument("--" + name)
a = p.parse_args()
print(json.dumps({"model": "sample-model", "at": "2026-01-15", "web_search": "yes",
                  "answer_text": "Partsbin", "cited_urls": []}))
"""


def test_provider_needs_approval_then_runs_within_the_cap(copy_fixture):
    root = project(copy_fixture, access="provider", command=f"{sys.executable} provider.py")
    (root / "provider.py").write_text(PROVIDER)
    refused = cli(root, "panel", "run", code=4)  # policy.paid_api = ask
    assert refused["stored"] == []
    contract = root / ".creo" / "seo.toml"
    contract.write_text(contract.read_text().replace('paid_api = "ask"', 'paid_api = "capped"'))
    approvals = root / "docs/seo/approvals.toml"
    approvals.write_text(approvals.read_text() + '\n[[approval]]\nid = "A-panel"\n'
                         'date = 2026-01-01\nby = "owner"\naction = "paid.api_call"\n'
                         'limit = "3 a month"\nconditions = ""\nmax_per_month = 3\nsource = "test"\n')
    result = cli(root, "panel", "run", code=1)
    assert len(result["stored"]) == 3 and result["stopped"]["code"] == 1
    assert cli(root, "panel", "report")["overall"]["routes"] == ["provider"]


def provider_project(copy_fixture):
    root = project(copy_fixture, access="provider", command=f"{sys.executable} provider.py")
    (root / "provider.py").write_text(PROVIDER)
    return root


def ledger_lines(root) -> list[dict]:
    path = root / "docs/seo/ledgers/console-actions.jsonl"
    text = path.read_text() if path.exists() else ""
    entries = [json.loads(line) for line in text.splitlines()]
    return [e for e in entries if e["action"] in ("panel.run", "paid.api_call")]


YES = ("--owner-said", "yes, run three calls")


def test_owner_yes_covers_a_stated_number_of_calls(copy_fixture):
    root = provider_project(copy_fixture)
    assert "--limit 20" in cli(root, "panel", "plan", code=4)["needs"]
    refused = cli(root, "panel", "run", "--limit", "3", code=4)
    assert "20 paid call(s)" in refused["stopped"]["reason"]
    unlimited = cli(root, "panel", "run", *YES, code=2)
    assert "--limit" in unlimited["message"] and "20 pending" in unlimited["message"]
    assert ledger_lines(root) == []
    result = cli(root, "panel", "run", "--limit", "3", *YES)
    assert len(result["stored"]) == 3
    paid = [e for e in ledger_lines(root) if e["action"] == "paid.api_call"]
    assert len(paid) == 3
    assert all(e["approval"] == "session" and YES[1] in e["note"] for e in paid)
    assert [e["approval"] for e in ledger_lines(root) if e["action"] == "panel.run"] == [None]
    cli(root, "panel", "run", "--limit", "3", code=4)  # the yes was for that one run


@pytest.mark.parametrize("how", ["plan", "environment"])
def test_owner_yes_is_refused_unattended(copy_fixture, monkeypatch, how):
    root = provider_project(copy_fixture)
    if how == "plan":
        cli(root, "weekly", "start", "--unattended", code=None)
    else:
        monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    refused = cli(root, "panel", "run", "--limit", "3", *YES, code=4)
    assert "unattended" in refused["stopped"]["reason"] and refused["stored"] == []
    assert ledger_lines(root) == []


def test_owner_yes_does_not_lift_paid_api_never(copy_fixture):
    root = provider_project(copy_fixture)
    contract = root / ".creo" / "seo.toml"
    contract.write_text(contract.read_text().replace('paid_api = "ask"', 'paid_api = "never"'))
    refused = cli(root, "panel", "run", "--limit", "3", *YES, code=1)
    assert refused["stored"] == [] and ledger_lines(root) == []


def test_the_panel_reading_is_a_valid_reading(copy_fixture):
    from creo_seo.collectors import validate_reading

    root = project(copy_fixture)
    fill(root, "2026-01-15", 4)
    cli(root, "panel", "report")
    saved = json.loads((root / "docs/seo/runs/2026-01-15/readings/ai_panel.json").read_text())
    assert validate_reading(saved) == []
