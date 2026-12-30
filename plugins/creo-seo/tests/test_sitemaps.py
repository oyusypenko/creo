"""Sitemap index recursion, gzip, caps and reported failures."""

from __future__ import annotations

import gzip

from creo_seo import sitemaps

NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
BASE = "https://www.example.com/"


def urlset(*names, lastmod="2026-01-02"):
    body = "".join(
        f"<url><loc>{BASE}{n}</loc><lastmod>{lastmod}</lastmod><image:image><image:loc>{BASE}{n}.png"
        "</image:loc></image:image></url>" for n in names)
    return f'<urlset {NS} xmlns:image="urn:img">{body}</urlset>'.encode()


def index(*names):
    body = "".join(f"<sitemap><loc>{BASE}{n}</loc></sitemap>" for n in names)
    return f"<sitemapindex {NS}>{body}</sitemapindex>".encode()


def fetcher(mapping):
    def fetch(url):
        name = url.removeprefix(BASE)
        if name not in mapping:
            raise sitemaps.SitemapFetchError("HTTP 500", 500)
        return mapping[name]
    return fetch


def test_index_children_gzip_statuses_and_duplicates():
    fetch = fetcher({"s.xml": index("a.xml", "b.xml.gz", "gone.xml"), "a.xml": urlset("p1"),
                     "b.xml.gz": gzip.compress(urlset("p2", "p1"))})
    result = sitemaps.read(BASE + "s.xml", fetch)
    assert [(e.loc, e.lastmod) for e in result.urls] == [
        (BASE + "p1", "2026-01-02"), (BASE + "p2", "2026-01-02")]
    assert [(c.status, c.count) for c in result.children] == [(200, 3), (200, 1), (200, 2), (500, 0)]
    assert result.children[-1].error == "HTTP 500" and not result.ok
    assert result.duplicates == [BASE + "p1"]


def test_depth_url_cap_and_hostile_input():
    chain = fetcher({f"{i}.xml": index(f"{i + 1}.xml") for i in range(5)})
    deep = sitemaps.read(BASE + "0.xml", chain)
    assert not deep.ok and len(deep.children) == 4
    capped = sitemaps.read(BASE + "u.xml", fetcher({"u.xml": urlset("a", "b", "c")}), max_urls=2)
    assert capped.truncated and len(capped.urls) == 2
    for body in (b"<html></html>", b"<!DOCTYPE x><urlset/>", b"not xml", b"\x1f\x8bbroken"):
        result = sitemaps.read(BASE + "u.xml", fetcher({"u.xml": body}))
        assert result.children[0].error and not result.urls
