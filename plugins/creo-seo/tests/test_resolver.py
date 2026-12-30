"""Discovery, precedence and the engine range."""

from __future__ import annotations

import json
import shutil

import pytest

from creo_seo import __version__, resolver
from creo_seo.contract import ContractError
from conftest import PLUGIN_ROOT, fixture_path


def edit(project, old, new):
    path = project / ".creo" / "seo.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_version_matches_the_plugin_manifest():
    manifest = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert __version__ == manifest["version"]


def test_discovery_order(tmp_path, copy_fixture):
    project = copy_fixture("content-locales")
    other = copy_fixture("prelaunch")
    pointer = project / ".creo" / "pointer.toml"
    pointer.write_text(f'contract = "../{other.name}/.creo/seo.toml"\n')
    given = str(other / ".creo" / "seo.toml")
    assert resolver.discover(given, project) == other / ".creo" / "seo.toml"
    assert resolver.discover(None, project) == project / ".creo" / "seo.toml"
    (project / ".creo" / "seo.toml").unlink()
    assert resolver.discover(None, project) == other / ".creo" / "seo.toml"


def test_pointer_from_an_orchestrator_folder(tmp_path, copy_fixture):
    app = copy_fixture("content-locales")
    (tmp_path / ".creo").mkdir()
    (tmp_path / ".creo" / "pointer.toml").write_text(f'contract = "{app.name}/.creo/seo.toml"\n')
    resolved = resolver.resolve(cwd=tmp_path)
    assert resolved.contract.root == app
    assert resolved.loaded_files[0] == tmp_path / ".creo" / "pointer.toml"
    assert resolved.contract.path in resolved.loaded_files


def test_parent_directory_is_never_searched(copy_fixture):
    project = copy_fixture("prelaunch")
    child = project / "site" / "plants"
    with pytest.raises(resolver.ResolveError) as caught:
        resolver.discover(None, child)
    assert str(child / ".creo" / "seo.toml") in caught.value.diagnosis
    assert "Parent directories are not searched" in caught.value.diagnosis


@pytest.mark.parametrize("text, expected", [
    ("contract = 3\n", "contract"),
    ('target = "x"\n', "contract"),
    ('contract = "/abs/seo.toml"\n', "relative"),
    ('contract = "missing/seo.toml"\n', "does not exist"),
    ("contract = \n", "not valid TOML"),
])
def test_broken_pointer(tmp_path, text, expected):
    (tmp_path / ".creo").mkdir()
    (tmp_path / ".creo" / "pointer.toml").write_text(text)
    with pytest.raises(resolver.ResolveError, match=expected):
        resolver.discover(None, tmp_path)


def test_argument_that_does_not_exist(tmp_path):
    with pytest.raises(resolver.ResolveError, match="nope.toml"):
        resolver.discover("nope.toml", tmp_path)


@pytest.mark.parametrize("key, value, used", [
    ("request_indexing_per_run", 50, 5),       # lower: larger is clamped
    ("request_indexing_per_run", 2, 2),        # lower: smaller is kept
    ("template_batch_first", 500, 100),
    ("template_batch_next", 20, 20),
    ("hold_weeks", 2, 4),                      # higher: smaller is clamped
    ("hold_weeks", 8, 8),                      # higher: larger is kept
    ("noindex_lookback_days", 30, 90),
    ("noindex_lookback_days", 180, 180),
    ("template_stop_below_indexed", 0.2, 0.2),  # free
    ("template_stop_below_indexed", 0.9, 0.9),
])
def test_clamping(copy_fixture, key, value, used):
    project = copy_fixture("content-locales")
    edit(project, 'paid_api = "never"', f'paid_api = "never"\n{key} = {value}')
    resolved = resolver.resolve(cwd=project)
    assert resolved.effective["policy"][key] == used
    assert resolved.contract.policy(key) == used
    assert any(key in note for note in resolved.clamped) == (value != used)


def test_alarms_are_free_and_defaulted(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, "[policy]", "[alarms]\nsitemap_move = 0.9\n[policy]")
    resolved = resolver.resolve(cwd=project)
    assert resolved.effective["alarms"]["sitemap_move"] == 0.9
    assert resolved.effective["alarms"]["ai_zero_click_min_impressions"] == 500
    assert resolved.clamped == []


@pytest.mark.parametrize("stage, used", [("growth", 3), ("recovery", 1), ("launch", 1), ("prelaunch", 1)])
def test_changes_per_run_only_in_growth(copy_fixture, stage, used):
    project = copy_fixture("content-locales")
    edit(project, 'stage = "growth"', f'stage = "{stage}"')
    edit(project, "changes_per_run = 2", "changes_per_run = 3")
    resolved = resolver.resolve(cwd=project)
    assert resolved.effective["policy"]["changes_per_run"] == used
    assert bool(resolved.clamped) == (used != 3)


def test_family_hold_cannot_be_shortened(copy_fixture):
    project = copy_fixture("programmatic-recovery")
    edit(project, "hold_weeks = 4\n\n[[families]]", "hold_weeks = 1\n\n[[families]]")
    resolved = resolver.resolve(cwd=project)
    assert resolved.contract.families[0].hold_weeks == 4
    assert "families.parts.hold_weeks" in resolved.clamped[0]


@pytest.mark.parametrize("text, ok", [
    (">=2.0, <3.0", True), (">=2.0.0", True), ("==2", True), (">2.0", False),
    (">=2.1", False), ("<2.0", False), ("!=2.0.0", False), (None, True),
])
def test_engine_range(text, ok):
    assert resolver.engine_satisfies(text, "2.0.0") is ok


def test_engine_mismatch_is_reported(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, 'engine = ">=2.0, <3.0"', 'engine = ">=3.0"')
    assert resolver.resolve(cwd=project).engine_ok is False


def test_broken_contract_raises(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, "schema = 1", "schema = 2")
    with pytest.raises(ContractError, match="supports: 1"):
        resolver.resolve(cwd=project)
