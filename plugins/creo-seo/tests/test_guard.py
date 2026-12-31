"""The optional guard hook: run as Claude Code runs it, JSON on stdin."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time

import pytest

from conftest import PLUGIN_ROOT

GUARD = PLUGIN_ROOT.parent / "creo-seo-guard"


def hook(cwd, tool: str, tool_input: dict | None = None, raw: str | None = None):
    stdin = raw if raw is not None else json.dumps(
        {"tool_name": tool, "tool_input": tool_input or {}, "cwd": str(cwd)})
    done = subprocess.run([sys.executable, str(GUARD / "scripts" / "guard.py")], input=stdin,
                          capture_output=True, text=True, timeout=30)
    assert done.returncode == 0 and done.stderr == ""
    if not done.stdout:
        return None
    out = json.loads(done.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    return out["permissionDecision"], out["permissionDecisionReason"]


def guard_module():
    spec = importlib.util.spec_from_file_location("creo_seo_guard", GUARD / "scripts" / "guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def root(copy_fixture):
    return copy_fixture("programmatic-recovery")  # approves sitemap submit and indexing


def test_nothing_without_a_contract(tmp_path):
    started = time.monotonic()
    assert hook(tmp_path, "mcp__webmaster__add_blocked_url") is None
    assert time.monotonic() - started < 1.0


def test_contract_is_not_searched_in_parents(root):
    assert hook(root / "docs", "mcp__webmaster__add_blocked_url") is None


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"cwd": 3, "tool_name": "mcp__a__b"}'])
def test_bad_input_gives_no_decision(root, raw):
    assert hook(root, "", raw=raw) is None


@pytest.mark.parametrize("tool", [
    "mcp__webmaster__add_blocked_url", "mcp__webmaster__remove_blocked_url",
    "mcp__search_console__submit_url_removal", "mcp__search-console__delete_url",
    "mcp__webmaster__add_site_roles", "mcp__webmaster__remove_site_role",
    "mcp__webmaster__add_site", "mcp__webmaster__remove_site",
    "mcp__searchconsole__addUser", "mcp__searchconsole__verify_site",
    "mcp__webmaster__submit_site_move", "mcp__webmaster__save_crawl_settings",
    "mcp__4f2a__add_blocked_url"])
def test_floor_calls_are_denied(root, tool):
    decision, reason = hook(root, tool)
    assert decision == "deny" and "never" in reason


@pytest.mark.parametrize("tool, tool_input", [
    ("mcp__search_console__list_sitemaps", {}),
    ("mcp__search_console__query_search_analytics", {}),
    ("mcp__search_console__inspect_url", {}),
    ("mcp__search_console__get_sitemap_status", {}),
    ("mcp__webmaster__get_blocked_urls", {}),
    ("mcp__webmaster__list_site_roles", {}),
    ("mcp__search_console__manage_sitemaps", {"action": "list"}),
    ("mcp__crm__delete_user", {}),
    ("mcp__bookmarks__remove_url", {}),
    ("mcp__Claude_Browser__read_console_messages", {}),
    ("mcp__search_console__submit_sitemap", {}),       # approved in the fixture
    ("mcp__search_console__request_indexing", {}),     # approved in the fixture
])
def test_reads_unrelated_and_approved_calls_get_no_decision(root, tool, tool_input):
    assert hook(root, tool, tool_input) is None


@pytest.mark.parametrize("tool, tool_input", [
    ("mcp__webmaster__submit_url_batch", {}),
    ("mcp__4f2a__submit_url_batch", {}),
    ("mcp__indexnow__submit_urls", {}),
    ("mcp__indexing__publish_url_notification", {}),
    ("mcp__search_console__validate_fix", {}),
    ("mcp__search_console__manage_sitemaps", {}),
    ("mcp__webmaster__update_settings", {}),
    ("mcp__webmaster__check_and_submit_url", {}),
    ("mcp__search_console__inspect_then_request_indexing", {}),  # approved, still asks
    ("mcp__webmaster__get_and_add_blocked_url", {}),             # asks, is not a floor denial
])
def test_unapproved_and_unknown_writes_ask(root, tool, tool_input):
    assert hook(root, tool, tool_input)[0] == "ask"


def test_unapproved_submit_asks(root):
    (root / "docs/seo/approvals.toml").write_text("")
    decision, reason = hook(root, "mcp__search_console__submit_sitemap")
    assert decision == "ask" and "console.sitemap.submit" in reason


@pytest.mark.parametrize("extra", ["expires = 2026-12-08\n", ""])
def test_expired_or_superseded_approval_does_not_count(root, extra):
    text = ('[[approval]]\nid = "A-1"\ndate = 2026-12-07\naction = "console.sitemap.submit"\n'
            + extra)
    if not extra:
        text += '[[approval]]\nid = "A-2"\ndate = 2026-12-08\nsupersedes = ["A-1"]\n'
    (root / "docs/seo/approvals.toml").write_text(text)
    assert hook(root, "mcp__search_console__submit_sitemap")[0] == "ask"


def test_sitemap_removal(root):
    tool, args = "mcp__search_console__manage_sitemaps", {"action": "delete"}
    decision, reason = hook(root, tool, args)
    assert decision == "deny" and "live sitemap" in reason
    path = root / "docs/seo/approvals.toml"
    path.write_text(path.read_text() + '\n[[approval]]\nid = "A-D"\ndate = 2026-12-07\n'
                    'action = "console.sitemap.delete_stale"\n')
    assert hook(root, tool, args)[0] == "ask"


def test_broken_approvals_file_asks_and_still_denies_the_floor(root):
    (root / "docs/seo/approvals.toml").write_text("[[[")
    assert hook(root, "mcp__search_console__submit_sitemap")[0] == "ask"
    assert hook(root, "mcp__webmaster__add_blocked_url")[0] == "deny"


def test_pointer_is_followed(root, tmp_path):
    other = tmp_path / "work"
    (other / ".creo").mkdir(parents=True)
    (other / ".creo" / "pointer.toml").write_text(f'contract = "../{root.name}/.creo/seo.toml"\n')
    assert hook(other, "mcp__search_console__submit_sitemap") is None
    assert hook(other, "mcp__webmaster__submit_url_batch")[0] == "ask"


def test_patterns_name_no_vendor_and_floor_sentences_match_the_engine():
    from creo_seo import approvals

    text = (GUARD / "reference" / "patterns.json").read_text()
    for name in ("google", "bing", "yandex", "ahrefs", "semrush", "dataforseo"):
        assert name not in text.lower()
    for key, sentence in json.loads(text)["floor"].items():
        assert approvals.FLOOR[key] == sentence


def test_hook_matches_connector_tools_only():
    data = json.loads((GUARD / "hooks" / "hooks.json").read_text())
    (entry,) = data["hooks"]["PreToolUse"]
    assert entry["matcher"] == "^mcp__"
    assert entry["hooks"][0]["args"] == ["${CLAUDE_PLUGIN_ROOT}/scripts/guard.py"]


def test_guard_imports_nothing_from_the_engine():
    assert "creo_seo" not in (GUARD / "scripts" / "guard.py").read_text()


@pytest.mark.parametrize("tool, action", [
    ("mcp__seo_data__management_project_create", "market.project.create"),
    ("mcp__seo_data__rank_tracker_add_keywords", "market.keywords.track"),
    ("mcp__seo_data__management_competitors_add", "market.competitors.set"),
    ("mcp__seo_data__site_audit_start_crawl", "market.crawl.schedule"),
])
def test_market_writes_are_recognised(tool, action):
    patterns = json.loads((GUARD / "reference" / "patterns.json").read_text())
    assert guard_module().classify(tool, {}, patterns) == ("grantable", action)


@pytest.mark.parametrize("tool", [
    "mcp__seo_data__site_explorer_organic_keywords", "mcp__seo_data__management_projects",
    "mcp__seo_data__get_crawl_status", "mcp__seo_data__keywords_explorer_overview",
    "mcp__crm__create_contact",
])
def test_market_reads_are_not_touched(tool):
    patterns = json.loads((GUARD / "reference" / "patterns.json").read_text())
    assert guard_module().classify(tool, {}, patterns)[0] == "none"


@pytest.mark.parametrize("tool", [
    "mcp__seo_data__management_projects_delete", "mcp__seo_data__brand_radar_reports_delete",
    "mcp__4f2a__management_project_keywords_delete", "mcp__seo_data__management_competitors_delete",
])
def test_deleting_in_a_market_data_service_is_denied(root, tool):
    decision, reason = hook(root, tool)
    assert decision == "deny" and "never deletes" in reason


@pytest.mark.parametrize("tool, action", [
    ("mcp__seo_data__brand_radar_reports_create", "market.ai_report.create"),
    ("mcp__seo_data__brand_radar_prompts_create", "market.ai_prompts.set"),
    ("mcp__seo_data__management_project_update", "market.project.create"),
])
def test_market_create_and_change_tools_ask(tool, action):
    patterns = json.loads((GUARD / "reference" / "patterns.json").read_text())
    assert guard_module().classify(tool, {}, patterns) == ("grantable", action)


def test_deleting_elsewhere_is_not_the_market_floor():
    patterns = json.loads((GUARD / "reference" / "patterns.json").read_text())
    assert guard_module().classify("mcp__crm__delete_project", {}, patterns)[0] == "none"
