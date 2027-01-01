"""ops path: each stage done and not done, the strategy marker, and the whole walk."""

from __future__ import annotations

import json
import re
import shutil

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import path as journey
from test_e2e_workflows import Project, make, only_local  # noqa: F401 - fixtures

TODAY = "2027-01-04"
FIXTURE = "programmatic-recovery"
CONTRACT = ".creo/seo.toml"
PLAN = "docs/seo/PLAN.md"
ITEMS = "docs/seo/ledgers/action-items.jsonl"
STRATEGY = "## Strategy (2027-01-04)\n\nGuides first: they convert.\n"


def path(project: Project, today: str = TODAY) -> dict:
    return project.json("ops", "path", "--today", today)


def stage(found: dict, ident: str) -> dict:
    return next(s for s in found["stages"] if s["id"] == ident)


def states(found: dict) -> list[str]:
    return [s["state"] for s in found["stages"]]


def baseline(project: Project, day: str = TODAY, findings: tuple = ()) -> None:
    """A finished baseline and its register."""
    project.write(f"docs/seo/runs/{day}/baseline.json", {"finished_at": f"{day}T10:00:00Z"})
    project.write(f"docs/seo/runs/{day}/lists/findings.json", {"findings": list(findings)})


def finding(ident: str, level: str = "fail") -> dict:
    return {"id": ident, "level": level, "state": "measured", "kind": "code", "family": "parts",
            "step": "codebase", "catalog_id": None, "message": f"broken {ident}",
            "evidence": "scripts/seo/live_check.py:1"}


def undecide(project: Project) -> None:
    project.edit(CONTRACT, '[sources.url_inspection]\naccess = "none"\n', "")


def add_item(project: Project, title: str = "Fix the canonical of parts") -> str:
    return project.json("actionplan", "add", "--kind", "code", "--title", title,
                        "--family", "parts", "--today", TODAY)["id"]


def strategy(project: Project) -> None:
    with project.path(PLAN).open("a", encoding="utf-8") as handle:
        handle.write("\n" + STRATEGY)
    project.run("ops", "mark-strategy", "--today", TODAY)


def test_without_a_contract(tmp_path):
    project = Project(tmp_path)
    found = path(project)
    assert list(found) == ["stages", "plans", "current", "next", "operating", "read_only"]
    assert [(p["id"], p["state"]) for p in found["plans"]] == [
        ("adoption", "current"), ("action", "later"), ("operating", "later")]
    assert [s["id"] for s in found["stages"]] == [s[0] for s in journey.STAGES]
    assert states(found) == ["current"] + ["later"] * 6
    assert found["current"] == "connect" and not found["operating"]
    text = project.run("ops", "path", "--today", TODAY)
    assert "You are here: 1 Connect the project" in text
    assert project.run("ops", "path", "--next", "--today", TODAY) == "Next: /creo-seo:setup\n"
    assert list(tmp_path.iterdir()) == []


def test_a_broken_or_missing_named_contract_is_an_error(make):
    project = make(FIXTURE)
    project.run("--contract", "nope.toml", "ops", "path", code=2)
    project.edit(CONTRACT, 'stage = "recovery"', 'stage = "rebuilding"')
    project.run("ops", "path", code=2)


def test_stage_1_needs_doctor_without_a_failure(make):
    project = make(FIXTURE)
    assert stage(path(project), "connect")["state"] == "done"
    project.path("docs/seo/facts.md").unlink()
    found = path(project)
    assert found["current"] == "connect"
    assert "paths.facts" in stage(found, "connect")["detail"]


def test_stage_2_lists_what_is_empty_or_undecided(make):
    project = make(FIXTURE)
    assert stage(path(project), "prepare")["state"] == "done"  # access "none" is a decision
    undecide(project)
    found = path(project)
    assert found["current"] == "prepare" and "sources.url_inspection" in found["next"]
    project.edit(CONTRACT, 'live_check = "python3 scripts/seo/live_check.py"\n', "")
    assert "adapters.live_check" in stage(path(project), "prepare")["detail"]
    project.write("docs/seo/rules.md", "# Local rules\n")
    found = path(project)
    assert "local_rules: still the template" in stage(found, "prepare")["detail"]
    assert "docs/seo/rules.md" in found["next"]


def test_stage_3_needs_a_finished_baseline(make):
    project = make(FIXTURE)
    assert path(project)["current"] == "baseline"
    project.run("baseline", "start", "--today", TODAY)
    detail = stage(path(project), "baseline")["detail"]
    assert "is open" in detail and "pending" in detail
    baseline(project)
    assert stage(path(project), "baseline")["state"] == "done"


def test_stages_4_and_5_follow_the_action_items(make):
    project = make(FIXTURE)
    baseline(project)
    found = path(project)
    assert stage(found, "action_plan")["detail"] == "the baseline proposed nothing"
    first, second = add_item(project), add_item(project, "Fix the title of parts")
    assert "2 still proposed" in stage(path(project), "action_plan")["detail"]
    project.run("actionplan", "accept", first, "--owner-said", "yes, that one",
                "--today", TODAY)
    assert path(project)["current"] == "action_plan"
    project.run("actionplan", "set", second, "--state", "dropped", "--reason", "not wanted",
                "--today", TODAY)
    found = path(project)
    assert found["current"] == "fixes" and "0 of 1" in stage(found, "fixes")["detail"]
    assert "next batch of 1 fix" in found["next"]
    project.run("actionplan", "set", first, "--state", "in_progress", "--today", TODAY)
    project.run("actionplan", "set", first, "--state", "shipped", "--today", TODAY)
    project.run("actionplan", "set", first, "--state", "verified", "--today", TODAY)
    assert stage(path(project), "fixes")["state"] == "done"


def test_a_baseline_that_proposes_nothing_confirms_itself(make):
    project = make(FIXTURE)
    baseline(project, findings=(finding("f-info", "info"),))
    found = path(project)
    assert stage(found, "action_plan")["detail"] == "the baseline proposed nothing"
    assert stage(found, "fixes")["state"] == "done" and found["current"] == "strategy"


def test_findings_not_proposed_yet_keep_stage_4_open(make):
    project = make(FIXTURE)
    baseline(project, findings=(finding("f-one"),))
    found = path(project)
    assert found["current"] == "action_plan" and stage(found, "fixes")["state"] == "later"
    assert "1 finding(s)" in stage(found, "action_plan")["detail"]
    assert "`actionplan propose` inside /creo-seo:baseline" in found["next"]
    project.run("actionplan", "propose", "--today", TODAY)
    assert "1 still proposed" in stage(path(project), "action_plan")["detail"]
    project.run("actionplan", "set", "AP-1", "--state", "dropped", "--reason", "no",
                "--today", TODAY)
    assert stage(path(project), "action_plan")["state"] == "done"  # dropped answers it


def test_a_blocked_stage_is_never_offered(make):
    project = make(FIXTURE)
    project.edit(CONTRACT, 'cron = "0 9 * * *"\n', "")
    assert "daily job" in project.run("ops", "path", "--today", TODAY).split("Also possible")[1]
    project.edit(CONTRACT, "paused = false",
                 'paused = true\npaused_reason = "owner away"\npaused_date = 2026-12-28')
    assert "daily job" not in project.run("ops", "path", "--today", TODAY).split("You are here")[1]


def test_a_paused_contract_blocks_the_fixes_and_the_routine(make):
    project = make(FIXTURE)
    baseline(project)
    item = add_item(project)
    project.run("actionplan", "accept", item, "--owner-said", "yes", "--today", TODAY)
    project.edit(CONTRACT, "paused = false",
                 'paused = true\npaused_reason = "owner away"\npaused_date = 2026-12-28')
    found = path(project)
    assert found["current"] == "fixes"
    assert stage(found, "fixes")["blocked_by"] == (
        "the contract is paused: fixes ship through the weekly run")
    assert stage(found, "routine")["state"] == "later" and stage(found, "routine")["blocked_by"]
    assert "paused" in found["next"]
    assert "[blocked: " in project.run("ops", "path", "--today", TODAY)


def test_a_later_stage_can_be_done_first(make):
    project = make(FIXTURE)
    found = path(project)
    assert found["current"] == "baseline" and stage(found, "routine")["state"] == "done"


@pytest.mark.parametrize("today, state", [("2027-01-04", "done"), ("2027-01-05", "later")])
def test_stage_7_needs_a_line_of_the_last_8_days(make, today, state):
    project = make(FIXTURE)  # the newest run row is of 2026-12-28
    assert stage(path(project, today), "routine")["state"] == state


@pytest.mark.parametrize("old, new, said", [
    ('cron = "0 9 * * *"\n', "", "no schedule is declared"),
    ('cron = "0 9 * * *"', 'cron = "0 9 * * 1"', "does not fire every day"),
    ('cron = "0 9 * * *"', 'cron = "soon"', "not read")])
def test_stage_7_needs_a_schedule_that_fires(make, old, new, said):
    project = make(FIXTURE)
    project.edit(CONTRACT, old, new)
    assert said in stage(path(project), "routine")["detail"]


def test_stage_7_weekly_only_schedule_when_the_daily_watch_is_off(make):
    project = make(FIXTURE)
    project.edit(CONTRACT, "daily = true", "daily = false")
    project.edit(CONTRACT, 'cron = "0 9 * * *"', 'cron = "0 9 * * 1"')
    assert stage(path(project), "routine")["state"] == "done"
    project.edit(CONTRACT, 'cron = "0 9 * * 1"', 'cron = "0 9 * * 2"')
    assert "weekly day" in stage(path(project), "routine")["detail"]


def test_mark_strategy(make, monkeypatch):
    project = make(FIXTURE)
    mark = ["ops", "mark-strategy", "--today", TODAY]
    project.run(*mark, code=1)  # no Strategy section
    with project.path(PLAN).open("a", encoding="utf-8") as handle:
        handle.write("\n## Strategy\n\nWritten by the strategy workflow.\n")
    project.run(*mark, code=1)  # only the template
    project.edit(PLAN, "Written by the strategy workflow.", "Guides first.")
    assert stage(path(project), "strategy")["state"] == "later"  # not confirmed by a marker
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    project.run(*mark, code=1)
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    before = project.path(PLAN).read_text(encoding="utf-8")
    assert "marked:" in project.run(*mark)
    after = project.path(PLAN).read_text(encoding="utf-8")
    assert after.replace(journey.STRATEGY_START + "\n", "").replace(
        journey.STRATEGY_END + "\n", "") == before
    assert "unchanged:" in project.run(*mark)
    assert stage(path(project), "strategy")["state"] == "done"
    project.edit(PLAN, "Guides first.", "Written by the strategy workflow.")
    assert stage(path(project), "strategy")["state"] == "later"


def test_all_done_is_operating_and_the_output_is_stable(make):
    project = make(FIXTURE)
    baseline(project)
    item = add_item(project)
    project.run("actionplan", "set", item, "--state", "dropped", "--reason", "no",
                "--today", TODAY)
    strategy(project)
    found = path(project)
    assert found["operating"] and found["current"] is None
    assert states(found) == ["done"] * 7
    assert "weekly" in found["next"] and "baseline 2027-04-04" in found["next"]
    first = project.run("ops", "path", "--today", TODAY)
    assert "You are here: operating" in first and "Also possible" not in first
    assert project.run("ops", "path", "--today", TODAY) == first
    assert "Path: operating, 7 of 7" in project.run("ops", "status", "--today", TODAY)


def test_next_only_and_the_other_places_that_show_the_path(make):
    project = make(FIXTURE)
    undecide(project)
    only = project.run("ops", "path", "--next", "--today", TODAY)
    assert only.startswith("Next: ") and only.count("\n") == 1
    assert "Path: stage 2 of 7, Fill in what setup left empty" in project.run(
        "ops", "status", "--today", TODAY)
    tail = project.run("doctor").splitlines()[-2:]
    assert tail[0].startswith("Path: stage 2 of 7") and tail[1].startswith("Next: ")
    assert project.json("doctor")["path"]["current"] == "prepare"
    for command in (("baseline", "start"), ("weekly", "start")):
        lines = project.run(*command, "--today", TODAY).splitlines()[-2:]
        assert lines[0] == "You are here: 2 Fill in what setup left empty", command
        assert lines[1].startswith("Next: ")
    project.run("portfolio", "add", str(project.root), "--label", "sample")
    board = project.root.parent / "board.md"
    project.run("portfolio", "board", "--out", str(board), "--today", TODAY)
    text = board.read_text()
    assert re.search(r"\| Path \|$", text, re.M) and "| 2/7 prepare |" in text


def test_the_walk_from_setup_to_operating(tmp_path, monkeypatch):
    project = Project(tmp_path / "new-site")
    project.root.mkdir()
    monkeypatch.chdir(project.root)
    assert path(project)["current"] == "connect"
    answers = project.write("../answers.json", {
        "name": "example", "url": "https://www.example.com", "hosts": ["www.example.com"],
        "stage": "launch", "search_access": "browser",
        "search_property": "sc-domain:example.com"})
    project.run("setup", "write", "--answers", answers, ".")
    assert path(project)["current"] == "prepare"

    for name in ("rules.md", "facts.md"):
        shutil.copy(PLUGIN_ROOT / "fixtures" / FIXTURE / "docs/seo" / name,
                    project.path(f"docs/seo/{name}"))
    project.write("scripts/live_check.py", "print('{}')\n")
    with project.path(CONTRACT).open("a", encoding="utf-8") as handle:
        handle.write('\n[adapters]\nlive_check = "python3 scripts/live_check.py"\n')
    undecided = path(project)
    assert undecided["current"] == "prepare" and "market" in str(undecided)
    with project.path(CONTRACT).open("a", encoding="utf-8") as handle:
        handle.write('\n[market]\nservice = "none"\n')
    assert path(project)["current"] == "baseline"

    project.run("baseline", "start", "--today", TODAY)
    state = json.loads(project.path(f"docs/seo/runs/{TODAY}/baseline.json").read_text())
    for name, entry in state["steps"].items():
        if entry["status"] == "pending":
            project.run("baseline", "step", name, "--status", "skipped", "--reason",
                        "walk test", "--today", TODAY)
    project.run("baseline", "finish", "--today", TODAY)
    found = path(project)
    assert found["current"] == "action_plan" and "actionplan propose" in found["next"]

    project.run("actionplan", "propose", "--today", TODAY)
    item = add_item_without_family(project)
    project.run("actionplan", "accept", "--all", "--owner-said", "yes, fix it", "--today", TODAY)
    assert path(project)["current"] == "fixes"
    for other in project.json("actionplan", "list")["items"]:
        if other["id"] != item:
            project.run("actionplan", "set", other["id"], "--state", "dropped", "--reason",
                        "walk test", "--today", TODAY)
    for state_name in ("in_progress", "shipped", "verified"):
        project.run("actionplan", "set", item, "--state", state_name, "--today", TODAY)
    assert path(project)["current"] == "strategy"

    strategy_in_template(project)
    assert path(project)["current"] == "routine"

    with project.path(CONTRACT).open("a", encoding="utf-8") as handle:
        handle.write('\n[schedule]\nrunner = "desktop"\ncron = "0 9 * * *"\n')
    assert path(project)["current"] == "routine"  # declared, and nothing has run
    project.run("daily", "start", "--today", TODAY)
    project.run("daily", "check", "--today", TODAY, "--base", "http://127.0.0.1:9",
                "--updates-file", str(PLUGIN_ROOT / "tests/data/collectors_search_status.json"),
                code=(0, 1))
    project.run("daily", "record", "--today", TODAY)
    found = path(project)
    assert found["operating"], found


def add_item_without_family(project: Project) -> str:
    return project.json("actionplan", "add", "--kind", "code", "--title", "Fix robots",
                        "--today", TODAY)["id"]


def strategy_in_template(project: Project) -> None:
    """What the strategy workflow does: fill the section of the template, then mark it."""
    project.edit(PLAN, "Written by the strategy workflow.", "Guides first: they convert.")
    project.run("ops", "mark-strategy", "--today", TODAY)
