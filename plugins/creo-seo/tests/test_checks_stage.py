"""Closed state before launch, the opening, a domain move."""

from __future__ import annotations

import json

from conftest import run_cli

from creo_seo import audit

from test_audit import context_for, edit, fake_web, run_audit, site_server

CLOSED = "User-agent: *\nDisallow: /\n"
NOINDEX = {"x-robots-tag": "noindex"}


def _drop_sitemaps(root):
    for path in (root / "site").glob("sitemap*.xml"):
        path.unlink()


def _closed(root, rules=None):
    with site_server(root, rules) as base:
        code, out, _ = run_cli(["--json", "audit", "closed-state", "--base", base], cwd=root)
    return code, json.loads(out)["findings"]


def test_prelaunch_robots_that_opens_the_site_is_caught(copy_fixture):
    root = copy_fixture("prelaunch")
    (root / "site/robots.txt").write_text("User-agent: *\nDisallow: /account/\n")
    code, document, _ = run_audit(root)
    assert code == 1
    assert any(f["catalog_id"] == "LCH-01" and "is open" in f["message"]
               for f in document["findings"])


def test_closed_by_robots_passes_and_the_local_sitemap_is_no_finding(copy_fixture):
    code, found = _closed(copy_fixture("prelaunch"))
    assert code == 0, found


def test_a_public_host_that_serves_a_sitemap_before_launch_fails(copy_fixture, monkeypatch):
    fake_web(monkeypatch, {
        "https://www.example.test/robots.txt": (200, {}, CLOSED),
        "https://www.example.test/": (200, {}, "<p>soon</p>"),
        "https://www.example.test/sitemap.xml": (200, {}, "<urlset/>")})
    [found] = audit.run_closed_state(context_for(copy_fixture("prelaunch")))
    assert "sitemap is served" in found["message"]


def test_audit_and_verify_pass_on_the_unmodified_prelaunch_site_locally(copy_fixture):
    root = copy_fixture("prelaunch")
    with site_server(root) as base:  # only the contract learns the port of the local server
        assert run_cli(["audit", "run", "--local"], cwd=root)[0] == 0
        code, out, _ = run_cli(["site", "verify", "--base", base], cwd=root)
    assert code == 0, out


def test_one_closed_rule_for_audit_and_verify(copy_fixture):
    root = copy_fixture("prelaunch")
    (root / "site/robots.txt").write_text("User-agent: *\nAllow: /\n")
    for answer in ((200, NOINDEX, "<p>x</p>"), (401, {}, "no")):
        with site_server(root, lambda path, agent: answer) as base:
            code, out, _ = run_cli(["site", "verify", "--base", base], cwd=root)
        assert "is open to" not in out, out


def test_named_group_that_opens_one_crawler(copy_fixture):
    root = copy_fixture("prelaunch")
    _drop_sitemaps(root)
    with (root / "site/robots.txt").open("a") as handle:
        handle.write("\nUser-agent: GPTBot\nAllow: /\n")
    code, found = _closed(root)
    assert code == 1 and "gptbot" in found[0]["message"]


def test_noindex_header_or_authentication_closes_but_meta_does_not(copy_fixture):
    root = copy_fixture("prelaunch")
    _drop_sitemaps(root)
    (root / "site/robots.txt").write_text("User-agent: *\nAllow: /\n")
    assert _closed(root)[0] == 1  # the pages carry only a meta noindex
    assert _closed(root, lambda path, agent: (200, NOINDEX, "x"))[0] == 0
    assert _closed(root, lambda path, agent: (401, {}, "no"))[0] == 0


def test_a_host_that_cannot_be_read_is_not_closed(copy_fixture):
    root = copy_fixture("prelaunch")
    edit(root / ".creo/seo.toml", '"http://127.0.0.1:8080"', '"http://127.0.0.1:1"')
    code, out, _ = run_cli(["--json", "audit", "closed-state", "--base", "http://127.0.0.1:1"],
                           cwd=root)
    found = json.loads(out)["findings"]
    assert code == 1 and found[0]["state"] == "not_read"


def test_every_host_of_the_contract_is_checked(copy_fixture, monkeypatch):
    root = copy_fixture("prelaunch")
    edit(root / ".creo/seo.toml", 'hosts = ["www.example.test"]',
         'hosts = ["www.example.test", "app.example.test"]')
    fake_web(monkeypatch, {
        "https://www.example.test/robots.txt": (200, {}, CLOSED),
        "https://www.example.test/": (200, {}, "<p>soon</p>"),
        "https://app.example.test/": (200, {}, "<p>app</p>")})
    found = audit.run_closed_state(context_for(root))
    assert [f["evidence"] for f in found] == ["https://app.example.test/robots.txt"]


def test_opening_checklist(copy_fixture, monkeypatch):
    root = copy_fixture("content-locales")
    edit(root / ".creo/seo.toml", 'stage = "growth"', 'stage = "launch"')
    fake_web(monkeypatch, {
        "https://www.example.org/robots.txt": (200, {}, CLOSED),
        "https://www.example.org/": (200, NOINDEX, "<p>x</p>"),
        "http://www.example.org/": (302, {"location": "https://www.example.org/"}, "")})
    found = audit.run_checks(context_for(root), {"stage_opening"})["findings"]
    messages = " | ".join(f["message"] for f in found)
    assert "still closed by robots.txt" in messages and "noindex in header" in messages
    assert "no sitemap line" in messages and "http address answers 302" in messages
    assert {f["catalog_id"] for f in found} == {"LCH-01"}


def _page(url):
    return 200, {}, f'<html><head><link rel="canonical" href="{url}"></head><p>text</p></html>'


def test_domain_move(copy_fixture, monkeypatch, tmp_path):
    root = copy_fixture("content-locales")
    old, new = "https://old.example.net", "https://www.example.org"
    fake_web(monkeypatch, {
        f"{old}/robots.txt": (200, {}, "User-agent: *\nAllow: /\n"),
        f"{old}/a": (301, {"location": f"{new}/a"}, ""),
        f"{old}/b": (302, {"location": f"{new}/b"}, ""),
        f"{old}/c": (301, {"location": f"{new}/elsewhere"}, ""),
        f"{old}/d": (301, {"location": f"{new}/d"}, ""),
        f"{new}/a": _page(f"{new}/a"),
        f"{new}/d": _page(f"{old}/d")})
    mapping = tmp_path / "map.txt"
    mapping.write_text("# old new\n/a /a\n/b /b\n/c /c\n/d /d\n")
    context = context_for(root, extra_hosts=("old.example.net",))
    found = audit.run_domain_move(context, old, str(mapping))
    by_url = {f["evidence"]: f["message"] for f in found}
    assert set(by_url) == {f"{old}/b", f"{old}/c", f"{new}/d"}
    assert "answers 302" in by_url[f"{old}/b"] and "in one hop" in by_url[f"{old}/c"]
    assert {f["catalog_id"] for f in found} == {"LCH-02"}


def test_domain_move_without_a_map_uses_the_sitemap_paths(copy_fixture, monkeypatch):
    root = copy_fixture("content-locales")
    old, new = "https://old.example.net", "https://www.example.org"
    sitemap = (f'<urlset><url><loc>{new}/articles/x/</loc></url>'
               f"<url><loc>{old}/articles/y/</loc></url></urlset>")
    fake_web(monkeypatch, {
        f"{new}/robots.txt": (200, {}, f"Sitemap: {new}/sitemap.xml"),
        f"{new}/sitemap.xml": (200, {}, sitemap),
        f"{new}/articles/x/": _page(f"{new}/articles/x/"),
        f"{old}/articles/x/": (301, {"location": f"{new}/articles/x/"}, ""),
        f"{old}/": (301, {"location": f"{new}/"}, ""),
        f"{new}/": _page(f"{new}/")})
    context = context_for(root, extra_hosts=("old.example.net",))
    found = audit.run_domain_move(context, old, None)
    assert [f["message"] for f in found] == ["1 sitemap URLs still use the old host"]
