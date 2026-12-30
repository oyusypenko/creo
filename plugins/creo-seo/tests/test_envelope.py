"""Tests for the envelope, the value states and the adapter runner."""

from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

pytest.importorskip("creo_seo.minischema")
from creo_seo import envelope  # noqa: E402
from creo_seo.minischema import errors  # noqa: E402

ROWS = {
    "family_counts": {"family": "guides", "locale": "en", "listed": 10,
                      "intended_index": 8, "intended_noindex": None},
    "index_policy": {"url": "https://example.com/a", "family": "guides", "intended": "index",
                     "canonical": None, "in_sitemap": True, "rule": "default"},
    "live_check": {"check": "home", "status": "ok", "detail": None},
    "outcomes": {"period": "2027-01-04", "channel": "organic_search", "sessions": 9,
                 "signup": "suppressed", "trial": None},
    "crawler_summary": {"bot": "ExampleBot", "purpose": "search",
                        "verification": "ip_verified", "status_class": "2xx", "hits": 3},
    "assistant_usage": {"day": "2027-01-04", "calls": 1, "errors": 0, "accounts": 1,
                        "signups_after_connect": None},
    "changed_urls": {"url": "https://example.com/a", "family": "guides", "lastmod": "2027-01-04"},
}
BAD_ROWS = {
    "family_counts": {"family": "guides"},
    "index_policy": {"url": "https://example.com/a", "intended": "maybe"},
    "live_check": {"status": "ok"},
    "outcomes": {"period": "2027-01-04", "signup": "many"},
    "crawler_summary": {"bot": "ExampleBot", "hits": -1},
    "assistant_usage": {"calls": 1},
    "changed_urls": {"url": "https://example.com/a"},
}


@pytest.fixture(autouse=True)
def no_user_files(tmp_path, monkeypatch):
    """redact() reads the credentials file: keep it away from the real home."""
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_CREDENTIALS_FILE", raising=False)


def sample(port="live_check", rows=None, **options):
    return envelope.make(port, [ROWS[port]] if rows is None else rows,
                         source="test", access="command", **options)


def adapter(tmp_path, code: str) -> str:
    (tmp_path / "adapter.py").write_text(code)
    return f"{shlex.quote(sys.executable)} adapter.py"


def printing(env) -> str:
    return f"print({json.dumps(json.dumps(env))})\n"


def test_make_builds_a_valid_envelope():
    env = sample(window={"from": "2027-01-01", "to": "2027-01-07"}, data_through="2027-01-07")
    assert env["spec"] == 1 and env["status"] == "ok" and env["caveats"] == []
    assert errors(envelope.validate(env)) == []


@pytest.mark.parametrize("port", sorted(ROWS))
def test_port_row_schemas(port):
    assert errors(envelope.validate(sample(port))) == []
    assert errors(envelope.validate(sample(port, [BAD_ROWS[port]])))


@pytest.mark.parametrize("change", [{"status": "fine"}, {"spec": 2}, {"rows": {}}])
def test_invalid_envelope(change):
    assert errors(envelope.validate({**sample(), **change}))


def test_unavailable_needs_a_reason():
    assert errors(envelope.validate(sample(rows=[], status="unavailable")))
    assert not errors(envelope.validate(sample(rows=[], status="unavailable", reason="no data")))


def test_summary():
    assert "summary" not in sample()
    env = sample(summary={"clicks": envelope.value(3),
                          "indexed": envelope.value(None, "not_read", reason="signed out")})
    assert errors(envelope.validate(env)) == []
    env["summary"]["indexed"]["value"] = 0
    assert [p.path for p in errors(envelope.validate(env))] == ["summary.indexed.value"]
    for bad in ({"clicks": 3}, []):
        assert errors(envelope.validate({**sample(), "summary": bad}))


def test_value_states():
    assert envelope.value(0) == {"value": 0, "state": "measured"}
    assert envelope.value(4, "sampled", n=20) == {"value": 4, "state": "sampled", "n": 20}
    assert envelope.value(None, "not_read", reason="timeout")["reason"] == "timeout"


@pytest.mark.parametrize(
    "record",
    [{"value": 0, "state": "not_read"}, {"value": 0, "state": "unavailable"},
     {"value": 3, "state": "sampled"}, {"value": 1, "state": "guessed"}, {"state": "measured"}],
)
def test_check_value_rejects(record):
    assert errors(envelope.check_value(record))


def test_value_raises_on_a_broken_rule():
    with pytest.raises(ValueError):
        envelope.value(0, "not_read")


def test_run_adapter_passes_args_and_cwd(tmp_path):
    code = (
        "import json, sys\n"
        "env = json.loads(" + repr(json.dumps(sample(rows=[]))) + ")\n"
        "env['caveats'] = sys.argv[1:]\n"
        "print(json.dumps(env))\n"
    )
    env = envelope.run_adapter(adapter(tmp_path, code), "live_check",
                               ["--from", "2027-01-01", "--to", "2027-01-07"], tmp_path)
    assert env["caveats"] == ["--from", "2027-01-01", "--to", "2027-01-07"]


def test_run_adapter_exit_3_is_unavailable(tmp_path):
    code = "import sys\nprint('database is down', file=sys.stderr)\nprint('more', file=sys.stderr)\nsys.exit(3)\n"
    env = envelope.run_adapter(adapter(tmp_path, code), "live_check", [], tmp_path)
    assert env["status"] == "unavailable" and env["reason"] == "database is down"
    assert env["rows"] == [] and errors(envelope.validate(env)) == []


@pytest.mark.parametrize(
    "code",
    ["print('not json')", "print('{}')", "print('{}{}')",
     "import sys\nsys.exit(1)", printing(sample()) + "print('done')",
     printing(sample("changed_urls"))],
)
def test_run_adapter_errors(tmp_path, code):
    with pytest.raises(envelope.AdapterError):
        envelope.run_adapter(adapter(tmp_path, code), "live_check", [], tmp_path)


def test_adapter_error_is_short_and_redacted(tmp_path):
    code = "print('url?key=abc123 ' + 'x' * 1000)"
    with pytest.raises(envelope.AdapterError) as caught:
        envelope.run_adapter(adapter(tmp_path, code), "live_check", [], tmp_path)
    assert "abc123" not in str(caught.value) and len(str(caught.value)) < 450


def test_adapter_timeout(tmp_path):
    with pytest.raises(envelope.AdapterError):
        envelope.run_adapter(adapter(tmp_path, "import time\ntime.sleep(30)"),
                             "live_check", [], tmp_path, timeout=1)


@pytest.mark.parametrize("command", ["", "./missing-adapter", "'unclosed"])
def test_adapter_that_cannot_run(tmp_path, command):
    with pytest.raises(envelope.AdapterError):
        envelope.run_adapter(command, "live_check", [], tmp_path)


def test_no_shell_is_used(tmp_path):
    code = printing(sample())
    envelope.run_adapter(adapter(tmp_path, code), "live_check", ["; touch marker"], tmp_path)
    assert not (tmp_path / "marker").exists()
