"""Tests for the credential resolver. The real home folder is never read."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from creo_seo import credentials  # noqa: E402


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(credentials, "_issued", set())
    for name in (credentials.FILE_ENV, "DEMO_API_KEY", "OLD_API_KEY", "DEMO_SITE_URL"):
        monkeypatch.delenv(name, raising=False)


def write(tmp_path, monkeypatch, text, name="creds.env") -> Path:
    path = tmp_path / name
    path.write_text(text)
    monkeypatch.setenv(credentials.FILE_ENV, str(path))
    return path


def test_environment_wins_over_the_file(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, "DEMO_API_KEY=from-file\n")
    monkeypatch.setenv("DEMO_API_KEY", "from-env")
    assert credentials.get("DEMO_API_KEY") == "from-env"


def test_file_format(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, '# comment\n\nexport DEMO_API_KEY="quoted value"\nbroken line\n')
    assert credentials.get("DEMO_API_KEY") == "quoted value"
    assert credentials.get("OTHER_KEY") is None


def test_legacy_names(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, "OLD_API_KEY=old-value\n")
    assert credentials.get("DEMO_API_KEY", legacy=("OLD_API_KEY",)) == "old-value"


def test_default_path_is_used_when_the_variable_is_unset(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "credentials.env").write_text("DEMO_API_KEY=from-default\n")
    assert credentials.get("DEMO_API_KEY") == "from-default"


def test_engine_home(tmp_path, monkeypatch):
    assert credentials.engine_home() == tmp_path / "home"
    assert credentials.default_path() == tmp_path / "home" / "credentials.env"
    monkeypatch.delenv("CREO_SEO_HOME")
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "user")
    assert credentials.engine_home() == tmp_path / "user" / ".config" / "creo-seo"


def test_require_raises_with_exit_code_3():
    with pytest.raises(credentials.CredentialError) as caught:
        credentials.require("DEMO_API_KEY", legacy=("OLD_API_KEY",))
    assert caught.value.exit_code == 3
    assert "DEMO_API_KEY" in str(caught.value) and "OLD_API_KEY" in str(caught.value)


def test_project_env_file_is_never_read(tmp_path, monkeypatch):
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    write(tmp_path / "repo", monkeypatch, "DEMO_API_KEY=x-value\n", name=".env")
    with pytest.raises(credentials.CredentialError):
        credentials.get("DEMO_API_KEY")


def test_redact_known_values(tmp_path, monkeypatch):
    write(tmp_path, monkeypatch, "DEMO_API_KEY=file secret/1\nDEMO_SITE_URL=https://example.com\n")
    monkeypatch.setenv("DEMO_TOKEN", "env-secret-22")
    text = "file secret/1 file%20secret%2F1 env-secret-22 https://example.com/page"
    assert credentials.redact(text) == (
        "[redacted] [redacted] [redacted] https://example.com/page"
    )


@pytest.mark.parametrize("name", ["key", "apikey", "token", "api_key", "access_token", "KEY"])
def test_redact_query_values(name):
    result = credentials.redact(f"GET https://example.com/a?x=1&{name}=abc123&y=2")
    assert "abc123" not in result and result.endswith("&y=2")


def test_redact_url_user_info():
    assert "hunter2" not in credentials.redact("https://me:hunter2@example.com/x")
