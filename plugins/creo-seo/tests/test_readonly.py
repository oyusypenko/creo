"""The read-only start: refused while the action plan is not confirmed, nothing else changes."""

from __future__ import annotations

import json
import shutil

import pytest

from conftest import PLUGIN_ROOT
from creo_seo import readonly
from test_e2e_workflows import Project, make, only_local  # noqa: F401 - fixtures
from test_path import TODAY, add_item, baseline, finding, path

FIXTURE = "programmatic-recovery"
CONTRACT = ".creo/seo.toml"
SITEMAP = "https://www.example.com/sitemap.xml"
REASON = ("read-only start: until the action plan is confirmed (stage 4 of the path) the engine "
          "reads and prepares; nothing on the site, in a console or at the edge is changed.")
LIFT = "set policy.read_only_until_plan = false in the contract"
LINE = "Read-only start: on until stage 4 is done"
ACTIONS = "docs/seo/ledgers/console-actions.jsonl"
CHANGES = "docs/seo/ledgers/changes.jsonl"
WHEN = ("--today", TODAY)
YES = ("--owner-said", "yes, do it now")


@pytest.fixture(autouse=True)
def test_clock(monkeypatch):
    monkeypatch.setenv("CREO_SEO_TEST_CLOCK", "1")


@pytest.fixture
def started(make):
    project = make(FIXTURE)
    project.edit(CONTRACT, 'paid_api = "ask"', 'paid_api = "ask"\nread_only_until_plan = true')
    return project


def refused(project: Project, *args: str) -> str:
    before = [project.path(p).read_bytes() for p in (ACTIONS, CHANGES)]
    said = project.run(*args, code=1)
    assert [project.path(p).read_bytes() for p in (ACTIONS, CHANGES)] == before, args
    return said


REFUSED = [
    ("changes", "open", "--family", "guides", "--statement", "s", "--metric", "google_clicks_7d",
     "--direction", "up", "--baseline", "1", *WHEN),
    ("changes", "open", "--class", "fix", "--statement", "s", "--check", "c", "--item", "AP-1",
     *WHEN),
    ("changes", "gate", *WHEN),
    ("changes", "gate", "--class", "fix", *WHEN),
    ("weekly", "gate", *WHEN),
    ("console", "preview", "console.sitemap.submit", "--target", SITEMAP, *WHEN),
    ("console", "do", "console.sitemap.submit", "--target", SITEMAP, *WHEN, *YES),
    ("console", "record", "console.sitemap.submit", "--target", SITEMAP, "--result", "ok",
     *WHEN, *YES),
    ("indexnow", "ping", "--url", "https://www.example.com/", *WHEN, *YES),
    ("approvals", "check", "console.sitemap.submit", "--target", SITEMAP, *WHEN),
    ("approvals", "record", "console.sitemap.submit", "--target", SITEMAP, "--result", "ok",
     *WHEN),
    ("approvals", "record", "indexnow.ping", "--target", SITEMAP, "--result", "ok", *WHEN),
]


@pytest.mark.parametrize("command", REFUSED, ids=lambda c: " ".join(c[:3]))
def test_refused_while_on(started, command):
    said = refused(started, *command)
    assert REASON in said and LIFT in said
    assert "Now: stage 3, Audit everything once" in said


def test_reading_keeps_working(started):
    project = started
    project.run("doctor")
    project.run("ops", "due", *WHEN)
    project.run("ops", "status", *WHEN)
    project.run("actionplan", "list")
    project.run("migrate", "harness")
    project.run("approvals", "check", "panel.run", "--target", "panel", *WHEN)
    project.run("actionplan", "add", "--kind", "code", "--title", "t", *WHEN)
    project.run("actionplan", "render", *WHEN)
    project.run("baseline", "start", *WHEN)


def test_accept_needs_a_finished_baseline(started):
    project = started
    item = add_item(project)
    command = ("actionplan", "accept", item, *YES, *WHEN)
    assert "accept after the baseline is finished" in project.run(*command, code=1)
    # `actionplan set` sends the owner to accept, whatever the start
    project.run("actionplan", "set", item, "--state", "accepted", *WHEN, code=4)
    baseline(project)
    project.run("actionplan", "accept", item, *YES, *WHEN)


def test_it_ends_with_stage_4_and_does_not_come_back(started):
    project = started
    baseline(project, "2026-12-20", findings=(finding("f-one"),))  # doctor reads today
    assert "stage 4, Confirm the action plan" in refused(
        project, "approvals", "check", "console.sitemap.submit", "--target", SITEMAP,
        *WHEN)
    project.run("actionplan", "propose", *WHEN)
    project.run("actionplan", "accept", "--all", *YES, *WHEN)
    check = ("approvals", "check", "console.sitemap.submit", "--target", SITEMAP, *WHEN)
    project.run(*check)
    assert not path(project)["read_only"]
    assert "off: stage 4 is done" in project.run("doctor")
    baseline(project, "2027-01-05", findings=(finding("f-two"),))
    project.run("actionplan", "propose", "--today", "2027-01-05")
    assert path(project, "2027-01-05")["current"] == "action_plan"
    project.run("approvals", "check", "console.sitemap.submit", "--target", SITEMAP,
                "--today", "2027-01-05")


def test_without_the_key_or_with_false_nothing_is_refused(make):
    project = make(FIXTURE)
    check = ("approvals", "check", "console.sitemap.submit", "--target", SITEMAP, *WHEN)
    project.run(*check)
    assert "not set: this contract predates it" in project.run("doctor")
    assert project.json("resolve")["effective"]["policy"]["read_only_until_plan"] is False
    project.edit(CONTRACT, 'paid_api = "ask"', 'paid_api = "ask"\nread_only_until_plan = false')
    project.run(*check)
    assert LINE not in project.run("ops", "path", *WHEN)


def test_the_reports_say_it(started):
    project = started
    text = project.run("ops", "path", *WHEN)
    assert text.splitlines()[1] == LINE
    assert "daily job" not in text.split("You are here")[1]
    assert path(project)["read_only"] is True
    assert "on: nothing outside the repository may change" in project.run("doctor")
    project.write("docs/seo/approvals.toml", "# none yet\n")
    checks = {c["id"]: c for c in project.json("doctor")["checks"]}
    assert checks["roles.approvals"]["status"] == "info"
    assert checks["roles.approvals"]["message"].endswith(
        "approvals are recorded after the action plan is confirmed")
    project.run("ops", "render", *WHEN)
    assert "nothing outside the repository may change yet" in project.path(
        "docs/seo/PLAN.md").read_text()
    for group, state_file in (("baseline", "baseline.json"), ("weekly", "plan.json"),
                              ("daily", "daily.json")):
        assert LINE in project.run(group, "start", *WHEN), group
        state = json.loads(project.path(f"docs/seo/runs/{TODAY}/{state_file}").read_text())
        assert state["read_only_start"] == LINE, group
    assert state["run_date"] == TODAY
    plan = json.loads(project.path(f"docs/seo/runs/{TODAY}/plan.json").read_text())
    assert plan["run_state"] == "measure_only"


def test_the_next_sentences_name_no_approval_or_outside_action(started):
    project = started
    words = ("approv", "console", "indexnow", "resubmit", "sitemap", "ping", "edge dashboard")
    seen = []
    for step in (lambda: None,
                 lambda: project.write("docs/seo/rules.md", "# Local rules\n"),
                 lambda: project.path("docs/seo/facts.md").unlink()):
        step()
        found = path(project)
        seen.append(found["current"])
        assert not [w for w in words if w in found["next"].lower()], found["next"]
    assert seen == ["baseline", "prepare", "connect"]


def test_from_setup_to_the_first_allowed_console_preview(tmp_path, monkeypatch):
    project = Project(tmp_path / "new-site")
    project.root.mkdir()
    monkeypatch.chdir(project.root)
    answers = project.write("../answers.json", {
        "name": "example", "url": "https://www.example.com", "hosts": ["www.example.com"],
        "stage": "launch", "search_access": "browser",
        "search_property": "sc-domain:example.com"})
    project.run("setup", "write", "--answers", answers, ".")
    assert "read_only_until_plan = true" in project.path(CONTRACT).read_text()
    for name in ("rules.md", "facts.md"):
        shutil.copy(PLUGIN_ROOT / "fixtures" / FIXTURE / "docs/seo" / name,
                    project.path(f"docs/seo/{name}"))
    preview = ("console", "preview", "console.bing.recheck", "--target", "a recommendation", *WHEN)
    assert REASON in project.run(*preview, code=1)

    project.run("baseline", "start", *WHEN)
    state = json.loads(project.path(f"docs/seo/runs/{TODAY}/baseline.json").read_text())
    for name, entry in state["steps"].items():
        if entry["status"] == "pending":
            project.run("baseline", "step", name, "--status", "skipped", "--reason", "walk test",
                        *WHEN)
    project.run("baseline", "finish", *WHEN)
    project.run("actionplan", "propose", *WHEN)
    assert REASON in project.run(*preview, code=1)
    project.run("actionplan", "accept", "--all", "--owner-said", "yes, fix it", *WHEN)
    out = project.run(*preview, code=4)  # now only the approval is missing
    assert REASON not in out and "needs the owner's approval" in out


def test_setup_adopt_writes_the_key():
    from creo_seo import setup_adopt

    site = {"name": "example", "url": "https://www.example.com", "hosts": ["www.example.com"],
            "stage": "prelaunch", "locales": ["en"], "default_locale": "en",
            "base_branch": "main"}
    assert "read_only_until_plan = true" in setup_adopt.render_adopted(
        site, {}, [], [], [], "browser")


def test_only_console_and_indexnow_actions_change_something():
    from creo_seo import approvals

    assert [a for a in approvals.ACTIONS if not a.startswith(readonly.CHANGING)] == [
        "panel.run", "paid.api_call"]
