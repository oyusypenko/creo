"""The `site` commands against the fixtures, with seeded faults."""

from __future__ import annotations

import contextlib
import json
import re

from conftest import local_server, run_cli

TODAY = ["--today", "2026-12-30"]


@contextlib.contextmanager
def served(root):
    """Serve the fixture copy and point its local_url at the server."""
    with local_server(root / "site") as base:
        path = root / ".creo" / "seo.toml"
        path.write_text(re.sub(r'local_url = ".*?"', f'local_url = "{base}"', path.read_text()))
        yield base


def edit(root, name, old, new):
    path = root / "site" / name
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def site(root, *args):
    code, out, err = run_cli(["site", *args, "--json"], cwd=root)
    assert out, err
    return code, json.loads(out)


def fails(data):
    return [(f["id"], f["url"], f["message"]) for f in data["findings"] if f["level"] == "fail"]


def test_verify_passes_on_every_fixture(copy_fixture):
    for name in ("programmatic-recovery", "content-locales", "prelaunch"):
        root = copy_fixture(name)
        with served(root) as base:
            code, data = site(root, "verify", "--base", base, *TODAY)
        assert (code, fails(data)) == (0, []), name
        assert data["pages"]


def test_named_group_that_lost_a_private_rule(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    with (root / "site" / "robots.txt").open("a") as handle:
        handle.write("\nUser-agent: GPTBot\nDisallow: /search\n")
    with served(root) as base:
        code, data = site(root, "verify", "--base", base, *TODAY)
        robots_code, robots = site(root, "robots", "--url", base, "--agent", "GPTBot")
    assert code == 1 and [f[0] for f in fails(data)] == ["CRW-03"]
    assert "/account/" in fails(data)[0][2]
    assert robots_code == 0 and robots["agents"]["GPTBot"]["group"] == "gptbot"
    assert any(f["id"] == "CRW-03" and f["level"] == "warn" for f in robots["findings"])


def test_sitemap_child_that_answers_an_error(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    (root / "site" / "sitemap-parts-1.xml").unlink()
    with served(root) as base:
        code, data = site(root, "sitemaps", "--url", base, *TODAY)
        verify_code, verify = site(root, "verify", "--base", base, *TODAY)
    assert code == verify_code == 1
    assert [c["status"] for c in data["sitemaps"]] == [200, 404, 200]
    assert data["families"]["parts"] == 0 and data["families"]["guides"] == 1
    assert ("IDX-05", "https://www.example.com/sitemap-parts-1.xml") in [f[:2] for f in fails(verify)]


def test_noindex_page_listed_in_sitemap(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    edit(root, "parts/bolt-m6/index.html", "index, follow", "noindex")
    with served(root) as base:
        code, data = site(root, "verify", "--base", base, *TODAY)
    assert code == 1
    assert [f[:2] for f in fails(data)] == [("IDX-02", "https://www.example.com/parts/bolt-m6/")]
    assert "noindex" in fails(data)[0][2]


def test_canonical_pointing_elsewhere_and_disabled_check(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    edit(root, "guides/choosing-a-bolt/index.html",
         'canonical" href="https://www.example.com/guides/choosing-a-bolt/"',
         'canonical" href="https://www.example.com/"')
    with served(root) as base:
        code, data = site(root, "verify", "--base", base, "--sample", "0", *TODAY)
        assert code == 1 and "canonical points at" in fails(data)[0][2]
        with (root / ".creo" / "seo.toml").open("a") as handle:
            handle.write('\n[[checks.disabled]]\nid = "IDX-02"\nreason = "known"\ndate = 2026-01-01\n')
        code, data = site(root, "verify", "--base", base, *TODAY)
    assert code == 0 and data["disabled"][0]["disabled_reason"] == "known"


def test_prelaunch_site_that_allows_everything(copy_fixture):
    root = copy_fixture("prelaunch")
    (root / "site" / "robots.txt").write_text("User-agent: *\nAllow: /\n")
    with served(root) as base:
        code, data = site(root, "robots", "--url", base)
        verify_code, verify = site(root, "verify", "--base", base, *TODAY)
    assert code == verify_code == 1
    assert {f[0] for f in fails(data)} == {"LCH-01"}
    assert "LCH-01" in {f[0] for f in fails(verify)}


def test_launched_site_blocked_from_the_root(copy_fixture):
    root = copy_fixture("content-locales")
    (root / "site" / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    with served(root) as base:
        code, data = site(root, "robots", "--url", base)
    assert code == 1 and len(fails(data)) == 3
    assert set(data["sample_paths"]) == {"/", "articles", "home"}


def test_page_structured_data_and_crawl(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    gone = "https://www.example.com/parts/discontinued-clip/"
    with served(root) as base:
        code, data = site(root, "page", gone, "--base", base, "--as", "bingbot")
        sd_code, sd = site(root, "structured-data", gone, "--base", base)
        crawl_code, crawled = site(root, "crawl", "--base", base)
        refused, _, _ = run_cli(["site", "crawl", "--ignore-robots"], cwd=root)
    assert code == 0 and data["pages"][0]["reasons"] == ["noindex in meta"]
    assert sd_code == 1 and sd["findings"][0]["property"] == "offers|review|aggregateRating"
    assert crawl_code == 0 and len(crawled["pages"]) == 6
    assert refused == 2


def test_freshness(copy_fixture):
    root = copy_fixture("content-locales")
    (root / "content").mkdir()
    (root / "content" / "a.md").write_text("# Packing list 2024\n")
    code, data = site(root, "freshness", "content/**/*.md", *TODAY)
    assert code == 1 and fails(data)[0][:2] == ("CNT-06", "content/a.md:1")
    assert run_cli(["site", "freshness", "none/*.md"], cwd=root)[0] == 2


def extra_file(root, name, text):
    (root / "docs" / "seo" / name).write_text(text)


def test_canaries_must_answer_200_and_be_indexable(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    extra_file(root, "canaries.txt", "# kept alive\n/parts/bolt-m6/\n"
               "https://www.example.com/guides/choosing-a-bolt/\n")
    with served(root) as base:
        assert site(root, "verify", "--base", base, *TODAY)[0] == 0
        extra_file(root, "canaries.txt", "/parts/bolt-m6/\n/no-such-page/\n")
        code, data = site(root, "verify", "--base", base, *TODAY)
    assert code == 1
    assert {f[1] for f in fails(data)} == {"https://www.example.com/no-such-page/"}


def test_expected_redirects(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    with served(root) as base:
        # The local server redirects a directory without its slash with 301.
        extra_file(root, "expected-redirects.txt",
                   "/parts/bolt-m6 -> /parts/bolt-m6/ 301\n/parts/hinge-40 -> /parts/hinge-40/\n")
        assert site(root, "verify", "--base", base, *TODAY)[0] == 0
        extra_file(root, "expected-redirects.txt",
                   "/parts/bolt-m6 -> /parts/hinge-40/\n/parts/hinge-40 -> /parts/hinge-40/ 302\n"
                   "/parts/bolt-m6/ -> /parts/bolt-m6/\nnonsense\n")
        code, data = site(root, "verify", "--base", base, *TODAY)
    messages = " / ".join(f[2] for f in fails(data))
    assert code == 1 and len(fails(data)) == 4
    for text in ("expected https://www.example.com/parts/hinge-40/", "expected 302",
                 "does not redirect", "nonsense"):
        assert text in messages


def test_min_listed_floor_fails_sitemaps_and_verify(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    contract = root / ".creo" / "seo.toml"
    text = contract.read_text()
    assert 'id = "parts"' in text
    contract.write_text(text.replace('id = "parts"', 'id = "parts"\nmin_listed = 100000'))
    with served(root) as base:
        for args in (("sitemaps", "--url", base), ("verify", "--base", base)):
            code, data = site(root, *args, *TODAY)
            assert code == 1 and any("min_listed 100000" in f[2] for f in fails(data)), args
        contract.write_text(contract.read_text().replace("min_listed = 100000", "min_listed = 1"))
        code, data = site(root, "verify", "--base", base, *TODAY)
        assert not any("min_listed" in f[2] for f in fails(data))
