"""robots.txt by user-agent group (RFC 9309)."""

from __future__ import annotations

import pytest

from creo_seo import robots

TRAINING_BLOCKED = "User-agent: *\nAllow: /\n\nUser-agent: Bytespider\nDisallow: /\n"


@pytest.mark.parametrize("agent", ["*", "Googlebot", "Bingbot"])
def test_training_bot_group_does_not_block_search(agent):
    parsed = robots.parse(TRAINING_BLOCKED)
    assert parsed.is_allowed(agent, "/")
    assert not parsed.is_allowed("Bytespider", "/")


def test_named_group_replaces_star():
    parsed = robots.parse("User-agent: *\nDisallow: /\n\nUser-agent: Googlebot\nDisallow: /x\n")
    assert parsed.is_allowed("Googlebot/2.1", "/")
    assert not parsed.is_allowed("Googlebot", "/x/1")
    assert not parsed.is_allowed("Bingbot", "/")
    assert parsed.group_for("Googlebot").agent == "googlebot"
    assert parsed.group_for("Bingbot").agent == "*"
    assert robots.parse("").group_for("Bingbot") is None


def test_longest_match_wildcards_shared_groups_crlf_and_sitemaps():
    parsed = robots.parse("\ufeffUser-agent: a\r\nUser-agent: b\r\nDisallow: /p\r\nAllow: /p/open\r\n"
                          "Disallow: /*.pdf$\r\nSitemap: https://www.example.com/sitemap.xml\r\n")
    for agent in ("a", "b"):
        assert not parsed.is_allowed(agent, "/p/x")
        assert parsed.is_allowed(agent, "/p/open/x")
        assert not parsed.is_allowed(agent, "/d/f.pdf")
        assert parsed.is_allowed(agent, "/d/f.pdf?x=1")
    assert parsed.sitemaps == ["https://www.example.com/sitemap.xml"]


def test_lost_rules_of_a_named_group():
    text = ("User-agent: *\nDisallow: /account/\nDisallow: /*.json$\nDisallow: /\n"
            "User-agent: GPTBot\nDisallow: /drafts/\n"
            "User-agent: ClaudeBot\nDisallow: /\n")
    parsed = robots.parse(text)
    assert parsed.lost_rules("GPTBot") == ["/account/", "/*.json$"]
    assert parsed.lost_rules("ClaudeBot") == []
    assert parsed.lost_rules("Googlebot") == []
