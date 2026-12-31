"""Doctor checks and the extension point."""

from __future__ import annotations

import json
import sys
import types

import pytest

from creo_seo import doctor, doctor_checks, resolver
from conftest import fixture_path, run_cli


def checks_for(project, **options):
    return {c.id: c for c in doctor.run(resolver.resolve(cwd=project), **options)}


def edit(project, old, new, name=".creo/seo.toml"):
    path = project / name
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_missing_mapped_file_fails_and_optional_one_warns(copy_fixture):
    project = copy_fixture("content-locales")
    (project / "docs" / "seo" / "facts.md").unlink()
    edit(project, "[paths]", '[paths]\ndrafts_dir = "docs/seo/drafts"')
    found = checks_for(project)
    assert found["paths.facts"].status == "fail"
    assert "facts.md" in found["paths.facts"].message
    assert found["paths.drafts_dir"].status == "warn"


def test_wrong_kind_of_path_fails(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, 'ledgers_dir = "docs/seo/ledgers"', 'ledgers_dir = "docs/seo/PLAN.md"')
    assert checks_for(project)["paths.ledgers_dir"].status == "fail"


@pytest.mark.parametrize("command", [
    "no-such-program-xyz --run", "scripts/nothing.sh", "python3 scripts/seo/nothing.py", "'unclosed",
])
def test_adapter_that_cannot_start(copy_fixture, command):
    project = copy_fixture("content-locales")
    edit(project, 'live_check = "python3 scripts/seo/live_check.py"', f'live_check = "{command}"')
    check = checks_for(project)["adapter.live_check"]
    assert check.status == "fail" and "adapters.live_check" in check.message


def test_capability_matrix_and_level():
    found = checks_for(fixture_path("content-locales"))
    detail = found["capabilities"].detail
    assert "search_performance: declared, access api" in detail
    assert "links: not declared" in detail
    assert len(detail) == 15
    assert found["conformance"].message.endswith("C1")
    assert checks_for(fixture_path("programmatic-recovery"))["conformance"].message.endswith("C3")


def test_level_c0_when_weekly_parts_are_missing(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, '[adapters]\nlive_check = "python3 scripts/seo/live_check.py"\n', "")
    check = checks_for(project)["conformance"]
    assert check.message.endswith("C0") and "adapters.live_check" in check.detail[0]


def test_probe_valid_adapters():
    pytest.importorskip("creo_seo.envelope")
    found = checks_for(fixture_path("programmatic-recovery"), probe=True)
    probes = {k: v.status for k, v in found.items() if k.startswith("probe.")}
    assert probes == {f"probe.{p}": "ok" for p in ("family_counts", "index_policy", "live_check", "outcomes")}


@pytest.mark.parametrize("body, status", [
    ("print('not json')\n", "fail"),
    ("import sys\nsys.exit(1)\n", "fail"),
    ("import sys\nprint('database is down', file=sys.stderr)\nsys.exit(3)\n", "warn"),
])
def test_probe_bad_adapter(copy_fixture, body, status):
    pytest.importorskip("creo_seo.envelope")
    project = copy_fixture("content-locales")
    (project / "scripts" / "seo" / "live_check.py").write_text(body)
    assert checks_for(project, probe=True)["probe.live_check"].status == status


def test_extension_modules_are_run_and_crashes_reported(monkeypatch, tmp_path):
    (tmp_path / "zz_extra.py").write_text(
        "from creo_seo.doctor import Check\n"
        "def checks(resolved, options):\n"
        "    return [Check('extra.one', 'ok', f\"probe={options['probe']} k={options['k']}\")]\n")
    (tmp_path / "zz_broken.py").write_text("def checks(resolved, options):\n    raise RuntimeError('boom')\n")
    monkeypatch.setattr(doctor_checks, "__path__", [str(tmp_path)])
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    try:
        found = checks_for(fixture_path("prelaunch"), extra={"k": 1})
    finally:
        for name in ("zz_extra", "zz_broken"):
            sys.modules.pop(f"creo_seo.doctor_checks.{name}", None)
    assert found["extra.one"].message == "probe=False k=1"
    assert found["doctor_checks.zz_broken"].status == "fail"


def test_clamped_values_show_up(copy_fixture):
    project = copy_fixture("content-locales")
    edit(project, "changes_per_run = 2", "changes_per_run = 2\nhold_weeks = 1")
    assert checks_for(project)["contract.clamped"].status == "warn"


def test_doctor_cli(copy_fixture):
    project = copy_fixture("prelaunch")
    code, out, _ = run_cli(["doctor", "--json"], cwd=project)
    assert code == 0 and json.loads(out)["ok"] is True
    (project / "config" / "no-fetch.txt").unlink()
    code, out, _ = run_cli(["doctor"], cwd=project)
    assert code == 1
    assert "[fail] paths.no_fetch_file" in out and "Loaded files:" in out


def test_public_conformance(copy_fixture):
    project = copy_fixture("programmatic-recovery")
    resolved = resolver.resolve(cwd=project)
    found = doctor.conformance(resolved)
    check = next(c for c in doctor.run(resolved) if c.id == "conformance")
    assert check.message == f"conformance level {found['level']}"
    assert int(found["next_level"][1]) == int(found["level"][1]) + 1
    assert found["needs"] and found["needs"] == found["gaps"][found["next_level"]]
