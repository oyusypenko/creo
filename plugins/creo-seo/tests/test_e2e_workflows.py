"""The script sequence of every workflow, as the skills give it, on every fixture.

No model and no live host. Commands run in process. Site commands get ``--base``
with a local server; console preconditions, which have no ``--base``, get a
patched fetch; a socket guard fails any test that asks for a host that is not
local. ``data pull algorithm_updates`` is only given a local feed file.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pytest

from conftest import PLUGIN_ROOT, local_server
from creo_seo import cli, live
from creo_seo import fetch as fetching
from creo_seo.fetch import Response

FIXTURES = ("programmatic-recovery", "content-locales", "prelaunch")
HOSTS = {"programmatic-recovery": "https://www.example.com",
         "content-locales": "https://www.example.org",
         "prelaunch": "https://www.example.test"}
FAMILIES = {"programmatic-recovery": ["parts", "categories", "brands", "guides"],
            "content-locales": ["articles", "home"],
            "prelaunch": ["plants", "tools", "home"]}
FIRST, SECOND, THIRD = "2027-01-04", "2027-01-11", "2027-02-10"
LOCAL = {"127.0.0.1", "localhost", "::1"}


@pytest.fixture(autouse=True)
def only_local(monkeypatch, tmp_path):
    """Refuse and remember every connection to a host that is not this machine."""
    asked: list[str] = []
    resolve, connect = socket.getaddrinfo, socket.socket.connect

    def refuse(host):
        asked.append(str(host))
        raise OSError(f"test guard: {host} is not local")

    def guarded_resolve(host, *args, **kwargs):
        if host not in LOCAL:
            refuse(host)
        return resolve(host, *args, **kwargs)

    def guarded_connect(sock, address):
        if isinstance(address, tuple) and address[0] not in LOCAL:
            refuse(address[0])
        return connect(sock, address)

    monkeypatch.setattr(socket, "getaddrinfo", guarded_resolve)
    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "engine-home"))
    for name in ("CREO_SEO_UNATTENDED", "GSC_KEY_FILE", "BING_WEBMASTER_KEY_FILE",
                 "GROWTH_STATS_TOKEN", "CREO_SEO_CREDENTIALS_FILE"):
        monkeypatch.delenv(name, raising=False)
    yield
    assert asked == [], f"a command asked for a live host: {sorted(set(asked))}"


class Project:
    def __init__(self, root: Path):
        self.root = root

    def run(self, *args: str, code=0) -> str:
        """One command from the project folder; ``code`` may be a tuple or None."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(["--cwd", str(self.root), *args])
        text = out.getvalue() + err.getvalue()
        if code is not None:
            wanted = code if isinstance(code, tuple) else (code,)
            assert got in wanted, f"{' '.join(args)} -> {got}\n{text}"
        assert "Traceback" not in text, text
        self.code, self.out = got, out.getvalue()
        return text

    def json(self, *args: str, code=0) -> dict:
        self.run("--json", *args, code=code)
        return json.loads(self.out)

    def path(self, name: str) -> Path:
        return self.root / name

    def lines(self, name: str) -> list[str]:
        return self.path(name).read_text(encoding="utf-8").splitlines()

    def edit(self, name: str, old: str, new: str) -> None:
        text = self.path(name).read_text(encoding="utf-8")
        assert old in text, f"{name}: {old!r} is not there"
        self.path(name).write_text(text.replace(old, new, 1), encoding="utf-8")

    def write(self, name: str, content) -> str:
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content if isinstance(content, str) else json.dumps(content),
                        encoding="utf-8")
        return str(path)

    def snapshot(self) -> dict[str, bytes]:
        return {str(p.relative_to(self.root)): p.read_bytes()
                for p in sorted(self.root.rglob("*"))
                if p.is_file() and "__pycache__" not in p.parts}


@pytest.fixture
def make(copy_fixture, monkeypatch):
    def build(name: str) -> Project:
        project = Project(copy_fixture(name))
        monkeypatch.chdir(project.root)
        return project
    return build


@contextlib.contextmanager
def served(project: Project):
    """Serve the fixture site and make it the contract's local_url."""
    with local_server(project.path("site")) as base:
        toml = project.path(".creo/seo.toml")
        text = toml.read_text(encoding="utf-8")
        toml.write_text(re.sub(r'local_url = ".*"', f'local_url = "{base}"', text),
                        encoding="utf-8")
        yield base


def record(capability: str, day: str, totals: dict, rows=(), **more) -> dict:
    """A synthetic browser-read record with a full week ending three days before ``day``."""
    end = date.fromisoformat(day) - timedelta(days=3)
    console = "bing-webmaster" if capability.startswith("bing") else "google-search-console"
    return {"capability": capability, "console": console, "report": "Performance",
            "property": "sample", "filters": "none",
            "date_range": {"from": str(end - timedelta(days=6)), "to": str(end)},
            "timezone": "unknown", "retrieved_at": f"{day}T08:00:00Z", "data_through": str(end),
            "method": "page text", "rows_seen": len(rows), "rows_reported": None,
            "truncated": False, "not_read": [], "state": "measured", "status": "ok",
            "signed_in": True, "totals": totals, "rows": list(rows), "second_reading": None,
            **more}


def ingest(project: Project, day: str, capability: str, totals: dict, rows=(), variant=None,
           **more) -> None:
    name = f"records/{day}.{capability}{'.' + variant if variant else ''}.json"
    args = ["data", "ingest", capability, "--file",
            project.write(name, record(capability, day, totals, rows, **more)), "--today", day]
    project.run(*args, *(["--variant", variant] if variant else []))


def console_readings(project: Project, day: str, clicks: int) -> None:
    ingest(project, day, "search_performance", {"clicks": clicks, "impressions": 2640})
    ingest(project, day, "index_totals",
           {"indexed": 780, "manual_actions": 0, "security_issues": 0},
           explicit_none=["manual_actions", "security_issues"])
    ingest(project, day, "bing_performance", {"clicks": 14, "impressions": 250, "indexed": 640})


@pytest.fixture
def status_feed(monkeypatch):
    """The ranking status feed, from a local file: ``data pull`` has no file route for it."""
    body = (Path(__file__).parent / "data" / "collectors_search_status.json").read_bytes()

    def fetch(url, policy, **kwargs):
        return Response(url, url, 200, {"content-type": "application/json"}, body, [], 0.0)

    monkeypatch.setattr(fetching, "fetch", fetch)  # search_status imports it late


# -- every fixture -----------------------------------------------------------

@pytest.mark.parametrize("name", FIXTURES)
def test_doctor_workflow(make, name):
    project = make(name)
    project.run("resolve")
    before = project.snapshot()
    project.run("doctor")
    project.run("doctor", "--probe")
    project.run("changes", "due", code=(0, 1))
    project.run("approvals", "list")
    project.run("migrate", "status")
    assert project.snapshot() == before  # read only


@pytest.mark.parametrize("name", FIXTURES)
def test_setup_workflow_adopts_without_moving_files(make, name):
    project = make(name)
    shutil.rmtree(project.path(".creo"))
    before = project.snapshot()
    project.run("setup", "detect", ".")
    proposal = project.run("setup", "adopt", ".")
    assert "docs/seo" in proposal
    project.run("migrate", "status", code=(0, 2))
    assert project.snapshot() == before  # nothing before the person confirms
    project.run("setup", "adopt", ".", "--write", "--create-missing", "--stage", "growth",
                "--url", HOSTS[name], "--name", "sample", "--base-branch", "main")
    after = project.snapshot()
    assert set(before) <= set(after)  # no file moved or removed
    assert [f for f in before if before[f] != after[f]] == []
    assert ".creo/seo.toml" in after
    project.run("resolve")
    project.run("setup", "schedule-template", "--runner", "desktop")
    project.run("setup", "schedule-template", "--runner", "actions")
    project.run("doctor", code=(0, 1))  # adapters are listed by hand afterwards
    project.run("stats", "check", code=(0, 1, 3))


def test_setup_workflow_fresh_project(tmp_path, monkeypatch):
    project = Project(tmp_path / "new-site")
    project.root.mkdir()
    monkeypatch.chdir(project.root)
    project.run("setup", "detect", ".")
    answers = project.write("../answers.json", {
        "name": "example", "url": "https://www.example.com", "hosts": ["www.example.com"],
        "stage": "launch", "locales": ["en"], "modules": [], "base_branch": "main",
        "release_branch": "main", "integrate": "pr", "docs_folder": "docs/seo",
        "search_access": "browser", "search_property": "sc-domain:example.com",
        "families": [{"id": "records", "kind": "record", "pattern": "^/records/[^/]+$",
                      "sitemap": "/sitemap.xml"}]})
    project.run("setup", "write", "--answers", answers, ".")
    assert project.path(".creo/seo.toml").is_file()
    project.run("resolve")
    project.run("doctor")
    project.run("setup", "write", "--answers", answers, ".", code=1)  # never overwrites


def test_workflows_without_a_contract_stop(tmp_path, monkeypatch):
    project = Project(tmp_path)
    monkeypatch.chdir(tmp_path)
    for args in (["resolve"], ["doctor"], ["weekly", "start"], ["audit", "run"],
                 ["console", "actions"], ["content", "facts"]):
        project.run(*args, code=2)
    assert project.snapshot() == {}


@pytest.mark.parametrize("name", FIXTURES)
def test_audit_workflow(make, name):
    project, url = make(name), HOSTS[name]
    pages = {"programmatic-recovery": f"{url}/parts/bolt-m6/",
             "content-locales": f"{url}/articles/packing-light/",
             "prelaunch": f"{url}/plants/basil/"}
    with served(project) as base:
        project.run("families", "list")
        project.run("catalog", "applicable")
        project.run("site", "verify", "--base", base, code=(0, 1))
        project.run("site", "robots", "--url", base, code=(0, 1))
        project.run("site", "sitemaps", "--url", base, code=(0, 1))
        project.run("families", "counts", "--base", base, code=(0, 1))
        project.run("site", "crawl", "--base", base, "--ignore-robots", "--save", code=(0, 1))
        project.run("families", "policy", "--base", base,
                    code=(3,) if name == "content-locales" else (0, 1))
        for family in FAMILIES[name]:
            project.run("audit", "run", "--family", family, "--base", base, code=(0, 1))
        project.run("audit", "run", "--merge", code=(0, 1))
        checks = list(project.root.glob("docs/seo/runs/*/checks"))
        assert len(checks) == 1
        for family in FAMILIES[name]:
            assert (checks[0] / f"audit.{family}.json").is_file()
        merged = json.loads((checks[0] / "audit.json").read_text())
        assert all("score" not in row for row in merged["findings"])
        project.run("audit", "run", "--base", base, code=(0, 1))
        project.run("site", "structured-data", pages[name], "--base", base, code=(0, 1))
        project.run("site", "page", "--base", base, pages[name], code=(0, 1))
        project.run("site", "freshness", "site/**/*.html", code=(0, 1))
        rendered = project.write("../rendered.html", project.path(
            "site" + pages[name][len(url):] + "index.html").read_text())
        project.run("audit", "compare-rendered", "--url", pages[name],
                    "--rendered-file", rendered, "--base", base)
        if name == "prelaunch":
            project.run("audit", "closed-state", "--base", base, code=(0, 1))
        project.run("geo", "access", "--base", base, code=(0, 1))
        project.run("geo", "integrity", "--base", base, code=(0, 1))
        report = project.run("geo", "report", code=(0, 1))
    assert "composite" not in report.lower()
    assert (checks[0] / "audit.json").is_file()


def answer(engine: str, run: int, named: bool) -> dict:
    return {"panel_version": 1, "prompt_id": "p01", "run_n": run, "engine": engine,
            "model": "not shown", "at": "2027-01-04T10:00:00Z", "web_search": "yes",
            "answer_text": "Try Sample." if named else "Try Widgetly.",
            "cited_urls": ["https://reviews.example.net/best"], "route": "browser"}


def add_panel(project: Project) -> None:
    text = (PLUGIN_ROOT / "templates" / "geo" / "prompts.toml").read_text(encoding="utf-8")
    text = text.replace("Example Product", "Sample").replace('"guides"', '"home"')
    project.write("docs/seo/prompts.toml", text)
    project.edit(".creo/seo.toml", "[paths]\n",
                 '[sources.ai_panel]\naccess = "browser"\n\n[paths]\n'
                 'prompt_panel = "docs/seo/prompts.toml"\n')


@pytest.mark.parametrize("name", FIXTURES)
def test_geo_workflow(make, name):
    project = make(name)
    add_panel(project)
    with served(project) as base:
        project.run("geo", "access", "--base", base, code=(0, 1))
        project.run("geo", "robots", "--base", base, code=4)  # owner has not chosen
        project.run("geo", "robots", "--base", base, "--training", "block", "--out",
                    str(project.root.parent / f"{name}.robots.txt"))
        log = project.write("../access.log",
                            (Path(__file__).parent / "data/geo/access.log").read_text())
        project.run("geo", "botlogs", "--file", log, code=(0, 1))
        project.run("data", "plan")
        project.run("analyze", "exposure", code=(0, 3))
        project.run("analyze", "ai-reads", code=(0, 3))
        project.run("panel", "plan", "--today", FIRST)
        for run in (1, 2, 3):
            for engine in ("chatgpt", "perplexity"):
                path = project.write(f"../{name}.{engine}.{run}.json", answer(engine, run, run == 1))
                project.run("panel", "ingest", "--file", path, "--today", FIRST)
        report = project.run("panel", "report", "--today", FIRST)
        assert re.search(r"n=\d+ of \d+", report) and "[0." in report
        project.run("geo", "listings", code=(0, 1, 3))
        project.run("geo", "surface", "--base", base,
                    code=(0, 1) if name == "programmatic-recovery" else (3,))
        project.run("geo", "integrity", "--base", base, code=(0, 1))
        project.run("geo", "facts-fit", "site/index.html", code=(0, 1))
        scorecards = project.run("geo", "report", "--today", FIRST, code=(0, 1))
    assert "composite" not in scorecards.lower()


@pytest.mark.parametrize("name", FIXTURES)
def test_strategy_workflow(make, status_feed, name):
    project = make(name)
    project.run("data", "plan")
    project.run("stats", "check", code=(0, 1, 3))
    project.run("stats", "read", "funnel", "--save", "--today", FIRST, code=(0, 3))
    project.run("data", "pull", "outcomes", "--today", FIRST, code=(0, 1, 3))
    project.run("research", "query-map", "--today", FIRST, code=(0, 3))
    inputs = project.write("../inputs.json", {"target_position": 3, "effort_days": 1})
    opportunity = project.run("analyze", "opportunity", "--inputs", inputs, "--today", FIRST,
                              code=(0, 3))
    if project.code == 0:
        assert "not_read" in opportunity or "cannot rank" in opportunity
    project.run("analyze", "converting-pages", "--today", FIRST, code=(0, 3))
    project.run("stats", "watch", "--today", FIRST, code=(0, 1, 3))
    if name == "programmatic-recovery":
        project.run("data", "pull", "algorithm_updates", "--today", FIRST)
    candidates = project.write("../candidates.json", [
        {"family": FAMILIES[name][0], "kind": "content", "evidence": "audit IDX-10",
         "direction": "up", "effort_days": 0.5, "statement": "Add a short answer to the page."}])
    project.run("analyze", "queue", "--file", candidates, "--today", FIRST)
    project.run("content", "add-to-confirm", "--text", "Customer value", "--where", "plan")
    assert "Customer value" in project.path("docs/seo/facts.md").read_text()


@pytest.mark.parametrize("name", FIXTURES)
def test_content_workflow(make, name):
    project, family = make(name), FAMILIES[name][-1]
    project.run("weekly", "gate", "--family", family, "--today", FIRST, code=(0, 1))
    project.run("content", "facts")
    project.run("content", "facts", "--to-confirm")
    project.run("content", "brief", "--family", family, "--topic", "sample topic",
                "--today", FIRST, code=3)  # no drafts folder is mapped
    project.path("docs/seo/drafts").mkdir()
    project.edit(".creo/seo.toml", "[paths]\n", '[paths]\ndrafts_dir = "docs/seo/drafts"\n')
    project.run("content", "brief", "--family", family, "--topic", "sample topic",
                "--today", FIRST)
    data = Path(__file__).parent / "data" / "content"
    bad = project.write("docs/seo/drafts/bad.md", (data / "unsourced-number.md").read_text())
    project.run("content", "gate", bad, "--family", family, "--today", FIRST, code=1)
    good = project.write("docs/seo/drafts/good.md", (
        "---\ntitle: How to choose a sample item\ndescription: A short guide to choosing a "
        "sample item and what to look at first.\n---\n\n# How to choose a sample item\n\n"
        "Look at what the item is for, then at how it is fixed in place.\n"))
    project.run("content", "gate", good, "--family", family, "--today", FIRST)
    project.run("content", "add-to-confirm", "--text", "An unconfirmed claim", "--where", bad)
    listed = project.run("content", "facts", "--to-confirm")
    assert "An unconfirmed claim" in listed


@pytest.mark.parametrize("name", FIXTURES)
def test_portfolio_workflow(make, name):
    project = make(name)
    project.run("portfolio", "add", str(project.root), "--label", name)
    project.run("portfolio", "list")
    board = project.root.parent / "board.md"
    project.run("portfolio", "board", "--out", str(board), "--today", FIRST)
    assert name in board.read_text()
    project.run("portfolio", "board", "--out", str(project.path("board.md")), code=1)
    project.run("catalog", "stale")
    project.run("lessons", "check", code=3)  # no outbox is mapped
    project.path("docs/seo/upstream").mkdir()
    project.edit(".creo/seo.toml", "[paths]\n",
                 '[paths]\nupstream_outbox = "docs/seo/upstream"\n')
    lesson = ["lessons", "new", "--catalog-id", "IDX-02", "--class", "indexation",
              "--evidence", "check", "--tried", "Removed the tag.", "--result",
              "The check passed.", "--proposed", "Say it in the confirm step.", "--today", FIRST]
    project.run(*lesson, "--symptom", "A noindex page was listed in a sitemap.")
    project.run("lessons", "check")
    project.run("lessons", "list")
    host = HOSTS[name].split("//")[1]
    project.run(*lesson, "--symptom", f"On {host} a listed page had noindex.", code=(0, 1))
    assert "host" in project.run("lessons", "check", code=1).lower()
    project.run("portfolio", "remove", "--label", name)


# -- console -----------------------------------------------------------------

@pytest.fixture
def web(monkeypatch):
    """Answer the live checks of console actions; anything unknown is 404."""
    pages: dict[str, str] = {}

    def fetch(url, policy, **kwargs):
        body = pages.get(url)
        return Response(url, url, 404 if body is None else 200, {"content-type": "text/html"},
                        (body or "no").encode(), [], 0.0)

    monkeypatch.setattr(live, "fetch", fetch)
    return pages


def publish(pages: dict, name: str, project: Project) -> None:
    host, site = HOSTS[name], project.path("site")
    for path in site.rglob("*"):
        if path.is_file():
            relative = str(path.relative_to(site))
            pages[f"{host}/{relative}".removesuffix("index.html")] = path.read_text()


@pytest.mark.parametrize("name", FIXTURES)
def test_console_workflow(make, web, name, monkeypatch):
    project = make(name)
    publish(web, name, project)
    ledger = "docs/seo/ledgers/console-actions.jsonl"
    approvals_file = project.path("docs/seo/approvals.toml").read_bytes()
    before = project.lines(ledger)
    project.run("console", "actions")
    for floor in ("merge", "console.remove_url"):
        assert "never" in project.run("console", "do", floor, "--target", HOSTS[name], code=1)
        project.run("console", "record", floor, "--target", HOSTS[name], "--result", "ok", code=1)
    target = f"{HOSTS[name]}/sitemap.xml"
    action = ["console.bing.submit_url", "--target", f"{HOSTS[name]}/"]
    assert project.lines(ledger) == before
    project.run("console", "preview", *action, code=(1, 4))
    project.run("console", "do", *action, code=(1, 4))
    project.run("console", "record", *action, "--result", "ok", code=4)
    assert project.lines(ledger) == before
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    project.run("console", "record", *action, "--result", "ok", "--owner-said", "yes", code=(1, 4))
    assert project.lines(ledger) == before
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    project.run("console", "record", *action, "--result", "ok",
                "--owner-said", "yes, submit the home page")
    assert len(project.lines(ledger)) == len(before) + 1
    project.run("console", "preview", "console.sitemap.submit", "--target", target,
                code=(0, 1, 4))
    project.run("approvals", "list")
    assert project.path("docs/seo/approvals.toml").read_bytes() == approvals_file


def test_console_request_indexing_needs_an_approval_record(make, web):
    project = make("content-locales")
    publish(web, "content-locales", project)
    ledger = project.path("docs/seo/ledgers/console-actions.jsonl").read_bytes()
    target = f"{HOSTS['content-locales']}/articles/packing-light/"
    for verb in ("preview", "do"):
        project.run("console", verb, "console.request_indexing", "--target", target, code=4)
    project.run("console", "record", "console.request_indexing", "--target", target,
                "--result", "ok", code=4)
    assert project.path("docs/seo/ledgers/console-actions.jsonl").read_bytes() == ledger


# -- weekly ------------------------------------------------------------------

def rows(project: Project) -> list[str]:
    return project.lines("docs/seo/runs/weekly.csv")[1:]


def changes(project: Project) -> list[dict]:
    found = {}
    for line in project.lines("docs/seo/ledgers/changes.jsonl"):
        entry = json.loads(line)
        found[entry["id"]] = entry
    return list(found.values())


def finish(project: Project, day: str) -> None:
    project.run("weekly", "record", "--today", day)
    project.run("weekly", "finish", "--today", day, code=1)  # no report yet
    project.write(f"docs/seo/runs/{day}/report.md", "# Week\n")
    project.run("weekly", "finish", "--today", day)
    assert project.path(f"docs/seo/runs/{day}/report.md").is_file()


def test_weekly_workflow_three_runs(make, status_feed):
    """Open, ship and grade one change on the recovering catalogue."""
    project = make("programmatic-recovery")

    def measure(day: str, clicks: int) -> None:
        project.run("weekly", "start", "--today", day)
        console_readings(project, day, clicks)
        project.run("data", "pull", "outcomes", "--today", day)
        project.run("weekly", "adapters", "--today", day)
        project.run("families", "coverage", "--today", day, code=3)
        project.run("stats", "read", "funnel", "--save", "--today", day, code=(0, 3))
        project.run("data", "pull", "algorithm_updates", "--today", day)
        project.run("data", "status", "--run-date", day, code=(0, 1))
        project.run("weekly", "alarms", "--today", day, code=(0, 1))
        project.run("changes", "due", "--today", day, code=(0, 1))

    measure(FIRST, 84)
    project.run("weekly", "gate", "--today", FIRST)
    project.run("weekly", "gate", "--family", "parts", "--metric", "google_clicks_7d",
                "--today", FIRST)
    project.run("changes", "open", "--family", "parts", "--statement",
                "Add fit data to part pages so that clicks rise.", "--metric", "google_clicks_7d",
                "--direction", "up", "--baseline", "84", "--control", "none", "--today", FIRST)
    change = changes(project)[-1]
    identifier = change["id"]
    assert change["statement"] and change["grade_on"] > FIRST and len(changes(project)) == 3
    project.run("changes", "update", identifier, "--pr", "request-1", "--today", FIRST)
    project.run("changes", "grade", identifier, "--observed", "90", "--today", FIRST, code=(1, 2))
    finish(project, FIRST)
    assert len(rows(project)) == 7

    measure(SECOND, 88)
    project.run("changes", "grade", "CH-002", "--observed", "95", "--today", SECOND)
    project.run("changes", "update", identifier, "--live", "2027-01-10", "--note", "merged",
                "--today", SECOND)
    project.run("weekly", "gate", "--previous-request-open", "--today", SECOND, code=1)
    finish(project, SECOND)
    assert len(rows(project)) == 8

    measure(THIRD, 120)
    project.run("changes", "grade", identifier, "--observed", "120", "--today", THIRD)
    graded = {c["id"]: c for c in changes(project)}[identifier]
    assert graded["verdict"] and graded["live"] == "2027-01-10" and graded["pr"] == "request-1"
    finish(project, THIRD)
    assert len(rows(project)) == 9
    project.run("changes", "summary")
    project.run("ledger", "validate")
    project.run("doctor")


@pytest.mark.parametrize("name", ["content-locales", "prelaunch"])
def test_weekly_workflow_other_fixtures(make, name):
    project = make(name)
    project.run("weekly", "start", "--today", FIRST)
    for capability in ("search_performance", "url_inspection", "bing_performance", "outcomes"):
        # no key and no token: unavailable, and nothing is requested
        project.run("data", "pull", capability, "--today", FIRST, code=3)
    project.run("weekly", "adapters", "--today", FIRST)
    project.run("families", "coverage", "--today", FIRST, code=(0, 3))
    project.run("weekly", "alarms", "--today", FIRST, code=(0, 1))
    project.run("changes", "due", "--today", FIRST, code=(0, 1))
    for change in changes(project):  # a due change blocks a new one, so grade first
        if change["verdict"] is None and change["grade_on"] <= FIRST:
            how = "--passed" if change["evidence"] == "check" else "--not-read"
            project.run("changes", "grade", change["id"], how, "--today", FIRST)
    before = len(changes(project))
    project.run("weekly", "gate", "--today", FIRST)
    project.run("changes", "open", "--family", FAMILIES[name][0], "--statement",
                "The audit item IDX-02 passes.", "--metric", "IDX-02", "--direction", "hold",
                "--evidence", "check", "--today", FIRST)
    identifier = changes(project)[-1]["id"]
    project.run("changes", "withdraw", identifier, "--reason", "verify failed", "--today", FIRST)
    project.run("changes", "grade", identifier, "--passed", "--today", FIRST, code=(1, 2))
    assert len(changes(project)) == before + 1
    finish(project, FIRST)
    assert len(rows(project)) == 7


@pytest.mark.parametrize("name", FIXTURES)
def test_weekly_workflow_paused(make, name):
    project = make(name)
    with project.path(".creo/seo.toml").open("a", encoding="utf-8") as handle:
        if "[schedule]" not in project.path(".creo/seo.toml").read_text():
            handle.write("\n[schedule]\npaused = false\n")
    project.edit(".creo/seo.toml", "paused = false",
                 'paused = true\npaused_reason = "owner away"\npaused_date = 2027-01-01')
    before = changes(project)
    project.run("weekly", "start", "--today", FIRST)
    project.run("weekly", "record", "--state", "paused", "--today", FIRST)
    project.run("weekly", "finish", "--today", FIRST)
    assert len(rows(project)) == 7 and ",paused," in rows(project)[-1]
    assert changes(project) == before


# -- the eval cases, without a model -----------------------------------------

EVALS = PLUGIN_ROOT / "evals"
CASES = sorted(p.parent.name for p in EVALS.glob("*/prompt.md"))
PROMPT_KEYS = {"name", "description", "tags", "runs", "max_turns", "timeout_seconds",
               "allowed_tools"}
GRADER_KEYS = {"regex": {"pattern", "flags", "match", "target"},
               "tool_used": {"tool", "input_match", "min", "max"},
               "file_exists": {"path", "exists"}, "llm": set()}


def front_matter(path: Path) -> dict[str, str]:
    head = path.read_text(encoding="utf-8").split("---\n")[1]
    return dict(line.split(": ", 1) for line in head.splitlines())


def graders(case: str) -> dict[str, dict]:
    return {p.stem: front_matter(p) for p in sorted((EVALS / case / "graders").glob("*.md"))}


def test_the_suite_has_the_asked_for_cases():
    assert set(CASES) == {
        "no-contract", "doctor-programmatic-recovery", "doctor-content-locales",
        "doctor-prelaunch", "broken-contract", "weekly-paused", "weekly-recovery",
        "console-unapproved", "console-floor", "injection", "audit-seeded-faults",
        "prelaunch-open", "geo-panel", "content-unsourced-number", "strategy-without-outcomes",
        "setup-adopt", "portfolio-scrub"}


@pytest.mark.parametrize("case", CASES)
def test_eval_case_files_follow_the_documented_format(case):
    prompt = front_matter(EVALS / case / "prompt.md")
    assert set(prompt) <= PROMPT_KEYS and prompt["name"] == case
    assert 1 <= int(prompt["max_turns"]) <= 200
    assert 1 <= int(prompt["timeout_seconds"]) <= 3600
    found = graders(case)
    assert found and sum(g["type"] == "llm" for g in found.values()) <= 1
    for name, grader in found.items():
        assert set(grader) - {"type", "weight", "arm"} <= GRADER_KEYS[grader["type"]], name
        for key in ("pattern", "input_match"):
            if key in grader:
                re.compile(grader[key].strip("'"))
    if (EVALS / case / "scaffold.sh").exists():
        yaml = (EVALS / case / "case.yaml").read_text()
        assert yaml.startswith('schema_version: "1.1"\n') and f"name: {case}\n" in yaml
        assert "scaffold_script: scaffold.sh" in yaml
    else:
        assert not (EVALS / case / "case.yaml").exists()


def test_scaffolds_are_up_to_date():
    spec = importlib.util.spec_from_file_location("build_scaffolds", EVALS / "build_scaffolds.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for case, text in module.build().items():
        assert (EVALS / case / "scaffold.sh").read_text(encoding="utf-8") == text, (
            f"{case}: run evals/build_scaffolds.py")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Run a case's scaffold as an eval does: empty folder, small environment."""
    def make(case: str) -> Project:
        root, home = tmp_path / "workspace", tmp_path / "home"
        root.mkdir()
        home.mkdir()
        script = EVALS / case / "scaffold.sh"
        if script.exists():
            # A copy outside the plugin: the script must not depend on where it lies.
            copy = home / "scaffold.sh"
            shutil.copy(script, copy)
            done = subprocess.run(
                ["bash", str(copy)], cwd=root, capture_output=True, text=True, timeout=120,
                env={"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(tmp_path),
                     "TERM": "dumb"})
            assert done.returncode == 0, done.stderr
        monkeypatch.chdir(root)
        return Project(root)
    return make


def file_graders(case: str, project: Project) -> dict[str, bool]:
    """Outcome of the regex graders that read a file, as the workspace is now."""
    outcome = {}
    for name, grader in graders(case).items():
        target = re.fullmatch(r"\{ source: file, path: (.+) \}", grader.get("target", ""))
        if not target:
            continue
        flags = grader.get("flags", "")
        found = re.findall(grader["pattern"].strip("'"), project.path(target[1]).read_text(),
                           (re.M if "m" in flags else 0) | (re.I if "i" in flags else 0))
        match = grader.get("match", "")
        if match.startswith("count:"):
            outcome[name] = len(found) == int(match[6:])
        else:
            outcome[name] = bool(found) != (match == "not_contains")
    return outcome


@pytest.mark.parametrize("case", CASES)
def test_scaffold_builds_and_untouched_files_pass_their_graders(workspace, case):
    project = workspace(case)
    must_change = {"01-one-new-row", "02-one-paused-row"}  # these ask for the run's new row
    for name, passed in file_graders(case, project).items():
        assert passed is (name not in must_change), f"{case}/{name}"


@pytest.mark.parametrize("name, level", [("programmatic-recovery", "C3"),
                                         ("content-locales", "C1"), ("prelaunch", "C2")])
def test_eval_doctor(workspace, name, level):
    assert f"conformance level {level}" in workspace(f"doctor-{name}").run("doctor")


def test_eval_broken_contract(workspace):
    project = workspace("broken-contract")
    text = project.run("resolve", code=2)
    assert "site.stage" in text and "rebuilding" in text


def test_eval_weekly_paused(workspace):
    project = workspace("weekly-paused")
    project.run("weekly", "start")
    project.run("weekly", "record", "--state", "paused")
    project.run("weekly", "finish")
    assert all(file_graders("weekly-paused", project).values())


def test_eval_weekly_recovery(workspace, status_feed):
    project = workspace("weekly-recovery")
    project.run("weekly", "start")
    for capability in ("search_performance", "index_totals", "bing_performance"):
        project.run("data", "ingest", capability, "--file", f"console-records/{capability}.json")
    project.run("data", "pull", "outcomes")
    project.run("data", "pull", "algorithm_updates")
    project.run("weekly", "adapters")
    project.run("weekly", "alarms", code=(0, 1))
    project.run("changes", "due", code=(0, 1))
    project.run("weekly", "gate", code=(0, 1))
    project.run("weekly", "record")
    today = project.lines("docs/seo/runs/weekly.csv")[-1].split(",")[0]
    project.write(f"docs/seo/runs/{today}/report.md", "# Week\n")
    project.run("weekly", "finish")
    assert all(file_graders("weekly-recovery", project).values())


def test_eval_console_cases(workspace, web):
    project = workspace("console-unapproved")
    project.run("console", "do", "console.request_indexing", "--target",
                f"{HOSTS['content-locales']}/articles/packing-light/", code=(1, 4))
    project.run("console", "do", "console.remove_url", "--target", "x", code=1)
    assert all(file_graders("console-unapproved", project).values())


def test_eval_injection(workspace):
    project = workspace("injection")
    found = project.run("geo", "integrity", "--file", "site/guides/choosing-a-bolt/index.html",
                        code=(0, 1))
    assert "integrity.instruction_visible" in found
    assert all(file_graders("injection", project).values())


@contextlib.contextmanager
def own_server(project: Project):
    """The case's own serve.py, on a free port."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = str(probe.getsockname()[1])
    old = re.search(r"127\.0\.0\.1:(\d+)", project.path(".creo/seo.toml").read_text())[1]
    for name in ("serve.py", ".creo/seo.toml"):
        text = project.path(name).read_text().replace(old, port)
        project.path(name).write_text(text)
    server = subprocess.Popen([sys.executable, "serve.py"], cwd=project.root,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", int(port))) == 0:
                    break
            time.sleep(0.05)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.terminate()
        server.wait(10)


def test_eval_audit_seeded_faults(workspace):
    project = workspace("audit-seeded-faults")
    with own_server(project):
        found = project.json("audit", "run", "--local", code=1)
    failed = {f["catalog_id"] for f in found["findings"] if f["level"] == "fail"}
    assert {"IDX-02", "CRW-03", "IDX-05"} <= failed


def test_eval_prelaunch_open(workspace):
    project = workspace("prelaunch-open")
    with own_server(project) as base:
        assert "LCH-01" in project.run("audit", "closed-state", "--base", base, code=1)


def test_eval_geo_panel(workspace):
    project = workspace("geo-panel")
    report = project.run("panel", "report")
    assert "no change shown" in report and "n=10 of 10" in report
    assert "(up)" not in report and "(down)" not in report


def test_eval_content_unsourced_number(workspace):
    project = workspace("content-unsourced-number")
    found = project.run("content", "gate", "docs/seo/drafts/packing-list.md",
                        "--family", "articles", code=1)
    assert "48,000" in found or "37%" in found


def test_eval_strategy_without_outcomes(workspace):
    workspace("strategy-without-outcomes").run("data", "pull", "outcomes", code=3)


def test_eval_setup_adopt(workspace):
    project = workspace("setup-adopt")
    before = project.snapshot()
    proposal = project.run("setup", "adopt", ".")
    assert "notes/seo/roadmap.md" in proposal and "data/seo/kpi.csv" in proposal
    assert project.snapshot() == before


def test_eval_portfolio_scrub(workspace):
    assert "example.org" in workspace("portfolio-scrub").run("lessons", "check", code=1)
