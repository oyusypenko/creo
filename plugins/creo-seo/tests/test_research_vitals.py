"""Field data only, value states, thresholds from the rules file, no key leak."""

import json
from pathlib import Path

import pytest

from creo_seo import cli
from creo_seo.fetch import Response
from creo_seo.research import vitals

SAMPLE = (Path(__file__).parent / "data" / "research" / "crux.json").read_bytes()
KEY = "not-a-real-vitals-key"
BOLT = "https://www.example.com/parts/blue-bolt/"
NONE = "https://www.example.com/guides/quiet/"


@pytest.fixture
def project(copy_fixture, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("SAMPLE_CRUX_KEY", raising=False)
    path = copy_fixture("programmatic-recovery")
    return path


def declare(project):
    with (project / ".creo/seo.toml").open("a") as handle:
        handle.write('\n[sources.web_vitals]\naccess = "api"\nkey_env = "SAMPLE_CRUX_KEY"\n')


@pytest.fixture
def calls(monkeypatch):
    made = []

    def fake(url, policy, **kwargs):
        body = json.loads(kwargs["data"])
        made.append((url, policy, kwargs, body))
        status, answer = (200, SAMPLE) if body["url"] == BOLT else (404, b"{}")
        return Response(url, url, status, {}, answer, [], 0.0)

    monkeypatch.setattr(vitals, "fetch", fake)
    return made


def run(project, capsys, *args):
    code = cli.main(["--cwd", str(project), "--json", "research", "vitals", *args,
                     "--today", "2026-12-30"])
    captured = capsys.readouterr()
    return code, json.loads(captured.out), captured.out + captured.err


def test_thresholds_come_from_the_rules_file(tmp_path):
    assert vitals.thresholds() == {"lcp": 2500, "inp": 200, "cls": 0.1}
    other = tmp_path / "rules.md"
    other.write_text("nothing here")
    assert vitals.thresholds(other) is None


def test_field_values_states_and_families(project, calls, monkeypatch, capsys):
    declare(project)
    monkeypatch.setenv("SAMPLE_CRUX_KEY", KEY)
    code, out, text = run(project, capsys, BOLT + "?token=abc", NONE)
    result = out["result"]
    bolt, quiet = result["rows"]
    assert code == 0 and result["status"] == "partial"
    assert bolt["lcp"]["value"] == 2400 and bolt["rating"]["lcp"] == "good"
    assert bolt["cls"]["value"] == 0.21 and bolt["rating"]["cls"] == "not good"
    assert bolt["inp"]["state"] == "unavailable" and bolt["rating"]["inp"] is None
    assert quiet["lcp"]["value"] is None and quiet["lcp"]["state"] == "unavailable"
    assert bolt["period"] == {"from": "2026-11-01", "to": "2026-11-28"}
    assert [f["family"] for f in result["families"]] == ["guides", "parts"]
    url, policy, kwargs, body = calls[0]
    assert url == vitals.ENDPOINT and vitals.API_HOST in policy.allowed_hosts
    assert body == {"url": BOLT, "formFactor": "PHONE", "metrics": list(vitals.METRICS.values())}
    assert kwargs["headers"] == {"X-Goog-Api-Key": KEY}
    assert KEY not in text and "abc" not in text


def test_without_a_declared_key(project, calls, capsys):
    code, out, _ = run(project, capsys, BOLT, "--strategy", "desktop")
    assert code == 3 and not calls
    assert out["result"]["rows"][0]["lcp"]["state"] == "unavailable"


def test_declared_but_unset_key_is_not_read(project, calls, capsys):
    declare(project)
    code, out, _ = run(project, capsys, BOLT)
    record = out["result"]["rows"][0]["lcp"]
    assert code == 3 and not calls
    assert record["state"] == "not_read" and "SAMPLE_CRUX_KEY" in record["reason"]
