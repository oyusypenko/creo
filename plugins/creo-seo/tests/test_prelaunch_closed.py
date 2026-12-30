"""Before launch a closed host is expected: `families policy` and `geo access`."""

from __future__ import annotations

import json

import pytest

from conftest import run_cli
from test_audit import site_server

OPEN = "User-agent: *\nAllow: /\n"
COMMANDS = {
    "families policy": ["families", "policy", "--today", "2026-12-30"],
    "geo access": ["geo", "access", "--today", "2026-12-30", "--per-family", "1"],
}


def run(root, command, rules=None):
    with site_server(root, rules) as base:
        code, out, err = run_cli(["--json", *COMMANDS[command], "--base", base], cwd=root)
    assert out, err
    return code, json.loads(out)["findings"]


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("how", ["robots", "auth"])
def test_closed_host_is_one_info_line(copy_fixture, command, how):
    root = copy_fixture("prelaunch")
    rules = (lambda path, agent: (401, {}, "no")) if how == "auth" else None
    code, found = run(root, command, rules)
    [line] = [f for f in found if f["id"].startswith("stage_closed")]
    assert line["level"] == "info" and "closed (expected before launch)" in line["message"]
    text = " ".join(f["message"] for f in found if f["level"] == "fail")
    assert "noindex" not in text and "blocked" not in text and "blocks" not in text, found
    assert "401" not in text


@pytest.mark.parametrize("command", COMMANDS)
def test_open_host_still_fails(copy_fixture, command):
    root = copy_fixture("prelaunch")
    (root / "site/robots.txt").write_text(OPEN)
    code, found = run(root, command)
    assert code == 1
    assert any(f["level"] == "fail" and "is open" in f["message"] for f in found), found
    assert not any("expected before launch" in f["message"] for f in found)
