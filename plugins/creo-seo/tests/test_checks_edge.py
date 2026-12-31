"""Edge configuration: ingest of the record and the seven rules of checks/edge.py."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest

from conftest import local_server, run_cli

from creo_seo import audit, sources
from creo_seo.checks import edge
from creo_seo.collectors import BadInput, edge_config
from creo_seo.resolver import resolve

TODAY = "2026-12-30"
RECORD = Path(__file__).parent / "data" / "edge" / "record.json"


def make_project(copy_fixture, access="export", choices=("block", "allow", "allow")):
    """A copy of the fixture whose contract declares the source and the choices."""
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    text = path.read_text()
    text = re.sub(r"(?ms)^\[sources\.edge_config\]\n.*?(?=^\[|\Z)", "", text)
    text = re.sub(r"(?ms)^\[policy\.ai_crawlers\]\n.*?(?=^\[|\Z)", "", text)
    if access:
        text += f'\n[sources.edge_config]\naccess = "{access}"\n'
    if choices:
        text += "\n[policy.ai_crawlers]\n" + "".join(
            f'{name} = "{value}"\n' for name, value in
            zip(("training", "search", "user_triggered"), choices))
    path.write_text(text)
    return root


def record(**changes) -> dict:
    data = {"read_at": "2026-12-30", "source": "invented export"}
    data.update(changes)
    return data


def ingest(root, tmp_path, data, *extra):
    path = tmp_path / "record.json"
    path.write_text(json.dumps(data))
    return run_cli(["--json", "data", "ingest", "edge_config", "--file", str(path),
                    "--today", TODAY, *extra], cwd=root)


def run_edge(root, checks="edge"):
    code, out, err = run_cli(["--json", "audit", "run", "--checks", checks, "--today", TODAY],
                             cwd=root)
    assert code in (0, 1), err
    return code, json.loads(out)


def findings_for(root, data, **options):
    """The rules over one record, without the command line or the network."""
    resolved = resolve(cwd=root)
    context = audit.make_context(resolved, today=date.fromisoformat(TODAY), **options)
    return (edge.crawler_findings(context, data) + edge.managed_robots_findings(context, data)
            + edge.challenge_findings(context, data) + edge.redirect_findings(context, data)
            + edge.other_findings(data))


def of(rows, catalog_id):
    return [r for r in rows if r["catalog_id"] == catalog_id]


# -- ingest ------------------------------------------------------------------

def test_ingest_stores_the_record_and_names_unknown_fields(copy_fixture, tmp_path):
    root = make_project(copy_fixture)
    code, out, err = ingest(root, tmp_path, json.loads(RECORD.read_text()))
    assert code == 0, err
    reading = json.loads(out)["reading"]
    assert reading["access"] == "export" and reading["status"] == "ok"
    assert reading["data_through"] == "2026-12-30"
    assert reading["rows"][0]["new_feature"] == {"on": True}
    assert any("new_feature" in c for c in reading["caveats"])
    assert Path(json.loads(out)["path"]).name == "edge_config.json"
    assert ingest(root, tmp_path, record())[0] == 1            # already stored
    assert ingest(root, tmp_path, record(), "--replace")[0] == 3


def test_ingest_marks_missing_sections_and_an_empty_record(copy_fixture, tmp_path):
    root = make_project(copy_fixture, access="mcp")
    code, out, _ = ingest(root, tmp_path, record(bot_rules=[]))
    reading = json.loads(out)["reading"]
    assert code == 0 and reading["status"] == "partial" and reading["access"] == "mcp"
    assert any("challenges" in c for c in reading["caveats"])
    code, out, _ = ingest(root, tmp_path, record(), "--replace")
    assert code == 3 and json.loads(out)["reading"]["status"] == "unavailable"


@pytest.mark.parametrize("data", [
    {"source": "x"}, {"read_at": "2026-12-30"}, record(read_at="yesterday"),
    record(read_at="2026-13-45"), record(bot_rules=[{"name": "a", "action": "drop",
                                                     "targets": "all_bots"}]),
    record(bot_rules=None), []])
def test_bad_records_are_refused(data):
    with pytest.raises(BadInput):
        edge_config.check_record(data)


def test_ingest_needs_a_declared_source(copy_fixture, tmp_path):
    for access in (None, "none"):
        root = make_project(copy_fixture, access=access)
        code, out, _ = ingest(root, tmp_path, record(bot_rules=[]))
        assert code == 1 and "ingest refused" in out


def test_pull_sends_the_reader_to_the_recipe(copy_fixture):
    root = make_project(copy_fixture)
    code, _, err = run_cli(["data", "pull", "edge_config", "--today", TODAY], cwd=root)
    assert code == 3 and "edge-config.md" in err and "edge_config record" in err
    assert not (root / "docs/seo/runs" / TODAY / "readings").exists()
    entry = {e["capability"]: e for e in sources.plan(resolve(cwd=root))}["edge_config"]
    assert entry["reader"] == "agent" and entry["recipe"].endswith("edge-config.md")


def test_the_recipe_example_is_a_valid_record():
    text = (Path(__file__).resolve().parents[1]
            / "reference/console-recipes/edge-config.md").read_text()
    example = json.loads(re.search(r"```json\n(.*?)```", text, re.S)[1])
    assert edge_config.check_record(example) == []
    assert edge_config.missing_sections(example) == []


# -- not read is never a pass ------------------------------------------------

def test_no_reading_is_not_read(copy_fixture):
    for access in ("export", None):
        root = make_project(copy_fixture, access=access)
        for wanted in ("edge", "EDG-02"):
            code, document = run_edge(root, wanted)
            row = [r for r in document["findings"] if r["id"].startswith("edge:")]
            assert code == 0 and len(row) == 1
            assert row[0]["state"] == row[0]["status"] == "not_read"


def test_missing_sections_are_reported(copy_fixture, tmp_path):
    root = make_project(copy_fixture)
    ingest(root, tmp_path, record(bot_rules=[]))
    _, document = run_edge(root)
    rows = [r for r in document["findings"] if r["state"] == "not_read"]
    assert rows and "challenges" in rows[0]["message"]


def test_audit_run_writes_edge_json_and_keeps_the_full_audit(copy_fixture, tmp_path):
    root = make_project(copy_fixture)
    ingest(root, tmp_path, json.loads(RECORD.read_text()))
    folder = root / "docs/seo/runs" / TODAY / "checks"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "audit.json").write_text("{}")
    code, document = run_edge(root)
    assert code == 1 and document["written"] == str(folder / "edge.json")
    assert (folder / "audit.json").read_text() == "{}"
    stored = json.loads((folder / "edge.json").read_text())
    assert stored["checks_run"] == ["edge"] and stored["findings"] == document["findings"]
    assert {r["kind"] for r in stored["findings"]} == {"edge"}
    assert {r["catalog_id"] for r in stored["findings"] if r["level"] == "fail"} == {
        "CRW-01", "EDG-01", "EDG-02"}


# -- the rules ---------------------------------------------------------------

def test_blocked_crawlers_follow_the_choice_and_search_always_fails(copy_fixture):
    root = make_project(copy_fixture)
    data = record(bot_rules=[{"name": "ai guard", "action": "block", "targets": "ai_bots"}])
    rows = findings_for(root, data)
    search, = of(rows, "CRW-01")
    assert search["level"] == "fail" and "OAI-SearchBot" in search["message"]
    assert "Googlebot" not in search["message"]
    ai, = of(rows, "EDG-01")
    assert "ChatGPT-User" in ai["message"] and "GPTBot" not in ai["message"]
    assert not [r for r in rows if "owner blocks training" in r["message"]
                and "GPTBot" in r["message"]]


def test_an_earlier_allow_and_private_paths_do_not_fail(copy_fixture):
    root = make_project(copy_fixture)
    allow = {"name": "known", "action": "allow", "targets": "verified_bots"}
    block = {"name": "all", "action": "block", "targets": "all_bots"}
    assert [r for r in findings_for(root, record(bot_rules=[allow, block]))
            if r["level"] == "fail"] == []
    api = {**block, "paths": ["/api/*"]}
    rows = findings_for(root, record(bot_rules=[api]))
    assert rows and not [r for r in rows if r["level"] == "fail"]
    public = {**block, "paths": ["/guides/*"]}
    assert of(findings_for(root, record(bot_rules=[public])), "CRW-01")


def test_without_a_choice_only_search_crawlers_fail(copy_fixture):
    root = make_project(copy_fixture, choices=None)
    data = record(ai_crawlers={"setting": "block"})
    rows = findings_for(root, data)
    assert of(rows, "CRW-01") and not of(rows, "EDG-01")
    assert any("has not chosen for training" in r["message"] for r in rows)


def test_owner_blocks_and_edge_allows_is_info(copy_fixture):
    root = make_project(copy_fixture)
    rows = findings_for(root, record(ai_crawlers={"setting": "allow"}))
    row, = rows
    assert row["level"] == "info" and "GPTBot" in row["message"]
    assert findings_for(root, record()) == []


def test_managed_robots_is_compared_with_the_local_build(copy_fixture, tmp_path):
    root = make_project(copy_fixture)
    built = tmp_path / "built"
    built.mkdir()
    (built / "robots.txt").write_text("User-agent: *\nDisallow: /api/\n")
    contract = root / ".creo" / "seo.toml"

    def managed(text):
        return record(managed_robots={"enabled": True, "text": text})

    with local_server(built) as url:
        contract.write_text(re.sub(r'local_url = ".*"', f'local_url = "{url}"',
                                   contract.read_text()))
        assert findings_for(root, managed("User-agent: *\nDisallow: /api/\n")) == []
        row, = findings_for(root, managed("User-agent: GPTBot\nDisallow: /\n"
                                          "User-agent: *\nDisallow: /api/\n"))
        assert row["level"] == "warn" and row["catalog_id"] == "CRW-02" and "gptbot" in row["message"]
    row, = findings_for(root, managed("User-agent: *\nDisallow: /api/\n"))
    assert row["state"] == "not_read"
    row, = findings_for(root, managed(None))
    assert row["state"] == "not_read"
    assert findings_for(root, record(managed_robots={"enabled": False})) == []


def test_challenges_on_public_families_fail(copy_fixture):
    root = make_project(copy_fixture)
    rows = findings_for(root, json.loads(RECORD.read_text()))
    challenges = of(rows, "EDG-02")
    assert [(r["level"], r["family"]) for r in challenges] == [("fail", "parts")]
    whole, = of(findings_for(root, record(challenges=[{"paths": ["/*"]}])), "EDG-02")
    assert whole["family"] is None


@pytest.mark.parametrize("paths,whole,families", [
    (None, True, None), (["/"], True, None), (["www.example.com/*"], True, None),
    (["/parts/*"], False, ["parts"]), (["/parts/bolt-1/"], False, ["parts"]),
    (["*.pdf"], False, []), (["/api/*"], False, []), (["app.example.com/*"], False, [])])
def test_scope(copy_fixture, paths, whole, families):
    contract = resolve(cwd=make_project(copy_fixture)).contract
    found = edge.scope(contract, paths)
    assert found[0] is whole
    if families is not None:
        assert found[1] == families


def test_redirects_the_contract_does_not_expect(copy_fixture):
    root = make_project(copy_fixture)
    data = json.loads(RECORD.read_text())
    row, = of(findings_for(root, data), "EDG-03")
    assert row["level"] == "warn" and row["family"] == "parts"
    (root / "docs/seo/expected-redirects.txt").write_text(
        "/parts/* -> https://other.example.org/parts/ 302\n")
    assert of(findings_for(root, data), "EDG-03") == []
    moved = record(redirect_rules=[{"from": "/*", "to": "https://other.example.org/"},
                                   {"from": "/guides/a/", "to": "/guides/b/"}])
    assert len(of(findings_for(root, moved), "EDG-03")) == 2


def test_cache_and_html_rewriting_are_info(copy_fixture):
    root = make_project(copy_fixture)
    data = record(cache_rules=[{"paths": ["/parts/*"], "html_ttl_seconds": 172800},
                               {"html_ttl_seconds": 172800, "bypass_on_cookie": "session"},
                               {"html_ttl_seconds": 600}],
                  html_changes=["minify"])
    rows = findings_for(root, data)
    assert [r["level"] for r in rows] == ["info", "info"]
    assert "172800" in rows[0]["message"] and "compare raw and rendered" in rows[1]["message"]


def test_finding_ids_are_stable_between_reads(copy_fixture):
    root = make_project(copy_fixture)
    data = json.loads(RECORD.read_text())
    later = {**data, "read_at": "2027-03-01"}
    assert [r["id"] for r in findings_for(root, data)] == [r["id"] for r in findings_for(root, later)]


def test_the_check_applies_by_module_or_declared_source(copy_fixture):
    root = copy_fixture("content-locales")
    code, out, _ = run_cli(["--json", "audit", "run", "--checks", "edge", "--today", TODAY],
                           cwd=root)
    document = json.loads(out)
    assert code == 0 and document["checks_run"] == []
    assert document["findings"][0]["state"] == "unavailable"
    path = root / ".creo" / "seo.toml"
    path.write_text(path.read_text() + '\n[sources.edge_config]\naccess = "export"\n')
    assert run_edge(root)[1]["checks_run"] == ["edge"]


def test_a_run_narrowed_to_an_id_leaves_edge_json_alone(copy_fixture, tmp_path):
    root = make_project(copy_fixture)
    ingest(root, tmp_path, json.loads(RECORD.read_text()))
    run_edge(root)
    stored = root / "docs/seo/runs" / TODAY / "checks" / "edge.json"
    before = stored.read_text()
    _, document = run_edge(root, "EDG-02")
    assert {r["catalog_id"] for r in document["findings"]} == {"EDG-02"}
    assert stored.read_text() == before
