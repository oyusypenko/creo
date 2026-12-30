"""Loading and validating .creo/seo.toml."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from creo_seo import contract
from conftest import fixture_path

BASE = """
schema = 1
engine = ">=2.0, <3.0"
[site]
name = "sample"
url = "https://www.example.com"
hosts = ["www.example.com"]
stage = "growth"
[repo]
base_branch = "main"
[paths]
plan = "docs/PLAN.md"
[sources.search_performance]
access = "browser"
"""


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / ".creo" / "seo.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def error_paths(tmp_path: Path, text: str) -> dict[str, str]:
    with pytest.raises(contract.ContractError) as caught:
        contract.load(write(tmp_path, text))
    assert str(tmp_path) in str(caught.value)
    return {p.path: p.message for p in caught.value.problems if p.level == "error"}


def test_base_is_valid(tmp_path):
    loaded, warnings = contract.load(write(tmp_path, BASE))
    assert warnings == []
    assert loaded.root == tmp_path
    assert loaded.role_path("plan") == tmp_path / "docs" / "PLAN.md"
    assert loaded.role_path("facts") is None
    assert loaded.role_paths("facts") == []


@pytest.mark.parametrize("old, new, path", [
    ('stage = "growth"', 'stage = "mature"', "site.stage"),
    ('name = "sample"', "", "site.name"),
    ('[repo]\nbase_branch = "main"', "[repo]", "repo.base_branch"),
    ("schema = 1", "", "schema"),
    ('hosts = ["www.example.com"]', 'hosts = "www.example.com"', "site.hosts"),
    ('hosts = ["www.example.com"]', 'hosts = ["https://www.example.com"]', "site.hosts[0]"),
    ('base_branch = "main"', 'base_branch = "main"\nintegrate = "merge"', "repo.integrate"),
    ('access = "browser"', 'access = "scrape"', "sources.search_performance.access"),
    ('engine = ">=2.0, <3.0"', 'engine = "two or later"', "engine"),
])
def test_broken_field_is_named(tmp_path, old, new, path):
    assert path in error_paths(tmp_path, BASE.replace(old, new))


def test_unsupported_schema_names_the_supported_ones(tmp_path):
    found = error_paths(tmp_path, BASE.replace("schema = 1", "schema = 9"))
    assert "supports: 1" in found["schema"]


def test_invalid_toml_and_missing_file(tmp_path):
    assert "not valid TOML" in error_paths(tmp_path, "schema = = 1")[""]
    with pytest.raises(contract.ContractError, match="cannot read"):
        contract.load(tmp_path / "nothing.toml")


def test_unknown_fields_are_warnings(tmp_path):
    text = BASE.replace('stage = "growth"', 'stage = "growth"\nmascot = "owl"') + "\n[extra]\na = 1\n"
    _, warnings = contract.load(write(tmp_path, text))
    assert sorted(p.path for p in warnings) == ["extra", "site.mascot"]


@pytest.mark.parametrize("modules", ['["programmatic"]'])
def test_programmatic_needs_families(tmp_path, modules):
    text = BASE.replace('stage = "growth"', f'stage = "growth"\nmodules = {modules}')
    assert "families" in error_paths(tmp_path, text)


def test_search_source_rule(tmp_path):
    bare = BASE.replace('[sources.search_performance]\naccess = "browser"\n', "")
    assert "sources" in error_paths(tmp_path, bare)
    assert "sources" in error_paths(tmp_path, BASE.replace('access = "browser"', 'access = "none"'))
    contract.load(write(tmp_path, bare.replace('"growth"', '"prelaunch"')))
    contract.load(write(tmp_path, bare + '[sources.bing_performance]\naccess = "csv"\n'))


def test_command_integration_needs_land(tmp_path):
    text = BASE.replace('base_branch = "main"', 'base_branch = "main"\nintegrate = "command"')
    assert "repo.commands.land" in error_paths(tmp_path, text)
    contract.load(write(tmp_path, text.replace("[paths]", '[repo.commands]\nland = "bin/land {branch}"\n[paths]')))


@pytest.mark.parametrize("url", ["http://169.254.169.254/", "https://www.example.com",
                                 "http://10.0.0.5:3000", "file:///etc/hosts"])
def test_local_url_must_be_loopback(tmp_path, url):
    text = BASE.replace("[paths]", f'[repo.commands]\nlocal_url = "{url}"\n[paths]')
    assert "repo.commands.local_url" in error_paths(tmp_path, text)


def test_family_pattern_and_duplicate_id(tmp_path):
    text = BASE + '\n[[families]]\nid = "a"\nkind = "record"\npattern = "^/(x"\n[[families]]\nid = "a"\nkind = "hub"\n'
    found = error_paths(tmp_path, text)
    assert "families[0].pattern" in found and "families[1].id" in found


def test_paused_needs_reason_and_date(tmp_path):
    found = error_paths(tmp_path, BASE + "\n[schedule]\npaused = true\n")
    assert {"schedule.paused_reason", "schedule.paused_date"} <= set(found)
    loaded, _ = contract.load(write(
        tmp_path, BASE + '\n[schedule]\npaused = true\npaused_reason = "freeze"\npaused_date = 2026-01-02\n'))
    assert loaded.schedule["paused_date"] == "2026-01-02"


def test_funnel_primary_must_be_a_step(tmp_path):
    text = BASE + '\n[funnel]\nprimary = "paid"\nsteps = [{ id = "visit" }]\n'
    assert "funnel.primary" in error_paths(tmp_path, text)


@pytest.mark.parametrize("value", ["/etc/passwd", "../outside.md", "docs/../../x", "C:\\\\x", "~/x"])
def test_paths_stay_inside_the_root(tmp_path, value):
    assert "paths.plan" in error_paths(tmp_path, BASE.replace('"docs/PLAN.md"', f'"{value}"'))


def test_link_leading_outside_is_refused(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    (project / "docs").symlink_to(tmp_path)
    assert "paths.plan" in error_paths(project, BASE)


def test_no_fetch_file_follows_the_path_rule(tmp_path):
    assert "policy.no_fetch_file" in error_paths(tmp_path, BASE + '\n[policy]\nno_fetch_file = "/etc/x"\n')


@pytest.mark.parametrize("extra, path", [
    ('[stats]\nspec = 1\nendpoint = "https://a.example.com/v1"\ntoken_env = "sk-live-abc123"', "stats.token_env"),
    ('[sources.links]\naccess = "api"\napi_key = "abcd1234efgh"', "sources.links.api_key"),
    ('[sources.links]\naccess = "api"\npassword = "Hunter22"', "sources.links.password"),
    ('[sources.links]\naccess = "api"\nsite = "https://u:pw@example.com/"', "sources.links.site"),
    ('[adapters]\nlive_check = "curl https://example.com/?key=abc123"', "adapters.live_check"),
])
def test_secret_looking_values_are_errors_and_not_echoed(tmp_path, extra, path):
    found = error_paths(tmp_path, BASE + "\n" + extra + "\n")
    assert path in found
    with pytest.raises(contract.ContractError) as caught:
        contract.load(tmp_path / ".creo" / "seo.toml")
    for secret in ("sk-live-abc123", "abcd1234efgh", "Hunter22", "abc123"):
        assert secret not in str(caught.value)


def test_environment_variable_name_is_accepted(tmp_path):
    contract.load(write(tmp_path, BASE + '\n[sources.links]\naccess = "api"\napi_key = "LINKS_API_KEY"\n'))


def test_accessors():
    loaded, _ = contract.load(fixture_path("programmatic-recovery") / ".creo" / "seo.toml")
    assert loaded.has_module("edge") and not loaded.has_module("claims")
    assert loaded.family_for("https://www.example.com/parts/bolt-m6/?x=1").id == "parts"
    assert loaded.family_for("guides/a/").id == "guides"
    assert loaded.family_for("/nothing") is None
    assert loaded.source("links") is None
    assert loaded.source("outcomes") == {"access": "command"}
    assert loaded.adapter("live_check").startswith("python3")
    assert loaded.adapter("crawler_summary") is None
    assert loaded.policy("request_indexing_per_run") == 5
    assert loaded.alarm("indexed_drop_week") == 0.15
    assert loaded.alarm("missing", 7) == 7
    assert loaded.disabled_checks == {}


def test_disabled_checks_and_list_roles(tmp_path):
    text = (BASE.replace('plan = "docs/PLAN.md"', 'product_context = ["a.md", "b.md"]')
            + '\n[[checks.disabled]]\nid = "CNT-06"\nreason = "none here"\ndate = 2026-01-02\n')
    loaded, _ = contract.load(write(tmp_path, text))
    assert loaded.disabled_checks == {"CNT-06": "none here"}
    assert [p.name for p in loaded.role_paths("product_context")] == ["a.md", "b.md"]
    assert loaded.role_path("product_context").name == "a.md"


def test_every_documented_example_field_is_known(tmp_path):
    """The example in the specification loads without a warning."""
    spec = Path(__file__).resolve().parents[1] / "docs" / "PROJECT-CONTRACT.md"
    if not spec.is_file():
        pytest.skip("specification is not part of an installed plugin")
    example = re.search(r"## 2\. Example\n\n```toml\n(.*?)```", spec.read_text(encoding="utf-8"), re.S)[1]
    _, warnings = contract.load(write(tmp_path, example))
    assert warnings == []


def test_optional_fields_of_the_later_modules_are_known(copy_fixture):
    from creo_seo import resolver
    project = copy_fixture("programmatic-recovery")
    path = project / ".creo" / "seo.toml"
    text = path.read_text().replace("[policy]\n", "[policy]\nverdict_min_effect = 0.2\n")
    text = text.replace("[alarms]\n", "[alarms]\nconversions_drop = 0.4\n")
    text = text.replace("[adapters]\n", '[adapters]\nanalytics = "python3 scripts/seo/outcomes.py"\n')
    text += ('\n[sources.indexnow]\naccess = "api"\nkey_env = "INDEXNOW_KEY"\n'
             'key_location = "https://www.example.com/k.txt"\n'
             '\n[sources.ai_panel]\naccess = "provider"\ncommand = "python3 panel.py"\n'
             '\n[sources.links]\naccess = "api"\nbrand_terms = ["partsbin"]\n')
    path.write_text(text)
    resolved = resolver.resolve(cwd=project)
    assert resolved.warnings == []
    assert resolved.effective["policy"]["verdict_min_effect"] == 0.2
    assert resolved.effective["alarms"]["conversions_drop"] == 0.4
    path.write_text(text.replace('verdict_min_effect = 0.2', 'verdict_min_effect = 2'))
    with pytest.raises(contract.ContractError):
        resolver.resolve(cwd=project)
    path.write_text(text.replace('access = "api"\nbrand_terms', 'access = "provider"\nbrand_terms'))
    with pytest.raises(contract.ContractError):
        resolver.resolve(cwd=project)


def test_ai_crawler_choice_and_web_vitals_source(tmp_path):
    extra = ('[policy.ai_crawlers]\ntraining = "block"\n'
             '[sources.web_vitals]\naccess = "api"\nkey_env = "SAMPLE_KEY"\n')
    _, warnings = contract.load(write(tmp_path, BASE + extra))
    assert warnings == []
    assert "policy.ai_crawlers.training" in error_paths(
        tmp_path, BASE + '[policy.ai_crawlers]\ntraining = "maybe"\n')
