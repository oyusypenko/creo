"""migrate status | propose: preview first, create only, never move."""

from __future__ import annotations

import json

from conftest import run_cli
from creo_seo import migrate


def old_layout(root):
    files = {
        ".claude/project-config.md": "project_id: old-sample\nproject_url: https://www.example.com\n",
        ".claude/skills/creo-seo/creo-seo-old-sample.md": "# SEO profile\n",
        ".claude/reports/seo/CHANGELOG.md": "# SEO changelog\n",
    }
    for name, text in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return files


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_status_lists_only_what_applies(tmp_path):
    assert migrate.status(tmp_path)[0]["applies"] is False
    old_layout(tmp_path)
    assert migrate.status(tmp_path)[0]["applies"] is True


def test_propose_previews_and_apply_only_creates(tmp_path):
    old_layout(tmp_path)
    before = snapshot(tmp_path)
    code, out, err = run_cli(["migrate", "propose"], cwd=tmp_path)
    assert code == 0, err
    assert "+++ b/.creo/seo.toml" in out and "Nothing was written" in out
    assert snapshot(tmp_path) == before

    code, out, err = run_cli(["--json", "migrate", "propose", "--apply"], cwd=tmp_path)
    assert code == 0, err
    result = json.loads(out)["migrations"][0]
    assert {"role": "history", "path": ".claude/reports/seo/CHANGELOG.md",
            "action": "mapped where it is"} in result["file_mappings"]
    after = snapshot(tmp_path)
    assert set(after) - set(before) == {".creo/seo.toml"}
    assert all(after[name] == data for name, data in before.items())
    assert run_cli(["doctor"], cwd=tmp_path)[0] == 0
    assert migrate.status(tmp_path)[0]["applies"] is False


def test_nothing_applies(tmp_path):
    code, out, _ = run_cli(["migrate", "propose"], cwd=tmp_path)
    assert code == 0 and "No migration applies" in out
