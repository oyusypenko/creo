"""migrate harness: the project's own SEO tooling, with a verdict each."""

from __future__ import annotations

import json

from conftest import run_cli


def put(root, name: str, text: str = "x = 1\n") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def tooling(root) -> None:
    put(root, "scripts/seo/gsc_pull.py")
    put(root, "scripts/submit_indexnow.sh")
    put(root, "scripts/seo/funnel_report.py")
    put(root, "scripts/seo/validate_meta.py")
    put(root, "scripts/rank_something.py")
    put(root, "src/app/sitemap.ts")  # site source, not tooling
    put(root, ".claude/skills/seo-weekly/SKILL.md", "---\nname: seo-weekly\n---\n")
    put(root, ".claude/skills/seo-rules/SKILL.md", "---\nname: seo-rules\n---\n")
    put(root, ".claude/agents/reporter.md",
        "---\nname: reporter\ndescription: Reads Search Console numbers\n---\n")
    put(root, ".claude/agents/geography.md", "---\ndescription: Maps and places\n---\n")
    put(root, ".github/workflows/pull.yml", "run: python3 scripts/seo/gsc_pull.py\n")
    put(root, "package.json", json.dumps({"scripts": {
        "seo:ping": "bash scripts/submit_indexnow.sh", "build": "next build"}}))
    put(root, ".claude/scheduled-tasks/seo-weekly/SKILL.md", "Weekly SEO run\n")


def test_verdicts(tmp_path):
    tooling(tmp_path)
    before = sorted(p for p in tmp_path.rglob("*"))
    code, out, err = run_cli(["--json", "--cwd", str(tmp_path), "migrate", "harness"])
    assert code == 0, err
    verdicts = {i["path"]: i["verdict"] for i in json.loads(out)["items"]}
    assert verdicts == {
        "scripts/seo/gsc_pull.py": "replace",
        "scripts/submit_indexnow.sh": "replace",
        "scripts/seo/funnel_report.py": "adapter",
        "scripts/seo/validate_meta.py": "keep",
        "scripts/rank_something.py": "review",
        ".claude/skills/seo-weekly/SKILL.md": "replace",
        ".claude/skills/seo-rules/SKILL.md": "keep",
        ".claude/agents/reporter.md": "review",
        ".claude/scheduled-tasks/seo-weekly/SKILL.md": "replace",
        ".github/workflows/pull.yml": "replace",
        "package.json scripts.seo:ping": "replace",
    }
    levels = {f["evidence"]: f["level"] for f in json.loads(out)["findings"]}
    assert levels["scripts/seo/funnel_report.py"] == "warn"
    assert levels["scripts/seo/validate_meta.py"] == "info"
    assert sorted(p for p in tmp_path.rglob("*")) == before  # nothing written or removed
    assert run_cli(["--cwd", str(tmp_path), "migrate", "harness", "--save"])[0] == 2


def test_files_the_contract_names_are_never_replace_and_save_feeds_the_baseline(copy_fixture,
                                                                               tmp_path):
    root = copy_fixture("programmatic-recovery")
    env = {"CREO_SEO_HOME": str(tmp_path / "home")}
    put(root, "scripts/seo/gsc_pull.py")
    cwd = ["--cwd", str(root)]
    code, out, err = run_cli([*cwd, "--json", "migrate", "harness", "--save", "--today",
                              "2027-01-04"], env=env)
    assert code == 0, err
    items = {i["path"]: i for i in json.loads(out)["items"]}
    assert items["scripts/seo/live_check.py"]["verdict"] == "keep"
    assert "live_check adapter" in items["scripts/seo/live_check.py"]["reason"]
    saved = json.loads((root / "docs/seo/runs/2027-01-04/lists/harness.json").read_text())
    assert saved["findings"]
    assert run_cli([*cwd, "baseline", "start", "--today", "2027-01-04"], env=env)[0] == 0
    assert run_cli([*cwd, "baseline", "step", "harness", "--status", "done", "--today",
                    "2027-01-04"], env=env)[0] == 0
    code, out, err = run_cli([*cwd, "--json", "baseline", "collect", "--today", "2027-01-04"],
                             env=env)
    assert code == 0, err
    found = [f for f in json.loads(out)["findings"] if f["step"] == "harness"]
    assert len(found) == len(saved["findings"]) and {f["kind"] for f in found} == {"harness"}
