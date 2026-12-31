"""The baseline: steps, findings register, identity across runs, and the three fixtures."""

from __future__ import annotations

import contextlib
import io
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import local_server
from creo_seo import baseline, cli, minischema, runstore
from creo_seo import contract as contract_module

FIXTURES = ("programmatic-recovery", "content-locales", "prelaunch")
HOSTS = {"programmatic-recovery": "https://www.example.com",
         "content-locales": "https://www.example.org",
         "prelaunch": "https://www.example.test"}
FAMILIES = {"programmatic-recovery": ["parts", "categories", "brands", "guides"],
            "content-locales": ["articles", "home"],
            "prelaunch": ["plants", "tools", "home"]}
FIRST, LATER = "2027-01-04", "2027-05-10"


@pytest.fixture(autouse=True)
def engine_home(monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "engine-home"))
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    # The fixtures lack later-level ports; test_readiness covers what the contract lacks.
    monkeypatch.setattr(baseline, "contract_findings", lambda resolved: [])


class Project:
    def __init__(self, root: Path):
        self.root = root
        self.out = ""

    def run(self, *args: str, code=0) -> str:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(["--cwd", str(self.root), *args])
        text = out.getvalue() + err.getvalue()
        wanted = code if isinstance(code, tuple) else (code,)
        assert got in wanted, f"{' '.join(args)} -> {got}\n{text}"
        assert "Traceback" not in text, text
        self.out = out.getvalue()
        return text

    def json(self, *args: str, code=0) -> dict:
        self.run("--json", *args, code=code)
        return json.loads(self.out)

    def write(self, name: str, content) -> str:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content),
                        encoding="utf-8")
        return str(path)

    @property
    def contract(self):
        return contract_module.load(self.root / ".creo" / "seo.toml")[0]

    def register(self, day: str) -> dict:
        return runstore.load_json(self.contract, day, "lists/findings.json")


@pytest.fixture
def make(copy_fixture):
    return lambda name: Project(copy_fixture(name))


def record(capability: str, day: str, signed_in: bool = True) -> dict:
    end = date.fromisoformat(day) - timedelta(days=3)
    console = "bing-webmaster" if capability.startswith("bing") else "google-search-console"
    return {"capability": capability, "console": console, "report": "Performance",
            "property": "sample", "filters": "none",
            "date_range": {"from": str(end - timedelta(days=6)), "to": str(end)},
            "timezone": "unknown", "retrieved_at": f"{day}T08:00:00Z", "data_through": str(end),
            "method": "page text", "rows_seen": 0, "rows_reported": None, "truncated": False,
            "not_read": [], "state": "measured", "status": "ok", "signed_in": signed_in,
            "totals": {"clicks": 40, "impressions": 900}, "rows": [], "second_reading": None}


def script_steps(project: Project, name: str, day: str, base: str) -> None:
    project.run("migrate", "harness", "--save", "--today", day)
    project.run("site", "verify", "--base", base, code=(0, 1))
    project.run("site", "crawl", "--base", base, "--ignore-robots", "--save", "--today", day,
                code=(0, 1))
    project.run("families", "counts", "--base", base, "--today", day, code=(0, 1))
    for family in FAMILIES[name]:
        project.run("audit", "run", "--family", family, "--base", base, "--today", day,
                    code=(0, 1))
    project.run("audit", "run", "--merge", "--today", day, code=(0, 1))
    project.run("geo", "access", "--base", base, "--today", day, code=(0, 1))
    project.run("geo", "integrity", "--base", base, "--today", day, code=(0, 1))
    project.run("geo", "listings", "--today", day, code=(0, 1, 3))
    project.run("analyze", "loss", "--today", day, code=(0, 3))
    project.run("analyze", "exposure", "--today", day, code=(0, 3))


def browser_readings(project: Project, day: str, signed_in: bool = True) -> None:
    for capability in ("search_performance", "bing_performance"):
        source = project.contract.source(capability)
        if source and source.get("access") in ("browser", "mcp", "csv"):
            path = project.write(f"records/{day}.{capability}.json",
                                 record(capability, day, signed_in))
            project.run("data", "ingest", capability, "--file", path, "--today", day,
                        code=(0, 3))


def settle(project: Project, day: str) -> None:
    """Close every pending step: done where it has output, else skipped."""
    project.run("baseline", "step", "codebase", "--status", "done", "--today", day)
    steps = project.json("baseline", "status", "--today", day)["steps"]
    for name, entry in steps.items():
        if entry["status"] != "pending":
            continue
        usable, _ = baseline.outputs(project.contract, day, baseline.BY_NAME[name])
        args = ["--status", "done"] if usable else ["--status", "skipped", "--reason", "not run"]
        project.run("baseline", "step", name, *args, "--today", day)


@pytest.mark.parametrize("name", FIXTURES)
def test_two_baselines_on_every_fixture(make, name):
    project = make(name)
    robots = project.root / "site" / "robots.txt"
    with local_server(project.root / "site") as base:
        toml = project.root / ".creo" / "seo.toml"
        toml.write_text(re.sub(r'local_url = ".*"', f'local_url = "{base}"',
                               toml.read_text()), encoding="utf-8")
        printed = project.run("baseline", "start", "--today", FIRST)
        assert "harness: pending" in printed and "audit run" in printed
        script_steps(project, name, FIRST, base)
        browser_readings(project, FIRST)
        project.run("baseline", "add-finding", "--step", "codebase", "--kind", "code",
                    "--level", "warn", "--message", "The sitemap builder lists drafts.",
                    "--evidence", "scripts/build.py:12", "--today", FIRST)
        project.run("baseline", "add-finding", "--step", "codebase", "--kind", "tracking",
                    "--level", "fail", "--message", "No event on sign-up.",
                    "--evidence", "src/signup.ts:40", "--today", FIRST)
        project.run("baseline", "finish", "--today", FIRST, code=1)  # steps are pending
        settle(project, FIRST)
        project.run("baseline", "collect", "--today", FIRST)
        first = project.register(FIRST)
        schema = minischema.load_schema("findings-register")
        assert not minischema.errors(minischema.validate(first, schema))
        assert first["previous"] is None and not first["resolved"]
        assert {f["status"] for f in first["findings"]} == {"new"}
        ids = [f["id"] for f in first["findings"]]
        assert len(ids) == len(set(ids))
        assert sum(first["counts"]["by_kind"].values()) == len(ids)
        assert all(f["state"] in ("measured", "sampled", "estimated") for f in first["findings"])
        project.run("baseline", "finish", "--today", FIRST)
        project.run("baseline", "step", "site", "--status", "skipped", "--reason", "x",
                    "--today", FIRST, code=1)

        # Months later: the codebase finding about sign-up is fixed, the other stays,
        # and line numbers have moved.
        project.run("baseline", "start", "--today", LATER)
        script_steps(project, name, LATER, base)
        browser_readings(project, LATER)
        project.run("baseline", "add-finding", "--step", "codebase", "--kind", "code",
                    "--level", "warn", "--message", "Drafts are still in the sitemap builder.",
                    "--evidence", "scripts/build.py:31", "--today", LATER)
        settle(project, LATER)
        project.run("baseline", "finish", "--today", LATER)
    assert robots.is_file()
    second = project.register(LATER)
    assert second["previous"] == FIRST
    gone = [f["id"] for f in first["findings"] if "signup.ts" in f["evidence"]]
    assert set(gone) <= set(second["resolved"])
    kept = {f["id"]: f for f in second["findings"] if "build.py" in f["evidence"]}
    assert [f["status"] for f in kept.values()] == ["persisting"]
    # The same site read again: what the scripts found keeps its id.
    before = {f["id"] for f in first["findings"] if f["source"].startswith(("checks", "lists/h"))}
    after = {f["id"]: f["status"] for f in second["findings"]}
    assert before and all(after.get(i) == "persisting" for i in before), \
        before - set(after)


def test_undeclared_steps_start_as_not_read_and_start_keeps_answers(make):
    project = make("prelaunch")
    state = project.json("baseline", "start", "--today", FIRST, "--unattended")
    assert state["unattended"] is True
    assert state["steps"]["edge"]["status"] == "not_read"
    assert state["steps"]["edge"]["declared"] is False
    assert "edge_config" in state["steps"]["edge"]["reason"]
    project.run("baseline", "step", "site", "--status", "skipped", "--today", FIRST, code=2)
    project.run("baseline", "step", "site", "--status", "done", "--today", FIRST, code=1)
    project.run("baseline", "step", "site", "--status", "skipped", "--reason", "no server",
                "--today", FIRST)
    again = project.json("baseline", "start", "--today", FIRST)
    assert again["steps"]["site"]["reason"] == "no server" and again["unattended"] is True


def test_commands_need_a_start_and_later_days_find_the_open_baseline(make):
    project = make("content-locales")
    project.run("baseline", "status", "--today", FIRST, code=2)
    project.run("baseline", "start", "--today", "2020-01-06")
    assert "run of 2020-01-06" in project.run("baseline", "status")


def test_add_finding_rules(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    add = ["baseline", "add-finding", "--step", "codebase", "--kind", "code", "--level", "warn",
           "--today", FIRST]
    project.run(*add, "--message", "m", "--evidence", "I saw it", code=2)
    project.run(*add, "--message", "m", "--evidence", "a.py:1", "--family", "nope", code=2)
    project.run(*add, "--message", "m", "--evidence", "a.py:1", "--catalog", "ZZZ-99", code=2)
    project.run(*add, "--message", "one", "--evidence", "a.py:1")
    project.run(*add, "--message", "one", "--evidence", "a.py:2")  # the same finding again
    assert "--id" in project.run(*add, "--message", "two", "--evidence", "a.py:3", code=1)
    project.run(*add, "--message", "two", "--evidence", "a.py:3", "--id", "second")
    assert len(project.json("baseline", "collect", "--today", FIRST)["findings"]) == 2


def finding(**more) -> dict:
    return {"id": "x:1", "catalog_id": "IDX-02", "level": "warn", "family": "parts",
            "state": "measured", "evidence": "https://www.example.com/parts/a/",
            "message": "3 pages disagree", **more}


def checks(project: Project, day: str, name: str, rows: list, **more) -> None:
    runstore.save_json(project.contract, day, f"checks/{name}.json",
                       {"findings": rows, **more})


def test_one_finding_in_two_files_counts_once_and_unread_ones_are_not_findings(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    checks(project, FIRST, "audit.parts", [finding()], family="parts", checks_run=["x"])
    checks(project, FIRST, "audit", [finding(id="x:2", level="fail",
                                             message="4 pages disagree")],
           merged=["checks/audit.parts.json"], checks_run=["x"])
    checks(project, FIRST, "geo-access", [finding(state="not_read", catalog_id=None)])
    checks(project, FIRST, "gate", [finding(message="not a site finding")])
    found = project.json("baseline", "collect", "--today", FIRST)
    assert [f["level"] for f in found["findings"]] == ["fail"]
    assert found["findings"][0]["kind"] == "code"


def test_a_step_that_was_not_read_resolves_nothing(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    checks(project, FIRST, "audit", [finding()], family=None, checks_run=["x"])
    settle(project, FIRST)
    project.run("baseline", "finish", "--today", FIRST)
    old = project.register(FIRST)["findings"][0]["id"]
    project.run("baseline", "start", "--today", LATER)
    settle(project, LATER)
    skipped = project.json("baseline", "collect", "--today", LATER)
    assert skipped["resolved"] == [] and [f["id"] for f in skipped["unverified"]] == [old]
    checks(project, LATER, "audit.guides", [], family="guides", checks_run=["x"])
    project.run("baseline", "step", "families", "--status", "done", "--today", LATER)
    other = project.json("baseline", "collect", "--today", LATER)
    assert other["resolved"] == []  # another family was audited
    checks(project, LATER, "audit.parts", [], family="parts", checks_run=["x"])
    assert project.json("baseline", "collect", "--today", LATER)["resolved"] == [old]


def test_a_failed_reading_becomes_the_step_status(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    browser_readings(project, FIRST, signed_in=False)
    project.run("baseline", "step", "search_google", "--status", "done", "--today", FIRST, code=1)
    found = project.json("baseline", "collect", "--today", FIRST)
    assert found["steps"]["search_google"]["status"] == "not_read"
    assert "signed out" in found["steps"]["search_google"]["reason"]
    assert found["findings"] == []
    browser_readings(project, FIRST)
    project.run("baseline", "step", "search_google", "--status", "done", "--today", FIRST)


@pytest.mark.parametrize("catalog_id, check, step, kind", [
    ("CRW-01", "x", "families", "edge"), ("IDX-02", "x", "edge", "code"),
    ("EDG-01", "x", "families", "edge"), (None, "edge", "families", "edge"),
    (None, "access.no_training_decision", "geo_access", "code"),
    ("GEO-05", "access", "geo_access", "decision"), (None, "zzz", "tracking", "tracking")])
def test_kind_lookup_order(catalog_id, check, step, kind):
    assert baseline.kind_of(baseline.kinds_table(), catalog_id, check, step) == kind


def test_evidence_key_ignores_lines_dates_and_local_ports():
    key = baseline.evidence_key
    assert key("src/a.ts:12 builds it") == key("in src/a.ts:90")
    assert key("docs/seo/runs/2027-01-04/readings/links.json") == \
        key("docs/seo/runs/2027-05-10/readings/links.json")
    assert key("http://127.0.0.1:1111/a/") == key("http://127.0.0.1:2222/a/")
    assert key("https://www.example.com/a/") != key("https://www.example.com/b/")


def test_an_edge_check_without_a_reading_does_not_make_the_step_done(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    checks(project, FIRST, "edge", [finding(id="edge:1", catalog_id=None, state="not_read",
                                            level="info", message="no reading")])
    project.run("baseline", "step", "edge", "--status", "done", "--today", FIRST, code=1)
    found = project.json("baseline", "collect", "--today", FIRST)
    assert found["steps"]["edge"]["status"] == "not_read" and not found["findings"]
    checks(project, FIRST, "edge", [finding(id="edge:2", catalog_id="EDG-02", level="fail")])
    project.run("baseline", "step", "edge", "--status", "done", "--today", FIRST)
    row = project.json("baseline", "collect", "--today", FIRST)["findings"][0]
    assert (row["step"], row["kind"]) == ("edge", "edge")


def test_saved_site_commands_are_outputs_of_step_site(make):
    project = make("programmatic-recovery")
    robots = project.root / "site" / "robots.txt"
    with robots.open("a") as handle:
        handle.write("\nUser-agent: GPTBot\nDisallow: /search\n")
    (project.root / "site" / "sitemap-parts-1.xml").unlink()
    with local_server(project.root / "site") as base:
        toml = project.root / ".creo" / "seo.toml"
        toml.write_text(re.sub(r'local_url = ".*"', f'local_url = "{base}"',
                               toml.read_text()), encoding="utf-8")
        printed = project.run("baseline", "start", "--today", FIRST)
        for name in ("verify", "robots", "sitemaps"):
            assert f"site {name} --save --today {FIRST}" in printed
        project.run("baseline", "step", "site", "--status", "done", "--today", FIRST, code=1)
        project.run("site", "verify", "--base", base, "--save", "--today", FIRST, code=1)
        project.run("site", "robots", "--url", base, "--save", "--today", FIRST, code=(0, 1))
        project.run("site", "sitemaps", "--url", base, "--save", "--today", FIRST, code=1)
    project.run("baseline", "step", "site", "--status", "done", "--today", FIRST)
    project.run("baseline", "collect", "--today", FIRST)
    register = project.register(FIRST)
    assert set(register["steps"]["site"]["files"]) == {
        f"checks/site-{n}.json" for n in ("verify", "robots", "sitemaps")}
    found = [f for f in register["findings"] if f["step"] == "site"]
    assert {"site-verify", "site-sitemaps"} <= {f["check"] for f in found}
    table = baseline.kinds_table()
    assert {"CRW-03", "IDX-05"} <= {f["catalog_id"] for f in found}
    for row in found:
        assert row["kind"] == baseline.kind_of(table, row["catalog_id"], row["check"], "site")


def test_an_unanswered_site_command_does_not_finish_the_step(make):
    project = make("programmatic-recovery")
    project.run("baseline", "start", "--today", FIRST)
    with local_server(project.root / "site") as base:
        pass  # closed again: nothing answers on this port
    project.run("site", "robots", "--url", base, "--save", "--today", FIRST, code=1)
    project.run("baseline", "step", "site", "--status", "done", "--today", FIRST, code=1)


def test_the_edge_step_runs_only_the_edge_check():
    printed = baseline.commands("edge", FIRST)
    assert f"audit run --checks edge --today {FIRST}" in printed
    assert "audit run --today" not in printed


def test_one_problem_is_one_row_and_a_second_collect_proposes_nothing(make):
    project = make("programmatic-recovery")
    (project.root / "docs/seo/ledgers/action-items.jsonl").unlink(missing_ok=True)
    project.run("baseline", "start", "--today", FIRST)
    text = {"catalog_id": None, "family": None, "level": "warn"}
    checks(project, FIRST, "site-verify",
           [finding(id="site-verify:1", evidence="https://www.example.com/",
                    message="1 URLs match no family pattern", **text)])
    checks(project, FIRST, "audit", [finding(id="sitemaps:1", evidence="https://www.example.com/",
                                             message="1 URLs match no family pattern", **text)],
           checks_run=["sitemaps"])
    # no family comes from the evidence URL of a family page
    checks(project, FIRST, "crawl", [finding(), finding(id="x:2", evidence="https://www.example.com/parts/b/",
                                                        message="another text")])
    first = project.json("baseline", "collect", "--today", FIRST)["findings"]
    assert sorted(len(f.get("sources", [1])) for f in first) == [2, 2]
    assert not minischema.errors(minischema.validate(
        project.register(FIRST), minischema.load_schema("findings-register")))
    assert len(project.json("actionplan", "propose", "--today", FIRST)["added"]) == 2
    again = project.json("baseline", "collect", "--today", FIRST)["findings"]
    assert [f["id"] for f in again] == [f["id"] for f in first]
    assert project.json("actionplan", "propose", "--today", FIRST)["added"] == []
