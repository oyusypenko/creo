"""The portfolio board, built from the three fixtures."""

from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from creo_seo import portfolio
from conftest import run_cli

FIXTURES = ("programmatic-recovery", "content-locales", "prelaunch")
TODAY = date(2027, 1, 4)


@pytest.fixture
def home(tmp_path, monkeypatch):
    path = tmp_path / "home"
    monkeypatch.setenv("CREO_SEO_HOME", str(path))
    return path


@pytest.fixture
def listed(copy_fixture, home, tmp_path):
    roots = {name: copy_fixture(name) for name in FIXTURES}
    for name, root in roots.items():
        portfolio.add(str(root), name, tmp_path)
    return roots


def snapshot(root):
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def test_add_list_remove(copy_fixture, home, tmp_path):
    root = copy_fixture("prelaunch")
    portfolio.add(str(root / ".creo" / "seo.toml"), "one", tmp_path)
    assert [p["label"] for p in portfolio.projects()] == ["one"]
    with pytest.raises(portfolio.PortfolioError):
        portfolio.add(str(root), "one", tmp_path)
    portfolio.remove("one")
    assert portfolio.projects() == []
    with pytest.raises(portfolio.PortfolioError):
        portfolio.remove("one")


@pytest.mark.parametrize("place", ["project", "git"])
def test_the_board_refuses_to_be_written_inside_a_repository(listed, tmp_path, place):
    if place == "project":
        out = listed["prelaunch"] / "docs" / "board.md"
    else:
        (tmp_path / "work" / ".git").mkdir(parents=True)
        out = tmp_path / "work" / "board.md"
    with pytest.raises(portfolio.PortfolioError) as refused:
        portfolio.write_board(TODAY, out)
    assert refused.value.exit_code == 1 and not out.exists()
    code, _, err = run_cli(["portfolio", "board", "--out", str(out)])
    assert code == 1 and "refused" in err and not out.exists()


def test_board_from_the_three_fixtures(listed, home):
    pytest.importorskip("creo_seo.run_record")
    pytest.importorskip("creo_seo.verdict")
    pytest.importorskip("creo_seo.approvals")
    before = {name: snapshot(root) for name, root in listed.items()}
    path, board = portfolio.write_board(TODAY)
    assert path == (home / "board.md").resolve() and board["unreadable"] == []
    assert {name: snapshot(root) for name, root in listed.items()} == before
    text = path.read_text()
    for heading in ("## Standing", "## Alarms", "## Numbers", "## Issues", "## Last change",
                    "## Owner items", "## Outbox", "## Open on two or more products"):
        assert heading in text
    products = {p["label"]: p for p in board["products"]}
    recovery = products["programmatic-recovery"]
    assert recovery["stage"] == "recovery" and recovery["last_run"]
    assert recovery["days_since"] == (TODAY - date.fromisoformat(recovery["last_run"])).days
    assert recovery["conformance"].startswith("C") and recovery["applicable"] > 0
    assert recovery["awaiting"] and recovery["hits"]["judged"] >= 1
    assert any(n["column"] == "google_clicks_7d" for n in recovery["numbers"])


def test_cells_issues_shared_entries_and_a_broken_product(listed, tmp_path):
    pytest.importorskip("creo_seo.run_record")
    for name in ("programmatic-recovery", "content-locales"):
        root = listed[name]
        contract = root / ".creo" / "seo.toml"
        contract.write_text(contract.read_text().replace(
            'ledgers_dir = "docs/seo/ledgers"',
            'ledgers_dir = "docs/seo/ledgers"\nupstream_outbox = "docs/seo/upstream"'))
        outbox = root / "docs" / "seo" / "upstream"
        outbox.mkdir()
        (outbox / "a.md").write_text("---\ncatalog_id: CNT-04\ndate: 2027-01-04\n---\n")
    record = listed["content-locales"] / "docs" / "seo" / "runs" / "weekly.csv"
    lines = record.read_text().splitlines()
    header, last = lines[0].split(","), lines[-1].split(",")
    last[header.index("google_clicks_7d")] = ""
    last[header.index("not_read")] = "google_clicks_7d:signed out"
    last[header.index("alarms")] = "ai_sessions_drop"
    record.write_text("\n".join(lines[:-1] + [",".join(last)]) + "\n")
    run = record.parent / last[0]
    run.mkdir(exist_ok=True)
    (run / "report.md").write_text("# Report\n## Owner items\n- one\n- two\n- three\n- four\n")
    (listed["prelaunch"] / ".creo" / "seo.toml").write_text("schema = [")
    board = portfolio.build(TODAY)
    assert [u["label"] for u in board["unreadable"]] == ["prelaunch"]
    assert "not valid TOML" in board["unreadable"][0]["diagnosis"]
    content = next(p for p in board["products"] if p["label"] == "content-locales")
    cell = next(n for n in content["numbers"] if n["column"] == "google_clicks_7d")
    assert cell["last"] == "not read (signed out)" and cell["earlier"] != "-"
    assert content["alarms"] == ["ai_sessions_drop"] and content["outbox"] == 1
    assert content["owner_items"] == ["one", "two", "three"]
    assert [s["id"] for s in board["shared"]] == ["CNT-04"]
    text = portfolio.render(board)
    assert "not read (signed out)" in text and "## Not readable" in text


def test_issue_states(copy_fixture):
    from creo_seo import resolver

    resolved = resolver.resolve(None, copy_fixture("prelaunch"))
    resolved.contract.disabled_checks = {"CNT-01": "no"}
    changes = [{"addresses": "IDX-02", "verdict": None, "hold_until": "2027-02-01"},
               {"addresses": "IDX-05", "verdict": "worked"},
               {"addresses": "IDX-10", "verdict": "no effect"},
               {"addresses": "CNT-01", "verdict": "worked"},
               {"addresses": "sitemap_move", "verdict": None}]
    known = {"IDX-02", "IDX-05", "IDX-10", "CNT-01"}
    assert portfolio.issues(resolved, [], changes, [], TODAY, known) == {
        "CNT-01": "ruled out here", "IDX-02": "in hold (until 2027-02-01)",
        "IDX-05": "fixed", "IDX-10": "open"}


def test_commands(copy_fixture, home, tmp_path):
    pytest.importorskip("creo_seo.run_record")
    root = copy_fixture("prelaunch")
    assert run_cli(["portfolio", "board"])[0] == 2  # nothing listed
    assert run_cli(["portfolio", "add", str(root), "--label", "one"])[0] == 0
    code, out, _ = run_cli(["portfolio", "list", "--json"])
    assert code == 0 and json.loads(out)["projects"][0]["label"] == "one"
    out_file = tmp_path / "private" / "board.md"
    code, out, _ = run_cli(["portfolio", "board", "--out", str(out_file),
                            "--today", "2027-01-04", "--json"])
    assert code == 0 and out_file.is_file() and json.loads(out)["products"][0]["label"] == "one"
    assert run_cli(["portfolio", "remove", "--label", "one"])[0] == 0


def test_a_finding_without_status_is_open_by_its_level(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    from creo_seo import resolver

    resolved = resolver.resolve(cwd=root)
    rows = [{"run_date": "2026-12-28"}]
    folder = resolved.contract.role_path("runs_dir") / "2026-12-28" / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    finding = {"id": "x", "catalog_id": "CNT-01", "level": "warn", "state": "measured"}
    unread = {**finding, "catalog_id": "CNT-02", "state": "not_read"}
    noted = {**finding, "catalog_id": "CNT-03", "level": "info"}
    (folder / "sample.json").write_text(json.dumps({"findings": [finding, unread, noted]}))
    states = portfolio.issues(resolved, rows, [], [], TODAY, {"CNT-01", "CNT-02", "CNT-03"})
    assert states == {"CNT-01": "open"}
