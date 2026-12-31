"""The daily run: watches, the ledger, and that it never goes beyond watching."""

from __future__ import annotations

import contextlib
import json
import re

import pytest

from conftest import PLUGIN_ROOT, local_server, run_cli
from creo_seo import daily, ledgers
from creo_seo.resolver import resolve

TODAY = "2026-12-30"
UPDATES = PLUGIN_ROOT / "tests" / "data" / "collectors_search_status.json"


@contextlib.contextmanager
def served(root):
    with local_server(root / "site") as base:
        path = root / ".creo" / "seo.toml"
        path.write_text(re.sub(r'local_url = ".*?"', f'local_url = "{base}"', path.read_text()))
        yield base


@pytest.fixture
def project(copy_fixture, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    return copy_fixture("programmatic-recovery")


def cli(root, *args):
    code, out, err = run_cli(["daily", *args, "--today", TODAY, "--json"], cwd=root)
    assert out, err
    return code, json.loads(out)


def check(root, base, updates=UPDATES):
    return cli(root, "check", "--base", base, "--updates-file", str(updates))


def change(root, **fields):
    record = {"id": "CH-9", "opened": "2026-12-01", "family": "parts", "statement": "s",
              "metric": "google_indexed", "predicted": {"direction": "up"},
              "grade_on": "2027-02-01", "hold_until": "2027-02-01", **fields}
    with (root / "docs/seo/ledgers/changes.jsonl").open("a") as handle:
        handle.write(json.dumps(record) + "\n")


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts}


def test_start_writes_the_run_state(project):
    code, result = cli(project, "start", "--unattended")
    assert code == 0 and result["unattended"] is True
    saved = json.loads((project / f"docs/seo/runs/{TODAY}/daily.json").read_text())
    assert saved["checks"]["deploy"] == {"will_check": True, "reason": None}
    assert cli(project, "start")[1]["unattended"] is True      # sticky for the date
    assert not (project / f"docs/seo/runs/{TODAY}/plan.json").exists()


def test_quiet_check_exits_0_and_touches_only_the_run_folder(project, tmp_path):
    empty = tmp_path / "updates.json"
    empty.write_text("[]")
    with served(project) as base:
        before = files(project)
        code, result = check(project, base, empty)
    states = {name: w["state"] for name, w in result["watches"].items()}
    assert states["deploy"] == states["search_updates"] == "ok", result
    assert states["changes_due"] == states["fixes_unverified"] == "ok"
    assert code == (1 if result["attention"] else 0)
    written = set(files(project).items()) - set(before.items())
    assert {name for name, _ in written} == {f"docs/seo/runs/{TODAY}/checks/daily.json"}


def test_due_changes_and_unverified_fixes_need_attention(project, tmp_path):
    change(project, id="CH-8", grade_on="2026-12-29")
    change(project, id="CH-9", **{"class": "fix", "live": "2026-12-28", "grade_on": "2026-12-28"})
    change(project, id="CH-10", **{"class": "fix"})                        # not live
    change(project, id="CH-11", **{"class": "fix", "live": "2026-12-20", "verdict": "worked",
                                   "verdict_date": "2026-12-21"})
    with served(project) as base:
        code, result = check(project, base)
    assert code == 1
    assert "daily.changes_due:CH-8" in result["attention"]
    assert "daily.changes_due:CH-9" not in result["attention"]
    assert [i for i in result["attention"] if "fixes_unverified" in i] == \
        ["daily.fixes_unverified:CH-9"]


def test_search_update_of_the_last_week(project, tmp_path):
    feed = tmp_path / "feed.json"
    feed.write_text(json.dumps([{"begin": "2026-12-28T00:00:00+00:00",
                                 "external_desc": "December 2026 core update",
                                 "service_name": "Ranking"}]))
    with served(project) as base:
        _, result = check(project, base, feed)
        _, broken = check(project, base, tmp_path / "missing.json")
    assert result["watches"]["search_updates"]["state"] == "attention"
    assert broken["watches"]["search_updates"]["state"] == "unavailable"
    assert "daily.search_updates.unavailable" in broken["attention"]


def test_broken_deploy_needs_attention(project):
    (project / "site" / "sitemap-parts-1.xml").unlink()
    with served(project) as base:
        code, result = check(project, base)
    assert code == 1 and result["watches"]["deploy"]["state"] == "attention"
    assert any(i.startswith("daily.deploy:IDX-05") for i in result["attention"])


def test_conversions_that_cannot_be_read_are_never_ok(project):
    (project / "scripts/seo/outcomes.py").write_text("raise SystemExit(1)\n")
    with served(project) as base:
        _, result = check(project, base)
    assert result["watches"]["conversions"]["state"] == "unavailable"
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace('outcomes = "python3 scripts/seo/outcomes.py"', "")
                    .replace('[sources.outcomes]\naccess = "command"', ""))
    with served(project) as base:
        _, result = check(project, base)
    watch = result["watches"]["conversions"]
    assert watch["state"] == "not_read" and "not declared" in watch["reason"]


def test_record_and_status(project):
    change(project, id="CH-8", grade_on="2026-12-29")
    code, _, err = run_cli(["daily", "record", "--today", TODAY], cwd=project)
    assert code == 1 and "daily check" in err
    cli(project, "start", "--unattended")
    with served(project) as base:
        check(project, base)
    code, line = cli(project, "record", "--note", "seen")
    assert code == 0 and line["state"] == "attention" and line["unattended"] is True
    assert line["watches"]["changes_due"] == "attention" and line["note"] == "seen"
    assert "daily" not in line["due"] and "baseline" in line["due"]
    assert run_cli(["daily", "record", "--today", TODAY], cwd=project)[0] == 1
    assert cli(project, "record", "--replace")[0] == 0
    path = project / "docs/seo/ledgers/daily.jsonl"
    assert len(ledgers.read_all(path)) == 2
    assert ledgers.check_lines(path, "daily") == []
    code, out, _ = run_cli(["daily", "status", "--days", "5", "--json"], cwd=project)
    assert code == 0 and [entry["date"] for entry in json.loads(out)["lines"]] == [TODAY]


def test_paused_records_one_line_and_requests_nothing(project):
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(
        "paused = false", 'paused = true\npaused_reason = "freeze"\npaused_date = 2026-12-01'))
    code, result = cli(project, "start")
    assert code == 0 and result["recorded"] is True
    assert cli(project, "start")[1]["recorded"] is False
    assert not (project / f"docs/seo/runs/{TODAY}").exists()
    code, result = cli(project, "check")            # no --base: nothing may be requested
    assert code == 0 and result["watches"] == {}
    [line] = daily.lines(resolve(cwd=project).contract)
    assert line["state"] == "paused" and line["note"].startswith("freeze")


def test_template_ledger_is_empty():
    assert (PLUGIN_ROOT / "templates/ledgers/daily.jsonl").read_bytes() == b""
