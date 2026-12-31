"""setup write (fresh mode) and setup schedule-template."""

from __future__ import annotations

import json
from datetime import date

import pytest

from conftest import run_cli
from creo_seo import doctor, setup_adopt, setup_write
from creo_seo.resolver import resolve

ANSWERS = {"name": "fresh-sample", "url": "https://www.example.com", "hosts": ["www.example.com"],
           "stage": "launch"}


def failures(root):
    return [f"{c.id}: {c.message}" for c in doctor.run(resolve(cwd=root)) if c.status == "fail"]


def files_of(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def test_fresh_project_passes_doctor(tmp_path):
    created = setup_write.write(tmp_path, setup_write.load_answers(ANSWERS), date(2026, 1, 5))
    assert len(created) == 13 and len(files_of(tmp_path)) == 13
    for name in ("daily", "action-items"):
        assert (tmp_path / f"docs/seo/ledgers/{name}.jsonl").read_text() == ""
    assert failures(tmp_path) == []
    assert "## 2026-01-05" in (tmp_path / "docs/seo/HISTORY.md").read_text()


def test_every_answer_reaches_the_contract(tmp_path):
    answers = {**ANSWERS, "stage": "prelaunch", "locales": ["de", "fr"], "modules": ["programmatic", "locales"],
               "families": [{"id": "items", "kind": "record", "pattern": r"^/items/[^/]+/?$"}],
               "base_branch": "dev", "integrate": "command", "land_command": "true {branch}",
               "docs_folder": "handbook/search"}
    setup_write.write(tmp_path, setup_write.load_answers(answers))
    contract = resolve(cwd=tmp_path).contract
    assert contract.locales == ["de", "fr"] and contract.families[0].pattern == r"^/items/[^/]+/?$"
    assert contract.repo["base_branch"] == "dev" and contract.repo["commands"]["land"] == "true {branch}"
    assert contract.data["paths"]["runs_dir"] == "handbook/search/runs"
    assert contract.source("search_performance") is None
    assert failures(tmp_path) == []


def test_refuses_to_overwrite_and_writes_nothing(tmp_path):
    existing = tmp_path / "docs/seo/facts.md"
    existing.parent.mkdir(parents=True)
    existing.write_text("mine\n")
    with pytest.raises(setup_adopt.Refused):
        setup_write.write(tmp_path, setup_write.load_answers(ANSWERS))
    assert files_of(tmp_path) == ["docs/seo/facts.md"] and existing.read_text() == "mine\n"


@pytest.mark.parametrize("change", [
    {"docs_folder": "../elsewhere"}, {"docs_folder": "/abs"}, {"hosts": "www.example.com"},
    {"colour": "blue"}, {"name": "two\nlines"}, {"stage": "other"}, {"modules": ["programmatic"]},
    {"integrate": "command"},
])
def test_bad_answers_write_nothing(tmp_path, change):
    root = tmp_path / "project"
    root.mkdir()
    with pytest.raises(setup_write.AnswersError):
        setup_write.write(root, setup_write.load_answers({**ANSWERS, **change}))
    assert files_of(tmp_path) == []


def test_command_line(tmp_path):
    (tmp_path / "answers.json").write_text(json.dumps(ANSWERS))
    root = tmp_path / "project"
    root.mkdir()
    args = ["--json", "setup", "write", str(root), "--answers", str(tmp_path / "answers.json")]
    code, out, err = run_cli(args)
    assert code == 0, err
    assert len(json.loads(out)["created"]) == 13
    assert run_cli(args)[0] == 1


def schedule(tmp_path, runner, *kind):
    code, out, err = run_cli(["setup", "schedule-template", "--runner", runner, *kind],
                             cwd=tmp_path)
    assert code == 0, err
    return out


@pytest.mark.parametrize("kind, skill, start", [
    ([], "daily", "daily start --unattended"),
    (["--kind", "daily"], "daily", "daily start --unattended"),
    (["--kind", "weekly"], "weekly", "weekly start --unattended"),
])
def test_desktop_schedule_templates(tmp_path, kind, skill, start):
    body = schedule(tmp_path, "desktop", *kind).split("---\n", 2)[2].strip()
    first, *_, last = body.splitlines()
    assert "unattended" in first and start in first and "never pass `--owner-said`" in first
    assert "export " not in body
    assert last == f"/creo-seo:{skill} --contract .creo/seo.toml"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("kind, cron, commands", [
    ([], "0 7 * * *", (" doctor ", " ops due ", " daily start --unattended ", " daily check ")),
    (["--kind", "weekly"], "0 9 * * 1", (" doctor ", " site verify ")),
])
def test_actions_schedule_templates(tmp_path, kind, cron, commands):
    out = schedule(tmp_path, "actions", *kind)
    text = "\n".join(line for line in out.splitlines() if not line.lstrip().startswith("#"))
    assert 'CREO_SEO_CONTRACT: ".creo/seo.toml"' in text and "contents: read" in text
    assert f'cron: "{cron}"' in text
    for forbidden in ("git commit", "git push", "create-pull-request", "claude", "secrets.", ": write"):
        assert forbidden not in text.lower()
    assert '  CREO_SEO_UNATTENDED: "1"' in text
    assert all(command in text for command in commands)
    assert list(tmp_path.iterdir()) == []
