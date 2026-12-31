"""What is not ready: empty role files, missing ports, and the tooling review of site source."""

from __future__ import annotations

import json

import pytest

from conftest import PLUGIN_ROOT, run_cli
from creo_seo import doctor, migrate, ports, rolestate
from creo_seo import contract as contract_module
from creo_seo.resolver import resolve

DAY = "2027-01-04"
TEMPLATES = PLUGIN_ROOT / "templates"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    return {"CREO_SEO_HOME": str(tmp_path / "engine-home")}


@pytest.fixture
def bare(copy_fixture):
    """A project whose rules and facts are the bare templates and which has no live_check."""
    root = copy_fixture("programmatic-recovery")
    for name in ("rules.md", "facts.md"):
        text = (TEMPLATES / name).read_text(encoding="utf-8")
        (root / "docs/seo" / name).write_text(text.replace("{{SITE_NAME}}", "sample"),
                                              encoding="utf-8")
    path = root / ".creo/seo.toml"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text("".join(x for x in lines if not x.startswith("live_check")), encoding="utf-8")
    return root


def load(root):
    return contract_module.load(root / ".creo/seo.toml")[0]


def cli(root, env, *args, code=(0,)):
    got, out, err = run_cli(["--cwd", str(root), *args], env=env)
    assert got in code, f"{args} -> {got}\n{out}{err}"
    return out


def put(root, name, text="x = 1\n"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_role_states(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    contract = load(root)
    assert {rolestate.state(contract, r) for r in ("local_rules", "facts", "approvals")} \
        == {"written"}
    docs = root / "docs/seo"
    put(docs, "rules.md", "# Other title\n\n<!-- a comment\nover two lines -->\n\n## 1. Any\n"
                          "| A | B |\n|---|---|\n")
    put(docs, "facts.md", "# Facts\n\n## Confirmed\n\nprose only\n\n| Claim | Source |\n|---|---|\n")
    put(docs, "approvals.toml", (TEMPLATES / "approvals.toml").read_text(encoding="utf-8"))
    for role in ("local_rules", "facts", "approvals"):
        assert rolestate.state(contract, role) == "template", role
    put(docs, "rules.md", (TEMPLATES / "rules.md").read_text(encoding="utf-8")
        + "\n- 2027-01-01: one rule.\n")
    put(docs, "facts.md", "| Claim | Source |\n|---|---|\n| a | b |\n")
    put(docs, "approvals.toml", "not [ toml")
    assert rolestate.state(contract, "local_rules") == "written"
    assert rolestate.state(contract, "facts") == "written"
    assert rolestate.state(contract, "approvals") == "unknown"
    (docs / "rules.md").unlink()
    assert rolestate.state(contract, "local_rules") == "missing"


def test_plan_and_prompt_panel_templates(tmp_path):
    plan = (TEMPLATES / "PLAN.md").read_text(encoding="utf-8")
    panel = (TEMPLATES / "geo/prompts.toml").read_text(encoding="utf-8")
    put(tmp_path, "plan.md", plan.replace("Not rendered yet", "| daily | rendered by the engine |"))
    put(tmp_path, "prompts.toml", panel)

    class Fake:
        def role_paths(self, role):
            return [tmp_path / ("plan.md" if role == "plan" else "prompts.toml")]

    assert rolestate.state(Fake(), "plan") == "template"
    assert rolestate.state(Fake(), "prompt_panel") == "template"
    put(tmp_path, "plan.md", plan + "\nMore signups from guides.\n")
    put(tmp_path, "prompts.toml", panel.replace("parts catalogue", "seed list"))
    assert rolestate.state(Fake(), "plan") == "written"
    assert rolestate.state(Fake(), "prompt_panel") == "written"


def test_doctor_lists_empty_roles_and_missing_ports(bare, env):
    found = json.loads(cli(bare, env, "--json", "doctor"))
    checks = {c["id"]: c for c in found["checks"]}
    assert found["failed"] == 0
    assert found["roles"]["local_rules"] == "template" and found["roles"]["approvals"] == "written"
    assert checks["roles.local_rules"]["message"] == \
        "paths.local_rules: only the empty template, nothing is written yet"
    assert checks["roles.facts"]["status"] == "warn"
    assert checks["conformance"]["message"] == "conformance level C0 (2 role file(s) still empty)"
    assert checks["ports.live_check"]["status"] == "warn"          # the next level needs it
    assert "live_check_failed" in checks["ports.live_check"]["message"]
    assert checks["ports.crawler_summary"]["status"] == "info"     # a later level
    assert checks["ports.assistant_usage"]["status"] == "info"


def test_a_declared_source_answers_for_a_port(copy_fixture):
    contract = load(copy_fixture("programmatic-recovery"))
    assert ports.satisfied(contract, "outcomes")
    contract.data["sources"]["crawler_logs"] = {"access": "export"}
    assert "crawler_summary" not in {p.name for p in ports.missing(contract)}
    contract.data["sources"]["crawler_logs"] = {"access": "none"}
    assert "crawler_summary" in {p.name for p in ports.missing(contract)}


def test_weekly_and_daily_start_say_what_is_not_read(bare, env):
    printed = cli(bare, env, "weekly", "start", "--today", DAY)
    assert "not read this run: live_check (no adapter): the alarm live_check_failed" in printed
    assert "not read this run: index_policy" not in printed     # the weekly run does not ask it
    plan = json.loads((bare / f"docs/seo/runs/{DAY}/plan.json").read_text())
    assert {p["port"] for p in plan["unread_ports"]} == \
        {"live_check", "crawler_summary", "assistant_usage"}
    printed = cli(bare, env, "daily", "start", "--today", DAY)
    assert "not read this run" not in printed                   # outcomes has its adapter
    state = json.loads((bare / f"docs/seo/runs/{DAY}/daily.json").read_text())
    assert state["unread_ports"] == []
    path = bare / ".creo/seo.toml"
    text = "".join(x for x in path.read_text().splitlines(keepends=True)
                   if not x.startswith("outcomes ="))
    path.write_text(text.replace("[sources.outcomes]", "[sources.unused]"))
    assert "not read this run: outcomes" in cli(bare, env, "daily", "start", "--today", DAY)


def test_baseline_collects_them_and_the_action_plan_takes_them(bare, env):
    cli(bare, env, "baseline", "start", "--today", DAY)
    cli(bare, env, "baseline", "collect", "--today", DAY)
    register = json.loads((bare / f"docs/seo/runs/{DAY}/lists/findings.json").read_text())
    found = {f["message"].split(":")[0]: f for f in register["findings"]
             if f["step"] == "contract"}
    assert set(found) == {"paths.local_rules", "paths.facts", "adapters.live_check is not declared"}
    assert {f["kind"] for f in found.values()} == {"harness"}
    assert {f["level"] for f in found.values()} == {"warn"}
    out = json.loads(cli(bare, env, "--json", "actionplan", "propose", "--today", DAY))
    titles = [i["title"] for i in out["added"]]
    assert any(t.startswith("paths.local_rules:") for t in titles)
    assert any(t.startswith("paths.facts:") for t in titles)
    assert any(t.startswith("adapters.live_check") for t in titles)
    assert {i["verify"] for i in out["added"]} == {"doctor no longer reports it"}
    # Filled and collected again, the finding is gone.
    put(bare, "docs/seo/rules.md", "- 2027-01-04: one rule.\n")
    cli(bare, env, "baseline", "collect", "--today", DAY)
    register = json.loads((bare / f"docs/seo/runs/{DAY}/lists/findings.json").read_text())
    assert not any(f["message"].startswith("paths.local_rules") for f in register["findings"])


def test_empty_approvals_are_an_info_decision(copy_fixture, env):
    root = copy_fixture("programmatic-recovery")
    put(root, "docs/seo/approvals.toml", "# none yet\n")
    cli(root, env, "baseline", "start", "--today", DAY)
    cli(root, env, "baseline", "collect", "--today", DAY)
    register = json.loads((root / f"docs/seo/runs/{DAY}/lists/findings.json").read_text())
    found = [f for f in register["findings"] if f["message"].startswith("paths.approvals")]
    assert [(f["level"], f["kind"], f["catalog_id"]) for f in found] == \
        [("info", "decision", "PRC-07")]


def test_setup_says_which_new_files_are_empty(tmp_path, env):
    answers = {"name": "sample", "url": "https://www.example.com", "hosts": ["www.example.com"],
               "stage": "prelaunch"}
    put(tmp_path, "answers.json", json.dumps(answers))
    put(tmp_path, "site/keep.txt")
    printed = cli(tmp_path / "site", env, "setup", "write", "--answers", "../answers.json")
    for name in ("rules.md", "facts.md"):
        assert f"{name}: empty: fill it before the baseline" in printed
    assert "approvals.toml: holds no approval record" in printed
    assert all(rolestate.state(load(tmp_path / "site"), r) == "template"
               for r in ("local_rules", "facts", "approvals", "plan"))
    put(tmp_path, "other/keep.txt")
    printed = cli(tmp_path / "other", env, "setup", "adopt", "--create-missing", "--write",
                  "--name", "sample", "--url", "https://www.example.com", "--stage", "prelaunch",
                  "--base-branch", "main")
    assert "rules.md: empty: fill it before the baseline" in printed
    assert "facts.md: empty: fill it before the baseline" in printed


SITE_FILES = {
    "types/seo/indexNow.ts": "keep",
    "frontend/src/lib/seo/indexRobots.ts": "keep",
    "frontend/src/lib/seo/schemas/faq.ts": "keep",
    "frontend/e2e/seo/sitemaps.spec.ts": "keep",
    "types/seo/indexPolicy.ts": "adapter",
    "seo/gsc.ts": "keep",   # outside the source roots, but the application imports it
    "scripts/seo/gsc-performance.ts": "replace",
    ".claude/skills/seo-weekly/SKILL.md": "replace",
}


def test_site_source_is_never_replace(tmp_path):
    for name in SITE_FILES:
        put(tmp_path, name, "---\nname: seo-weekly\n---\n" if name.endswith(".md")
            else "export const x = 1\n")
    put(tmp_path, "src/app/page.ts", "import { x } from '../../seo/gsc'\n")
    items = {i["path"]: i for i in migrate.harness(tmp_path)["items"]}
    assert {path: items[path]["verdict"] for path in SITE_FILES} == SITE_FILES
    assert items["types/seo/indexNow.ts"]["reason"] == \
        "site source: `indexnow ping` checks what it produces, it does not replace it"
    assert items["types/seo/indexPolicy.ts"]["reason"].startswith(
        "site source that holds what the index_policy port asks for")
    assert items["frontend/src/lib/seo/schemas/faq.ts"]["reason"] == "site source"
    assert not any(i["verdict"] == "review" for i in items.values())


def test_harness_text_collapses_site_source_and_lists_missing_ports(bare, env):
    for number in range(4):
        put(bare, f"frontend/src/lib/seo/part{number}.ts")
    put(bare, "scripts/seo/crawler-logs.py")
    printed = cli(bare, env, "migrate", "harness")
    assert "keep     4 site source file(s) under frontend/src/lib/seo/" in printed
    assert "part0.ts" not in printed
    assert "Ports with no adapter" in printed and "no candidate found" in printed
    document = json.loads(cli(bare, env, "--json", "migrate", "harness", "--save", "--today", DAY))
    assert sum(i["path"].startswith("frontend/") for i in document["items"]) == 4
    saved = json.loads((bare / f"docs/seo/runs/{DAY}/lists/harness.json").read_text())
    found = {p["port"]: p for p in saved["ports"]}
    assert found["crawler_summary"]["candidates"] == ["scripts/seo/crawler-logs.py"]
    assert found["live_check"]["candidates"] == ["scripts/seo/live_check.py"]
    assert "not read (no usable contract)" in "\n".join(
        migrate.report_lines(migrate.harness(bare / "frontend")))


def test_fixtures_have_no_failed_check_and_no_empty_role():
    for name in ("programmatic-recovery", "content-locales", "prelaunch"):
        resolved = resolve(None, PLUGIN_ROOT / "fixtures" / name)
        checks = doctor.run(resolved, extra={"today": DAY})
        assert not [c for c in checks if c.status == "fail"], name
        # A prelaunch project grants nothing in advance.
        assert rolestate.empty(resolved.contract) == (["approvals"] if name == "prelaunch"
                                                      else []), name
