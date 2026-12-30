import json
import shutil
from datetime import date

import pytest

from conftest import PLUGIN_ROOT, run_cli
from creo_seo import collectors

pytest.importorskip("creo_seo.runstore")

DATA = PLUGIN_ROOT / "tests" / "data"
RECORD = DATA / "collectors_browser_record.json"
DAY = ["--today", "2027-01-11"]
SECRETS = {
    "GSC_KEY_FILE": "",  # set per test to a fake service-account JSON
    "BING_WEBMASTER_KEY_FILE": "",
    "BING_WEBMASTER_API_KEY": "fake-bing-secret-7777",
    "GROWTH_STATS_TOKEN": "fake-stats-secret-8888",
}
GSC_JSON = json.dumps({"type": "service_account", "private_key": "fake-private-secret-9999",
                       "client_email": "reader@example.test"})


@pytest.fixture
def env(tmp_path):
    key = tmp_path / "bing.key"
    key.write_text("fake-filekey-secret-6666")
    return {**SECRETS, "GSC_KEY_FILE": GSC_JSON, "BING_WEBMASTER_KEY_FILE": str(key),
            "CREO_SEO_HOME": str(tmp_path / "home"), "CREO_SEO_CREDENTIALS_FILE": "",
            # no network: any attempt to resolve through a proxy fails at once
            "http_proxy": "http://127.0.0.1:9", "https_proxy": "http://127.0.0.1:9"}


def call(project, env, *args):
    return run_cli(["data", *args], cwd=project, env=env)


def test_ingest_status_and_overwrite(copy_fixture, env):
    project = copy_fixture("programmatic-recovery")
    args = ["ingest", "search_performance", "--file", str(RECORD), *DAY]
    code, out, err = call(project, env, *args, "--json")
    assert code == 0, err
    saved = json.loads(out)
    assert collectors.validate_reading(saved["reading"]) == []
    assert saved["path"].endswith("docs/seo/runs/2027-01-11/readings/search_performance.json")
    assert call(project, env, *args)[0] == 1
    assert call(project, env, *args, "--replace")[0] == 0
    assert call(project, env, *args, "--variant", "second")[0] == 0
    code, out, _ = call(project, env, "status", "--run-date", "2027-01-11", "--json")
    entries = {e["reading"] or e["capability"]: e for e in json.loads(out)["capabilities"]}
    assert entries["search_performance"]["data_date"] == "2027-01-07"
    assert entries["index_totals"]["read"] is False
    assert call(project, env, "status", *DAY)[0] == 0


def test_ingest_refusals(copy_fixture, env, tmp_path):
    project = copy_fixture("content-locales")  # search_performance is api here
    assert call(project, env, "ingest", "search_performance", "--file", str(RECORD))[0] == 1
    assert call(project, env, "ingest", "links", "--file", str(RECORD))[0] == 1
    assert call(project, env, "ingest", "nonsense", "--file", str(RECORD))[0] == 2
    recovery = copy_fixture("programmatic-recovery")
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert call(recovery, env, "ingest", "search_performance", "--file", str(bad))[0] == 2
    record = json.loads(RECORD.read_text())
    record["rows"] = [{"breakdown": "nonsense"}]
    bad.write_text(json.dumps(record))
    assert call(recovery, env, "ingest", "search_performance", "--file", str(bad))[0] == 2


def test_pull_routes(copy_fixture, env):
    project = copy_fixture("programmatic-recovery")
    code, _, err = call(project, env, "pull", "search_performance")
    assert code == 3 and "google-search-console.md" in err and "data ingest" in err
    code, out, err = call(project, env, "pull", "outcomes", *DAY, "--json")
    assert code == 0, err
    assert json.loads(out)["reading"]["window"] == {"from": "2027-01-04", "to": "2027-01-10"}
    assert call(project, env, "pull", "links")[0] == 3
    assert not (project / "docs/seo/runs/2027-01-11/readings/links.json").exists()


def test_pull_csv_from_the_run_folder(copy_fixture, env):
    project = copy_fixture("content-locales")
    contract = project / ".creo" / "seo.toml"
    contract.write_text(contract.read_text().replace(
        'access = "api"\nproperty = "sc-domain:example.org"',
        'access = "csv"\nproperty = "sc-domain:example.org"'))
    code, _, err = call(project, env, "pull", "search_performance", *DAY)
    assert code == 3 and "no export file" in err
    run = project / "docs/seo/runs/2027-01-11"
    shutil.copy(DATA / "collectors_export_chart.csv", run / "search_performance.csv")
    code, out, err = call(project, env, "pull", "search_performance", *DAY)  # retry replaces
    assert code == 0, err
    assert "google_clicks_7d: 49" in out


def test_exclude_days_and_plan(copy_fixture, env):
    project = copy_fixture("programmatic-recovery")
    assert "no excluded days" in call(project, env, "exclude-days")[1]
    assert call(project, env, "exclude-days", "--add", "2027-01-03")[0] == 2
    assert call(project, env, "exclude-days", "--add", "soon", "--reason", "x")[0] == 2
    code, out, _ = call(project, env, "exclude-days", "--add", "2027-01-03",
                        "--reason", "scraper traffic", *DAY, "--json")
    assert code == 0 and json.loads(out)["days"][0]["added"] == "2027-01-11"
    code, out, _ = call(project, env, "plan", "--json")
    assert code == 0 and len(json.loads(out)["capabilities"]) == 14


def test_no_secret_reaches_any_output(copy_fixture, env, tmp_path):
    """Every command path, failures included. No request can leave: see the fixtures."""
    api = copy_fixture("content-locales")
    contract = api / ".creo" / "seo.toml"
    # the no-fetch list blocks every host the commands could reach
    (api / "blocked.txt").write_text("bing.com\ngoogle.com\nexample.org\n")
    contract.write_text(contract.read_text().replace(
        "[policy]", '[policy]\nno_fetch_file = "blocked.txt"'))
    recovery = copy_fixture("programmatic-recovery")
    runs = [
        (api, ["plan"]), (api, ["plan", "--json"]),
        (api, ["pull", "search_performance", *DAY]),
        (api, ["pull", "url_inspection", *DAY, "--json"]),
        (api, ["pull", "bing_performance", *DAY, "--json"]),
        (api, ["pull", "outcomes", *DAY]),
        (api, ["pull", "outcomes", *DAY, "--from", "bad"]),
        (api, ["updates"]), (api, ["pull", "algorithm_updates", *DAY]),
        (api, ["status", *DAY]), (api, ["status", *DAY, "--json"]),
        (api, ["ingest", "search_performance", "--file", str(RECORD)]),
        (recovery, ["pull", "outcomes", *DAY, "--json"]),
        (recovery, ["pull", "bing_performance"]),
        (recovery, ["ingest", "search_performance", "--file", str(RECORD), *DAY, "--json"]),
        (recovery, ["ingest", "search_performance", "--file", str(tmp_path / "absent")]),
        (recovery, ["exclude-days", "--add", "2027-01-03", "--reason",
                    "key=fake-bing-secret-7777"]),
        (recovery, ["exclude-days", "--json"]),
    ]
    secrets = ["fake-bing-secret-7777", "fake-stats-secret-8888", "fake-private-secret-9999",
               "fake-filekey-secret-6666"]
    for project, args in runs:
        code, out, err = call(project, env, *args)
        assert code in (0, 1, 2, 3), (args, err)
        assert "Traceback" not in err, (args, err)
        for secret in secrets:
            assert secret not in out + err, (args, secret)
    for path in api.rglob("2027-*/readings/*.json"):
        assert not any(s in path.read_text() for s in secrets), path


def test_api_pull_of_a_compared_capability_reads_sixty_days(copy_fixture, env):
    project = copy_fixture("content-locales")  # search_performance is api; no credential here
    code, out, err = call(project, env, "pull", "search_performance", *DAY, "--json")
    assert code == 3, err
    window = json.loads(out)["reading"]["window"]
    assert window == {"from": "2026-11-13", "to": "2027-01-11"}


def test_algorithm_updates_from_a_file_makes_no_request(copy_fixture, tmp_path, monkeypatch, capsys):
    from creo_seo import cli, fetch

    def refuse(*args, **kwargs):
        raise AssertionError("a request was made")
    monkeypatch.setattr(fetch, "fetch", refuse)
    project = copy_fixture("programmatic-recovery")
    feed = tmp_path / "incidents.json"
    feed.write_text(json.dumps([{"begin": "2027-01-02", "external_desc": "Sample core update"}]))
    args = ["--cwd", str(project), "data", "pull", "algorithm_updates", "--file", str(feed),
            *DAY, "--json"]
    assert cli.main(args) == 0
    saved = json.loads(capsys.readouterr().out)["reading"]
    assert [r["name"] for r in saved["rows"]] == ["Sample core update"]
    assert cli.main([*args[:5], str(tmp_path / "absent.json"), *args[6:], "--replace"]) == 2
