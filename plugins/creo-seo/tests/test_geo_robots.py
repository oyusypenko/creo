"""The robots generator keeps private rules in every named group."""

from __future__ import annotations

import pytest

from creo_seo import robots
from creo_seo.geo import matrix, robots_gen
from conftest import run_cli
from test_geo_common import cli, project

SOURCE = """User-agent: *
Disallow: /account/
Disallow: /search
Allow: /search/help

User-agent: Googlebot
Disallow: /old/

User-agent: OAI-SearchBot
Disallow: /

User-agent: ExampleBot
Disallow: /tmp/

Sitemap: https://www.example.com/sitemap.xml
"""
PRIVATE = ("/account/x", "/search", "/search?q=a")


@pytest.mark.parametrize("training", ["allow", "block"])
def test_private_rules_in_every_named_group(training):
    text, _ = robots_gen.generate(SOURCE, training)
    parsed = robots.parse(text)
    named = [name for name in parsed.groups if name != "*"]
    expected = {robots.agent_token(c["token"]) for c in matrix() if c["class"] in ("training", "search")}
    assert expected <= set(named)
    for name in named:
        for path in PRIVATE:
            assert not parsed.is_allowed(name, path), (name, path)
        assert parsed.lost_rules(name) == []
    for crawler in matrix():
        for path in PRIVATE:  # also agents without a group, through "*"
            assert not parsed.is_allowed(crawler["token"], path)
    assert parsed.sitemaps == ["https://www.example.com/sitemap.xml"]


def test_choice_per_class():
    blocked = robots.parse(robots_gen.generate(SOURCE, "block")[0])
    allowed = robots.parse(robots_gen.generate(SOURCE, "allow")[0])
    assert not blocked.is_allowed("GPTBot", "/guides/") and allowed.is_allowed("GPTBot", "/guides/")
    assert not blocked.is_allowed("GPTBot", "/search/help")
    for parsed in (blocked, allowed):
        assert parsed.is_allowed("OAI-SearchBot", "/guides/")  # search is allowed
        assert not parsed.is_allowed("Googlebot", "/old/")  # its extra rule is kept
        assert not parsed.is_allowed("ExampleBot", "/tmp/")
        assert "chatgpt-user" not in parsed.groups


def test_closed_site_stays_closed():
    text, notes = robots_gen.generate("User-agent: *\nDisallow: /\n", "allow")
    assert not robots.parse(text).is_allowed("Googlebot", "/")
    assert any("whole site" in n for n in notes)


def test_command_writes_only_with_out(copy_fixture):
    root = project(copy_fixture)
    before = sorted(p for p in root.rglob("*"))
    result = cli(root, "geo", "robots", "--training", "block", "--from", "site/robots.txt")
    assert "Disallow: /account/" in result["robots_txt"] and result["written"] is None
    assert sorted(p for p in root.rglob("*")) == before
    cli(root, "geo", "robots", "--training", "allow", "--from", "site/robots.txt",
        "--out", "new-robots.txt")
    assert (root / "new-robots.txt").read_text().startswith("# Generated")


def test_command_refuses_without_the_general_rules(copy_fixture):
    root = project(copy_fixture, local_url="http://127.0.0.1:9")
    result = cli(root, "geo", "robots", "--training", "allow", "--base", "http://127.0.0.1:9",
                 code=3)
    assert "cannot be read" in result["message"]


def test_training_defaults_to_the_owners_choice(copy_fixture):
    root = project(copy_fixture, extra='\n[policy.ai_crawlers]\ntraining = "block"\n'
                                       'search = "block"\n')
    result = cli(root, "geo", "robots", "--from", "site/robots.txt")
    parsed = robots.parse(result["robots_txt"])
    assert result["training"] == "block" and result["search"] == "block"
    assert not parsed.is_allowed("GPTBot", "/guides/")
    assert not parsed.is_allowed("OAI-SearchBot", "/guides/")


def test_without_a_choice_robots_needs_the_owner(copy_fixture):
    root = project(copy_fixture)
    code, out, err = run_cli(["geo", "robots", "--from", "site/robots.txt", "--out", "r.txt"],
                             cwd=root)
    assert (code, out) == (4, "")
    assert err.strip() == "the owner has not chosen how to treat training crawlers"
    assert not (root / "r.txt").exists()
