"""Shared test helpers for the Creo SEO engine."""

from __future__ import annotations

import contextlib
import functools
import os
import shutil
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]

if str(PLUGIN_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))


@pytest.fixture(autouse=True)
def test_clock(monkeypatch):
    """Tests use fixed dates for external actions; see approvals.real_date_or_refuse."""
    monkeypatch.setenv("CREO_SEO_TEST_CLOCK", "1")


def fixture_path(name: str) -> Path:
    return PLUGIN_ROOT / "fixtures" / name


@pytest.fixture
def copy_fixture(tmp_path):
    """Return a function that makes a writable copy of a fixture under tmp_path."""
    def copy(name: str) -> Path:
        target = tmp_path / name
        number = 1
        while target.exists():
            number += 1
            target = tmp_path / f"{name}-{number}"
        shutil.copytree(fixture_path(name), target, ignore=shutil.ignore_patterns("__pycache__"))
        return target
    return copy


def run_cli(args: list[str], cwd: Path | None = None,
            env: dict | None = None) -> tuple[int, str, str]:
    """Run scripts/creo_seo.py in a subprocess: (exit code, stdout, stderr)."""
    done = subprocess.run(
        [sys.executable, str(PLUGIN_ROOT / "scripts" / "creo_seo.py"), *args],
        cwd=cwd, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "CREO_SEO_TEST_CLOCK": "1",
                  **(env or {})},
        capture_output=True, text=True, timeout=120)
    return done.returncode, done.stdout, done.stderr


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextlib.contextmanager
def local_server(directory: Path):
    """Serve a directory on 127.0.0.1 and yield the base URL."""
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
