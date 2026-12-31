"""The bounded same-site crawl."""

from __future__ import annotations

import re

import pytest

from conftest import local_server
from creo_seo import live
from creo_seo.crawl import crawl
from creo_seo.resolver import resolve

SITE = "https://www.example.com"


def page(*links):
    return "<html><body><p>x</p>" + "".join(f'<a href="{h}">l</a>' for h in links) + "</body></html>"


def build(tmp_path, robots="User-agent: *\nDisallow: /private/\n"):
    files = {"index.html": page("/a/", SITE + "/private/", "/missing/", "https://other.example.net/"),
             "a/index.html": page("/b", "/"), "b/index.html": page(), "private/index.html": page()}
    for name, text in files.items():
        path = tmp_path / "web" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    (tmp_path / "web" / "robots.txt").write_text(robots)


def view(copy_fixture, base):
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    path.write_text(re.sub(r'local_url = ".*?"', f'local_url = "{base}"', path.read_text()))
    return live.View(resolve(None, root).contract, base)


def test_graph_broken_redirects_orphans_and_robots(tmp_path, copy_fixture):
    build(tmp_path)
    with local_server(tmp_path / "web") as base:
        result = crawl(view(copy_fixture, base), seeds=(SITE + "/b/", SITE + "/lonely/"))
    assert result.links[SITE + "/a/"] == [SITE + "/b", SITE + "/"]
    assert result.skipped_robots == [SITE + "/private/"]
    assert [(b["url"], b["status"], b["from"]) for b in result.broken] == [
        (SITE + "/missing/", 404, [SITE + "/"]), (SITE + "/lonely/", 404, [])]
    assert result.redirects[0]["url"] == SITE + "/b"
    assert result.redirects[0]["final_url"] == SITE + "/b/"
    assert result.no_inbound == [SITE + "/b/", SITE + "/lonely/"]
    assert not result.truncated


def test_caps(tmp_path, copy_fixture):
    build(tmp_path)
    with local_server(tmp_path / "web") as base:
        v = view(copy_fixture, base)
        assert crawl(v, max_pages=1).truncated
        shallow = crawl(v, max_depth=0)
    assert list(shallow.pages) == [SITE + "/"] and shallow.truncated


def test_ignore_robots_only_locally(tmp_path, copy_fixture):
    build(tmp_path, "User-agent: *\nDisallow: /\n")
    with local_server(tmp_path / "web") as base:
        v = view(copy_fixture, base)
        assert crawl(v).pages == {}
        assert SITE + "/private/" in crawl(v, ignore_robots=True).pages
    with pytest.raises(ValueError):
        crawl(live.View(v.contract), ignore_robots=True)
