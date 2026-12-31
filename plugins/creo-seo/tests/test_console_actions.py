"""console preview, do and record, and every precondition. No network."""

from __future__ import annotations

import json

import pytest

from creo_seo import cli, live, runstore
from creo_seo.console import actions, preconditions
from creo_seo.fetch import FetchError, Response
from creo_seo.resolver import resolve

SITE = "https://www.example.com"
TODAY = "2027-01-04"
GUIDE = f"{SITE}/guides/choosing-a-hinge/"
LEDGER = "docs/seo/ledgers/console-actions.jsonl"


def page(url: str, *, robots: str = "", canonical: str | None = "self") -> tuple[int, str]:
    head = f'<meta name="robots" content="{robots}">' if robots else ""
    if canonical:
        head += f'<link rel="canonical" href="{url if canonical == "self" else canonical}">'
    return 200, f"<html><head><title>t</title>{head}</head><body><p>text</p></body></html>"


def urlset(*locs: str) -> str:
    return "<urlset>" + "".join(f"<url><loc>{u}</loc></url>" for u in locs) + "</urlset>"


def index(*locs: str) -> str:
    inner = "".join(f"<sitemap><loc>{u}</loc></sitemap>" for u in locs)
    return f"<sitemapindex>{inner}</sitemapindex>"


@pytest.fixture
def web(monkeypatch):
    """url -> (status, body); everything else answers 404."""
    pages = {
        f"{SITE}/robots.txt": (200, f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n"),
        f"{SITE}/sitemap.xml": (200, index(f"{SITE}/sitemap-pages.xml")),
        f"{SITE}/sitemap-pages.xml": (200, urlset(GUIDE)),
        GUIDE: page(GUIDE),
    }
    seen: list[str] = []

    def fake(url, policy, **kwargs):
        seen.append(url)
        status, body = pages.get(url, (404, "no"))
        if status == 0:
            raise FetchError("request failed")
        return Response(url, url, status, {"content-type": "text/html"}, body.encode(), [], 0.0)

    monkeypatch.setattr(live, "fetch", fake)
    pages["seen"] = seen
    return pages


@pytest.fixture
def root(copy_fixture):
    return copy_fixture("programmatic-recovery")


def run(root, *args) -> int:
    return cli.main(["--cwd", str(root), *args, "--today", TODAY])


def ledger(root) -> str:
    return (root / LEDGER).read_text(encoding="utf-8")


def lines(root) -> list[dict]:
    return [json.loads(line) for line in ledger(root).splitlines()]


def no_approvals(root):
    (root / "docs/seo/approvals.toml").write_text("")


def test_unapproved_action_exits_4_and_ledger_is_unchanged(web, root, capsys):
    no_approvals(root)
    before = ledger(root)
    assert run(root, "console", "do", "console.request_indexing", "--target", GUIDE) == 4
    assert run(root, "console", "record", "console.request_indexing", "--target", GUIDE,
               "--result", "ok") == 4
    assert run(root, "console", "preview", "console.request_indexing", "--target", GUIDE) == 4
    assert ledger(root) == before
    assert "needs the owner's approval" in capsys.readouterr().err


def test_approved_browser_action_prints_recipe_then_records(web, root, capsys):
    before = ledger(root)
    assert run(root, "console", "do", "console.request_indexing", "--target",
               "/guides/choosing-a-hinge/") == 0
    text = capsys.readouterr().out
    assert "## Request indexing" in text and "console record console.request_indexing" in text
    assert ledger(root) == before
    assert run(root, "console", "record", "console.request_indexing", "--target", GUIDE,
               "--result", "ok", "--note", "state before: not on the index") == 0
    assert lines(root)[-1]["approval"] == "A-2026-12-07-2"
    assert lines(root)[-1]["result"] == "ok"
    # once per target per 30 days
    assert run(root, "console", "do", "console.request_indexing", "--target", GUIDE) == 1


@pytest.mark.parametrize("path", ["/parts/bolt-m6/", "/categories/fasteners/"])
def test_templated_page_is_refused_without_a_request(web, root, path):
    before = ledger(root)
    assert run(root, "console", "do", "console.request_indexing", "--target", SITE + path) == 1
    assert SITE + path not in web["seen"]
    assert ledger(root) == before


@pytest.mark.parametrize("served", [
    (404, "gone"), page(GUIDE, robots="noindex"), page(GUIDE, canonical=f"{SITE}/other/"),
    page(GUIDE, canonical=None), (0, "")])
def test_request_indexing_needs_a_live_indexable_self_canonical_page(web, root, served):
    web[GUIDE] = served
    assert run(root, "console", "preview", "console.request_indexing", "--target", GUIDE) == 1


def test_request_indexing_refuses_another_host(web, root):
    assert run(root, "console", "do", "console.request_indexing", "--target",
               "https://www.example.org/guides/a/") == 1
    assert web["seen"] == []


def test_log_refusal_writes_one_line_that_counts_towards_no_cap(web, root):
    no_approvals(root)
    count = len(lines(root))
    assert run(root, "console", "do", "console.request_indexing", "--target", GUIDE,
               "--log-refusal") == 4
    entry = lines(root)[-1]
    assert len(lines(root)) == count + 1
    assert (entry["action"], entry["result"]) == ("console.request_indexing", "refused")
    (root / "docs/seo/approvals.toml").write_text(
        '[[approval]]\nid = "A-1"\ndate = 2027-01-01\nby = "owner"\n'
        'action = "console.request_indexing"\nlimit = "one"\nconditions = ""\nsource = "test"\n')
    assert run(root, "console", "do", "console.request_indexing", "--target", GUIDE) == 0


@pytest.mark.parametrize("name", ["floor.indexing_api_ineligible", "floor.url_removal",
                                  "console.remove_url"])
def test_floor_and_unknown_actions_are_refused_by_name(web, root, capsys, name):
    before = ledger(root)
    for verb in ("do", "preview"):
        assert run(root, "console", verb, name, "--target", GUIDE) == 1
    assert run(root, "console", "record", name, "--target", GUIDE, "--result", "ok") == 1
    assert name in capsys.readouterr().err
    assert ledger(root) == before


def allow(root, action):
    path = root / "docs/seo/approvals.toml"
    path.write_text(path.read_text() + f'\n[[approval]]\nid = "A-T"\ndate = 2027-01-01\n'
                    f'by = "owner"\naction = "{action}"\nlimit = "x"\nconditions = ""\n'
                    'source = "test"\n')


OLD = f"{SITE}/sitemap-old.xml"


@pytest.mark.parametrize("status", [404, 410])
def test_stale_sitemap_that_is_gone_and_unlisted_may_go(web, root, status):
    allow(root, "console.sitemap.delete_stale")
    web[OLD] = (status, "")
    assert run(root, "console", "do", "console.sitemap.delete_stale", "--target", OLD) == 0


def test_live_sitemap_is_never_deleted(web, root, capsys):
    allow(root, "console.sitemap.delete_stale")
    web[OLD] = (200, urlset())
    assert run(root, "console", "do", "console.sitemap.delete_stale", "--target", OLD) == 1
    assert "floor: a live sitemap is never deleted" in capsys.readouterr().out


@pytest.mark.parametrize("change", [
    {OLD: (500, "")}, {OLD: (301, "")}, {OLD: (0, "")},
    {f"{SITE}/sitemap.xml": (200, index(OLD))},
    {f"{SITE}/sitemap.xml": (503, "")},
    {f"{SITE}/robots.txt": (503, "")}])
def test_stale_delete_refused(web, root, change):
    allow(root, "console.sitemap.delete_stale")
    web.update(change)
    assert run(root, "console", "do", "console.sitemap.delete_stale", "--target", OLD) == 1


def test_sitemap_submit_preconditions(web, root):
    do = ("console", "do", "console.sitemap.submit", "--target")
    assert run(root, *do, f"{SITE}/sitemap-pages.xml") == 0
    assert run(root, *do, f"{SITE}/sitemap.xml") == 0
    web[OLD] = (200, urlset())
    assert run(root, *do, OLD) == 1  # not listed
    web[f"{SITE}/sitemap-pages.xml"] = (404, "")
    assert run(root, *do, f"{SITE}/sitemap-pages.xml") == 1


def test_paused_project_does_nothing(web, root):
    contract = root / ".creo/seo.toml"
    contract.write_text(contract.read_text().replace(
        "paused = false", 'paused = true\npaused_reason = "x"\npaused_date = 2027-01-01'))
    assert run(root, "console", "do", "console.sitemap.submit", "--target",
               f"{SITE}/sitemap.xml") == 1


def fixed_urls(web):
    urls = [f"{SITE}/guides/g{i}/" for i in range(5)]
    for url in urls:
        web[url] = page(url)
    return urls


def verified(urls):
    return [part for url in urls for part in ("--verified", url)]


def test_validate_fix(web, root):
    allow(root, "console.validate_fix")
    urls = fixed_urls(web)
    do = ["console", "do", "console.validate_fix", "--group"]
    assert run(root, *do, "server-error", *verified(urls)) == 0
    assert run(root, *do, "server-error", *verified(urls[:4])) == 1
    assert run(root, *do, "server-error", *verified(urls[:4] + urls[:1])) == 1
    for group in ("noindex", "crawled-not-indexed", "soft-404", "made-up"):
        assert run(root, *do, group, *verified(urls)) == 1
    web[urls[2]] = (500, "")
    assert run(root, *do, "server-error", *verified(urls)) == 1
    assert run(root, "console", "record", "console.validate_fix", "--group", "server-error",
               "--result", "ok") == 0
    assert lines(root)[-1]["target"] == "server-error"


def test_validate_fix_target_must_be_the_group(web, root):
    assert run(root, "console", "do", "console.validate_fix", "--group", "server-error",
               "--target", "other") == 2


def test_quality_groups_are_never_allowed():
    groups = preconditions.reason_groups()
    assert not set(groups["allowed"]) & set(groups["never"])
    assert {"noindex", "crawled-not-indexed", "discovered-not-indexed"} <= set(groups["never"])


def test_every_browser_action_has_a_recipe_section():
    for action in actions.AGENT_CONDITIONS:
        assert actions.recipe(action), action


def test_actions_lists_the_vocabulary(root, capsys):
    assert run(root, "--json", "console", "actions") == 0
    data = json.loads(capsys.readouterr().out)
    rows = {r["action"]: r for r in data["actions"]}
    assert rows["console.sitemap.submit"]["allowed"] is True
    assert rows["indexnow.ping"]["code"] == 4
    assert rows["panel.run"]["mode"] == "other"
    assert "floor.url_removal" in data["floor"]


class _Submit:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def sitemaps(self):
        return self

    def submit(self, **kwargs):
        self.calls.append(kwargs)
        return self

    def execute(self):
        if self.fail:
            raise RuntimeError("boom")
        return {}


def use_api(root):
    contract = root / ".creo/seo.toml"
    contract.write_text(contract.read_text() + '\n[sources.sitemaps_status]\n'
                        'access = "api"\nproperty = "sc-domain:example.com"\n')


@pytest.mark.parametrize("fail, code, result", [(False, 0, "ok"), (True, 1, "failed")])
def test_sitemap_submit_through_the_api(web, root, monkeypatch, fail, code, result):
    use_api(root)
    service = _Submit(fail)
    monkeypatch.setattr(actions, "write_service", lambda source: service)
    target = f"{SITE}/sitemap.xml"
    assert run(root, "console", "do", "console.sitemap.submit", "--target", target) == code
    assert service.calls == [{"siteUrl": "sc-domain:example.com", "feedpath": target}]
    assert lines(root)[-1]["result"] == result


def test_missing_client_library_exits_3_and_writes_nothing(web, root, monkeypatch):
    use_api(root)
    monkeypatch.setenv("GSC_KEY_FILE", "/nonexistent/key.json")
    before = ledger(root)
    assert run(root, "console", "do", "console.sitemap.submit", "--target",
               f"{SITE}/sitemap.xml") == 3
    assert ledger(root) == before
    assert actions.is_script(resolve(None, root).contract, "console.sitemap.submit")


def test_record_log_refusal_writes_the_plain_action_name(web, root):
    no_approvals(root)
    assert run(root, "console", "record", "console.request_indexing", "--target", GUIDE,
               "--result", "ok", "--log-refusal") == 4
    entry = lines(root)[-1]
    assert (entry["action"], entry["result"]) == ("console.request_indexing", "refused")


def test_owner_said_on_do_and_record(web, root, capsys, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    no_approvals(root)
    target = "https://www.example.com/sitemaps/old.xml"
    web[target] = (404, "")
    web["https://www.example.com/sitemap.xml"] = (200, index())
    args = ["console.sitemap.delete_stale", "--target", target, "--today", "2026-12-30"]
    said = ["--owner-said", "yes, remove it"]
    assert run(root, "console", "do", *args) == 4
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    assert run(root, "console", "do", *args, *said) == 4
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    capsys.readouterr()
    assert run(root, "console", "do", *args, *said) == 0
    assert "--owner-said" in capsys.readouterr().out
    assert run(root, "console", "record", *args, "--result", "ok", *said) == 0
    entry = lines(root)[-1]
    assert entry["approval"] == "session" and 'owner said: "yes, remove it"' in entry["note"]


def test_owner_said_is_refused_in_an_unattended_run(web, root, capsys, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    no_approvals(root)
    target = "https://www.example.com/sitemaps/old.xml"
    web[target] = (404, "")
    web["https://www.example.com/sitemap.xml"] = (200, index())
    args = ["console.sitemap.delete_stale", "--target", target, "--owner-said", "yes, remove it"]
    contract = resolve(None, root).contract
    runstore.save_json(contract, "2020-01-01", "plan.json", {"unattended": True})
    assert run(root, "console", "do", *args) == 0  # another run date: not this action's run
    assert run(root, "console", "do", *args, "--run-date", "2020-01-01") == 4
    runstore.save_json(contract, TODAY, "plan.json", {"unattended": True})
    capsys.readouterr()
    assert run(root, "console", "do", *args) == 4
    assert "unattended" in "".join(capsys.readouterr())
    assert run(root, "console", "record", *args, "--result", "ok") == 4


def test_preview_shows_the_repeat_window(web, root, capsys):
    args = ("console", "preview", "console.request_indexing", "--target", GUIDE)
    assert run(root, *args) == 0
    assert "repeat window: once per target per 30 day(s)" in capsys.readouterr().out
    assert run(root, "console", "record", "console.request_indexing", "--target", GUIDE,
               "--result", "ok") == 0
    capsys.readouterr()
    assert run(root, *args) == 1
    assert "last requested on " in capsys.readouterr().out
    assert run(root, "--json", *args) == 1
    decision = json.loads(capsys.readouterr().out)["decision"]
    assert (decision["last_done"], decision["allowed_again"]) == (TODAY, "2027-02-03")


def test_preview_that_needs_approval_still_shows_the_window(web, root, capsys):
    (root / "docs/seo/approvals.toml").write_text("# none\n", encoding="utf-8")
    args = ("console", "preview", "console.request_indexing", "--target", GUIDE)
    assert run(root, *args) == 4
    out = capsys.readouterr().out
    assert "repeat window: once per target per 30 day(s)" in out
    assert "no earlier request for this target is in the ledger" in out
    with (root / LEDGER).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"at": "2026-10-01T08:00:00Z", "action": "console.request_indexing",
                                 "target": GUIDE, "result": "ok", "approval": "session",
                                 "run_date": "2026-10-01", "note": ""}) + "\n")
    assert run(root, *args) == 4
    assert "last requested on 2026-10-01, the window ended on" in capsys.readouterr().out
    assert run(root, "approvals", "check", "console.request_indexing", "--target", GUIDE) == 4
    out = capsys.readouterr().out
    assert "NOT allowed" in out and "last requested on 2026-10-01" in out
