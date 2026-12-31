"""setup adopt: map existing files where they are; move and edit nothing."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from conftest import run_cli
from creo_seo import doctor, setup_adopt
from creo_seo.resolver import resolve

PROJECTS = Path(__file__).parent / "data" / "projects"


def tree_hash(root: Path) -> str:
    """Hash of every file and folder outside .creo/."""
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if ".creo" in relative.parts:
            continue
        digest.update(relative.as_posix().encode() + b"\0")
        if path.is_file():
            digest.update(path.read_bytes() + b"\0")
    return digest.hexdigest()


@pytest.fixture
def project(tmp_path):
    root = Path(shutil.copytree(PROJECTS / "scattered", tmp_path / "scattered"))
    # Written here because repositories usually ignore .claude/ folders.
    skill = root / ".claude" / "skills" / "shop-seo" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: shop-seo\ndescription: sample\n---\n")
    return root


def failures(root: Path) -> list[str]:
    return [f"{c.id}: {c.message} {c.detail}" for c in doctor.run(resolve(cwd=root)) if c.status == "fail"]


def test_written_contract_passes_doctor_without_moving_a_file(project):
    before = tree_hash(project)
    proposal = setup_adopt.propose(project)
    assert {r: m["path"] for r, m in proposal["mapping"].items()} == {
        "plan": "notes/seo/roadmap.md", "history": "notes/seo/changelog.md",
        "as_built": "notes/seo/as-built.md", "run_record": "data/seo/kpi.csv",
        "runs_dir": "data/seo", "facts": "notes/seo/site-facts.md",
        "local_rules": "notes/seo/seo-rules.md", "approvals": "notes/seo/owner-approvals.toml",
        "ledgers_dir": "notes/seo/ledgers"}
    assert "prompt_panel" in proposal["missing_roles"]
    assert setup_adopt.write(proposal) == [str(project / ".creo" / "seo.toml")]
    assert tree_hash(project) == before
    assert failures(project) == []
    assert resolve(cwd=project).contract.url == "https://www.example.org"


def test_duplicates_go_aheads_and_scripts_are_listed(project):
    proposal = setup_adopt.propose(project)
    assert [d["path"] for d in proposal["duplicates"]] == [".claude/skills/shop-seo/"]
    quoted = {(g["file"], g["line"]) for g in proposal["go_aheads"]}
    assert ("notes/seo/roadmap.md", 5) in quoted and ("notes/seo/roadmap.md", 9) in quoted
    assert proposal["adapter_scripts"][0]["port"] == "live_check"
    assert '# live_check = "python3 scripts/seo/live_check.py"' in proposal["contract"]
    assert any("site.stage" in item for item in proposal["to_confirm"])


def test_files_in_another_format_are_not_mapped(project):
    (project / "data/seo/kpi.csv").write_text("date,clicks\n2026-12-07,4\n")
    (project / "notes/seo/ledgers/changes.jsonl").write_text('{"url": "x"}\n')
    proposal = setup_adopt.propose(project)
    assert {"run_record", "ledgers_dir"} <= set(proposal["missing_roles"])
    assert any("standard columns first" in note for note in proposal["notes"])


def test_an_existing_contract_is_not_overwritten(project):
    setup_adopt.write(setup_adopt.propose(project))
    contract = project / ".creo" / "seo.toml"
    contract.write_text("mine\n")
    code, _, err = run_cli(["setup", "adopt", str(project), "--write"])
    assert code == 1 and "already exists" in err
    assert contract.read_text() == "mine\n"


def test_preview_writes_nothing(project):
    code, out, err = run_cli(["--json", "setup", "adopt", str(project)])
    assert code == 0, err
    assert json.loads(out)["written"] == []
    assert not (project / ".creo").exists()


def test_pointer_puts_the_contract_in_the_application_folder(tmp_path, project):
    parent = tmp_path / "parent"
    parent.mkdir()
    shutil.move(str(project), parent / "app")
    before = tree_hash(parent / "app")
    proposal = setup_adopt.propose(parent, pointer_to="app/.creo/seo.toml")
    written = setup_adopt.write(proposal)
    assert written == [str(parent / "app/.creo/seo.toml"), str(parent / ".creo/pointer.toml")]
    assert tree_hash(parent / "app") == before
    assert failures(parent) == []
    with pytest.raises(setup_adopt.Refused):
        setup_adopt.propose(parent, pointer_to="../outside/seo.toml")


def test_without_a_host_the_url_must_be_given(tmp_path):
    root = tmp_path / "bare"
    root.mkdir()
    code, _, err = run_cli(["setup", "adopt", str(root), "--write"])
    assert code == 2 and "--url" in err
    code, _, err = run_cli(["setup", "adopt", str(root), "--write", "--url", "https://www.example.com"])
    assert code == 0, err
    assert failures(root) == []


def test_older_toolkit_locations_are_recognised(tmp_path):
    for name, text in {
        ".claude/reports/seo/CHANGELOG.md": "# SEO changelog\n",
        ".claude/reports/seo/seo-plan-20260101.md": "# SEO plan\n",
        ".claude/reports/seo/seo-plan-20260301.md": "# SEO plan\n",
        "seo-autofix-ledger.json": '{"entries": []}',
        "seo-site-config.json": '{"target_domain": "example.test"}',
    }.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    proposal = setup_adopt.propose(tmp_path)
    paths = {r: m["path"] for r, m in proposal["mapping"].items()}
    assert paths["history"] == ".claude/reports/seo/CHANGELOG.md"
    assert paths["plan"] == ".claude/reports/seo/seo-plan-20260301.md"
    assert paths["runs_dir"] == ".claude/reports/seo"
    assert {"seo-autofix-ledger.json", "seo-site-config.json"} <= {d["path"] for d in proposal["duplicates"]}
    assert 'url = "https://example.test"' in proposal["contract"]


@pytest.fixture
def partial(tmp_path):
    """A project that has only a plan and a history."""
    root = tmp_path / "partial"
    (root / "notes/seo").mkdir(parents=True)
    (root / "notes/seo/plan.md").write_text("# SEO plan\n")
    (root / "notes/seo/history.md").write_text("# SEO history\n")
    return root


ADOPT = ["--url", "https://www.example.com", "--stage", "launch", "--write"]


def test_create_missing_makes_the_rest_and_doctor_passes(partial):
    code, out, err = run_cli(["--json", "setup", "adopt", str(partial), *ADOPT, "--create-missing"])
    assert code == 0, err
    created = {str(Path(p).relative_to(partial)) for p in json.loads(out)["written"]}
    assert created == {".creo/seo.toml", *(f"docs/seo/{n}" for n in (
        "README.md", "runs/weekly.csv", "facts.md", "rules.md", "approvals.toml",
        "ledgers/changes.jsonl", "ledgers/console-actions.jsonl", "ledgers/action-items.jsonl",
        "ledgers/daily.jsonl",
        "ACTION-PLAN.md"))}
    contract = resolve(cwd=partial).contract
    assert contract.role_path("plan") == partial / "notes/seo/plan.md"
    assert contract.role_path("facts") == partial / "docs/seo/facts.md"
    assert "## To confirm" in (partial / "docs/seo/facts.md").read_text()
    assert failures(partial) == []


def test_create_missing_never_overwrites(partial):
    (partial / "docs/seo").mkdir(parents=True)
    (partial / "docs/seo/rules.md").mkdir()
    code, _, err = run_cli(["setup", "adopt", str(partial), *ADOPT, "--create-missing"])
    assert code == 1 and "refusing to overwrite" in err
    assert not (partial / ".creo").exists() and not (partial / "docs/seo/facts.md").exists()


def test_without_the_option_only_the_contract_is_written(partial):
    code, out, _ = run_cli(["--json", "setup", "adopt", str(partial), *ADOPT])
    assert code == 0 and len(json.loads(out)["written"]) == 1
    assert not (partial / "docs").exists()
