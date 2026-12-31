"""The command line: global options, exit codes, output."""

from __future__ import annotations

import json

import pytest

from creo_seo import __version__, cli
from conftest import fixture_path, local_server, run_cli


@pytest.mark.parametrize("args", [["--json", "version"], ["version", "--json"]])
def test_version(args):
    code, out, _ = run_cli(args)
    assert code == 0
    assert json.loads(out) == {"version": __version__, "schemas": [1]}


def test_resolve_json_lists_loaded_files_and_effective_values():
    project = fixture_path("programmatic-recovery")
    code, out, err = run_cli(["resolve", "--json"], cwd=project)
    assert (code, err) == (0, "")
    data = json.loads(out)
    assert data["effective"]["policy"]["hold_weeks"] == 4
    assert str(project / ".creo" / "seo.toml") in data["loaded_files"]
    assert data["site"]["stage"] == "recovery"


@pytest.mark.parametrize("option", ["--cwd", "--contract"])
def test_text_output_with_explicit_location(tmp_path, option):
    project = fixture_path("content-locales")
    target = project if option == "--cwd" else project / ".creo" / "seo.toml"
    code, out, _ = run_cli(["resolve", f"{option}={target}"], cwd=tmp_path)
    assert code == 0
    assert "Loaded files:" in out and "changes_per_run = 2" in out


def test_no_contract_is_exit_2(tmp_path):
    for command in ("resolve", "doctor"):
        code, out, err = run_cli([command], cwd=tmp_path)
        assert (code, out) == (2, "")
        assert "No SEO contract found" in err


def test_broken_contract_is_exit_2_with_field(copy_fixture):
    project = copy_fixture("prelaunch")
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace('stage = "prelaunch"', 'stage = "soon"'))
    code, _, err = run_cli(["resolve"], cwd=project)
    assert code == 2
    assert str(path) in err and "site.stage" in err and "prelaunch, launch" in err


def test_engine_mismatch_is_exit_1(copy_fixture):
    project = copy_fixture("content-locales")
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace('">=2.0, <3.0"', '">=9.0"'))
    assert run_cli(["resolve"], cwd=project)[0] == 1
    assert run_cli(["doctor"], cwd=project)[0] == 1


@pytest.mark.parametrize("args", [[], ["no-such-command"], ["resolve", "--contract"]])
def test_usage_errors_are_exit_2(args):
    assert run_cli(args)[0] == 2


def test_main_returns_codes(capsys):
    assert cli.main(["version"]) == 0
    assert cli.main(["--help"]) == 0
    capsys.readouterr()


def test_local_server_serves_a_fixture_site():
    from urllib.request import urlopen
    with local_server(fixture_path("prelaunch") / "site") as base:
        with urlopen(f"{base}/robots.txt", timeout=5) as reply:
            assert b"Disallow: /" in reply.read()
