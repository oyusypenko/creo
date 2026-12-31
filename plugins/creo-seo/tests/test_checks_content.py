"""Content, degraded backend, crawler parity and crawl traps."""

from __future__ import annotations

from creo_seo import audit, htmlmeta
from creo_seo.checks import main_text
from creo_seo.checks.crawl_trap import analyse
from creo_seo.checks.parity import agents

from test_audit import context_for, edit, fake_web, run_audit

SITE = "https://www.example.com"


def _html(title, body, kind="Product", description=""):
    meta = f'<meta name="description" content="{description}">' if description else ""
    return (f'<html lang="en"><head><title>{title}</title>{meta}'
            f'<script type="application/ld+json">{{"@type": "{kind}"}}</script></head>'
            f"<body><nav>menu</nav><main>{body}</main></body></html>")


def _parts(monkeypatch, pages):
    urls = [f"{SITE}/parts/{name}/" for name in pages]
    sitemap = "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in urls) + "</urlset>"
    web = {f"{SITE}/sitemap.xml": (200, {}, sitemap)}
    web.update({url: (200, {}, html) for url, html in zip(urls, pages.values())})
    fake_web(monkeypatch, web)


def _words(tag, count=60):
    return " ".join(f"{tag}{i}" for i in range(count))


def test_main_text_leaves_out_chrome():
    html = "<body><header>h</header><nav>n</nav><p>one two</p><footer>f</footer></body>"
    assert main_text(html) == "one two"


def test_thin_duplicate_degraded_and_leftovers(copy_fixture, monkeypatch):
    _parts(monkeypatch, {
        "a": _html("A", f"<h1>A</h1><p>{_words('a')}</p>", description="same"),
        "b": _html("A", f"<h1>B</h1><p>{_words('b')}</p>", description="same"),
        "c": _html("C", "<h1>C</h1><p>Something went wrong</p>", kind="WebPage"),
        "d": _html("D", f"<h1>D</h1><h1>again</h1><p>TODO {_words('d')}</p>")})
    context = context_for(copy_fixture("programmatic-recovery"))
    document = audit.run_checks(context, {"thin_pages", "duplicate_heads", "degraded",
                                          "leftovers", "raw_html", "shared_text"})
    found = {(f["id"].split(":")[0], f["evidence"].split()[0].rsplit("/", 2)[-2])
             for f in document["findings"]}
    assert ("thin_pages", "c") in found and ("duplicate_heads", "a") in found
    assert ("degraded", "c") in found and ("leftovers", "d") in found
    assert ("raw_html", "d") in found
    degraded = next(f for f in document["findings"] if f["id"].startswith("degraded"))
    assert degraded["catalog_id"] == "IDX-03" and "Product" in degraded["message"]
    thin = next(f for f in document["findings"] if f["id"].startswith("thin"))
    assert thin["catalog_id"] == "IDX-08" and thin["state"] == "sampled" and thin["n"] == 4


def test_parity_reports_a_block_and_says_what_it_cannot_see(copy_fixture):
    def rules(path, agent):
        if "OAI-SearchBot" in agent:
            return 403, {}, "Access denied"
        if "ClaudeBot" in agent:
            return 200, {}, "<title>Just a moment...</title>"

    code, document, _ = run_audit(copy_fixture("content-locales"), "--checks", "parity",
                                  rules=rules)
    assert code == 1
    fails = [f for f in document["findings"] if f["level"] == "fail"]
    assert all("OAI-SearchBot" in f["message"] and "address" in f["message"] for f in fails)
    assert any("ClaudeBot" in f["message"] and "challenge" in f["message"]
               for f in document["findings"] if f["level"] == "warn")
    assert "address" in document["caveats"][0]


def test_control_tokens_are_not_fetched_as_agents():
    tokens = {token for token, _ in agents()}
    assert "Google-Extended" not in tokens and "Applebot-Extended" not in tokens
    assert {"Googlebot", "GPTBot", "ChatGPT-User"} <= tokens


def test_crawl_trap_kinds():
    urls = [f"{SITE}/shop?color={i}&size={i}&sort={s}" for i in range(5) for s in "ab"]
    urls += [f"{SITE}/shop?color=1", f"{SITE}/shop?size=1", f"{SITE}/shop?sort=a"]
    urls += [f"{SITE}/search?q={i}" for i in range(25)]
    urls += [f"{SITE}/list?page={i}" for i in range(1, 41)]
    urls += [f"{SITE}/events/2035/01/", f"{SITE}/a?sessionid=1"]
    kinds = {kind for kind, *_ in analyse(urls, 2026)}
    assert kinds == {"session", "facets", "parameters", "pagination", "calendar"}
    assert analyse([f"{SITE}/a?page=2", f"{SITE}/b"], 2026) == []


def test_crawl_trap_from_links(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/index.html", '<p><a href="/">Home</a></p>',
         '<p><a href="/?sid=abc">Home</a></p>')
    code, document, _ = run_audit(root, "--checks", "IDX-07")
    assert code == 1
    assert "session identifier" in document["findings"][0]["message"]


def test_served_basics(copy_fixture, monkeypatch):
    viewport = '<meta name="viewport" content="width=device-width">'
    bad = _html("A", '<h1>A</h1><img src="1.png"><img src="2.png" alt="">')
    good = _html("B", '<h1>B</h1><img src="1.png" alt="part">', description="d").replace(
        "</head>", viewport + "</head>").replace("<nav>", '<nav><img src="logo.png">')
    _parts(monkeypatch, {"a": bad, "b": good})
    context = context_for(copy_fixture("programmatic-recovery"))
    found = audit.run_checks(context, {"served_basics"})["findings"]
    assert all(f["catalog_id"] is None and "/parts/a/" in f["evidence"] for f in found), found
    assert sorted(f["message"] for f in found) == [
        "1 of 2 images in the main content have no alt attribute (50%)",
        "no meta description in the served HTML", "no viewport meta tag"]


def test_images_outside_chrome_count_when_there_is_no_main():
    facts = htmlmeta.extract('<body><header><img src="l"></header><img src="a"></body>', SITE)
    assert (facts.images_with_alt, facts.images_without_alt) == (0, 1)
