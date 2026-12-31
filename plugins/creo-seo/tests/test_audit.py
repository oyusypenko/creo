"""audit run and compare-rendered on copies of the fixtures with seeded faults."""

from __future__ import annotations

import contextlib
import functools
import json
import re
import threading
from datetime import date
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from conftest import run_cli

from creo_seo import audit, live, portfolio
from creo_seo.analyze import loss
from creo_seo.geo import scorecards
from creo_seo.fetch import Response
from creo_seo.resolver import resolve

TODAY = date(2026, 12, 30)


@contextlib.contextmanager
def site_server(root: Path, rules=None):
    """Serve root/site without directory listings and point local_url at it.

    ``rules(path, user_agent)`` may answer instead: (status, headers, body).
    """
    class Handler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def list_directory(self, path):
            self.send_error(404)

        def do_GET(self):
            answer = rules(self.path, self.headers.get("User-Agent", "")) if rules else None
            if answer is None:
                return super().do_GET()
            status, headers, body = answer
            self.send_response(status)
            for name, value in {"Content-Type": "text/html", **headers}.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body.encode())))
            self.end_headers()
            self.wfile.write(body.encode())

    handler = functools.partial(Handler, directory=str(root / "site"))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    contract = root / ".creo" / "seo.toml"
    contract.write_text(re.sub(r'local_url = ".*"', f'local_url = "{url}"', contract.read_text()))
    try:
        yield url
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def fake_web(monkeypatch, pages: dict) -> None:
    """pages: URL -> (status, headers, body); anything else is 404. No network."""
    def fetch(url, policy, **kwargs):
        status, headers, body = pages.get(url, (404, {}, ""))
        if callable(body):
            status, headers, body = body(kwargs.get("user_agent"))
        headers = {"content-type": "text/html", **headers}
        return Response(url, url, status, headers, body.encode(), [], 0.0)

    monkeypatch.setattr(live, "fetch", fetch)


def context_for(root: Path, **options):
    return audit.make_context(resolve(cwd=root), today=TODAY, **options)


def run_audit(root: Path, *extra: str, rules=None):
    with site_server(root, rules):
        code, out, err = run_cli(["--json", "audit", "run", "--local", "--today", "2026-12-30",
                                  *extra], cwd=root)
    return code, json.loads(out) if out else None, err


def ids(document, level="fail"):
    return {f["catalog_id"] for f in document["findings"] if f["level"] == level}


def test_clean_growth_fixture_passes_and_writes_the_findings(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    code, document, _ = run_audit(root)
    assert code == 0, document["findings"]
    saved = json.loads((root / "docs/seo/runs/2026-12-30/checks/audit.json").read_text())
    assert {"generated_at", "findings"} <= set(saved)
    for row in saved["findings"]:
        assert {"id", "catalog_id", "level", "family", "state", "evidence", "message"} <= set(row)
        assert "score" not in row
    reasons = {r["id"]: r["reason"] for r in saved["not_run"]}
    assert reasons["CNT-05"] == "manual"
    assert reasons["CRW-08"].startswith("port needed")
    assert reasons["CRW-07"] == "no script yet"


def test_noindex_that_contradicts_the_sitemap(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/articles/packing-light/index.html", "index, follow", "noindex, follow")
    code, document, _ = run_audit(root)
    assert code == 1
    found = [f for f in document["findings"] if f["catalog_id"] == "IDX-02"]
    assert found[0]["level"] == "fail" and found[0]["family"] == "articles"
    assert "noindex" in found[0]["message"] and found[0]["status"] == "fail"


def test_named_group_missing_a_private_rule(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/robots.txt", "Sitemap:", "User-agent: GPTBot\nAllow: /\n\nSitemap:")
    code, document, _ = run_audit(root, "--checks", "CRW-03")
    assert code == 1
    assert [f["catalog_id"] for f in document["findings"]] == ["CRW-03"]
    assert "gptbot" in document["findings"][0]["message"]


def test_sitemap_shard_answering_500(copy_fixture):
    def rules(path, agent):
        if path == "/sitemap-parts-1.xml":
            return 500, {}, "broken"

    code, document, _ = run_audit(copy_fixture("programmatic-recovery"), rules=rules)
    assert code == 1
    found = [f for f in document["findings"] if f["catalog_id"] == "IDX-05"]
    assert found and "500" in found[0]["message"]
    assert found[0]["evidence"].endswith("/sitemap-parts-1.xml")


def test_the_board_reads_the_findings(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/robots.txt", "Sitemap:", "User-agent: GPTBot\nAllow: /\n\nSitemap:")
    run_audit(root, "--checks", "CRW-03")
    found = list(portfolio._findings(resolve(cwd=root), [{"run_date": "2026-12-30"}]))
    assert ("CRW-03", "fail") in found


def test_disabled_check_is_listed_and_never_fails(copy_fixture):
    root = copy_fixture("content-locales")
    edit(root / "site/robots.txt", "Sitemap:", "User-agent: GPTBot\nAllow: /\n\nSitemap:")
    with (root / ".creo/seo.toml").open("a") as handle:
        handle.write('\n[[checks.disabled]]\nid = "CRW-03"\nreason = "intended"\ndate = "2026-12-01"\n')
    code, document, err = run_audit(root, "--checks", "CRW-03")
    assert code == 0, err
    assert document["findings"] == []
    assert document["disabled"][0]["disabled_reason"] == "intended"


def test_family_limits_the_sample(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    code, document, _ = run_audit(root, "--family", "parts", "--checks", "raw_html,thin_pages")
    assert code == 0 and {f["family"] for f in document["findings"]} <= {"parts"}


def test_a_check_that_does_not_apply_is_said_not_passed(copy_fixture):
    code, document, _ = run_audit(copy_fixture("content-locales"), "--checks", "CRW-02")
    assert code == 0 and document["checks_run"] == []
    assert document["findings"][0]["state"] == "unavailable"


def test_usage_errors_exit_2(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    assert run_cli(["audit", "run", "--checks", "XYZ-99"], cwd=root)[0] == 2
    assert run_cli(["audit", "run", "--family", "nope"], cwd=root)[0] == 2
    assert run_cli(["audit", "run", "--base", "http://127.0.0.1:9"], cwd=root)[0] == 2
    edit(root / ".creo/seo.toml", 'local_url = "http://localhost:3000"\n', "")
    code, _, err = run_cli(["audit", "run", "--local"], cwd=root)
    assert code == 2 and "local_url" in err


def test_compare_rendered(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    rendered = root / "rendered.html"
    rendered.write_text(
        "<html><head><title>M6 bolt</title>"
        '<link rel="canonical" href="https://www.example.com/parts/bolt-m6/">'
        '<script type="application/ld+json">{"@type": "Offer"}</script></head><body>'
        "<h1>M6 bolt</h1><p>Stock and price table that a script loads after the page arrives, "
        "row after row of invented data.</p></body></html>")
    with site_server(root) as base:
        code, out, _ = run_cli(
            ["--json", "audit", "compare-rendered", "--url",
             "https://www.example.com/parts/bolt-m6/", "--rendered-file", str(rendered),
             "--base", base], cwd=root)
    document = json.loads(out)
    messages = " ".join(f["message"] for f in document["findings"])
    assert code == 1
    assert "structured data only after rendering: Offer" in messages
    assert "appear only after rendering" in messages
    assert document["facts"]["main_text_words"]["rendered"] > 15
    assert ids(document) == {"CRW-06"}


def test_family_runs_keep_their_own_files_and_merge_counts_each_finding_once(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    edit(root / "site/robots.txt", "Sitemap:", "User-agent: GPTBot\nAllow: /\n\nSitemap:")
    for family in ("parts", "guides"):  # the site-wide finding is in both
        run_audit(root, "--family", family, "--checks", "CRW-03")
    folder = root / "docs/seo/runs/2026-12-30/checks"
    assert not (folder / "audit.json").exists()
    parts = json.loads((folder / "audit.parts.json").read_text())
    assert parts["family"] == "parts" and (folder / "audit.guides.json").exists()
    code, out, err = run_cli(["--json", "audit", "run", "--merge", "--today", "2026-12-30"],
                             cwd=root)
    assert code == 1, err
    merged = json.loads((folder / "audit.json").read_text())
    assert merged["merged"] == ["checks/audit.guides.json", "checks/audit.parts.json"]
    assert [f["catalog_id"] for f in merged["findings"]] == ["CRW-03"]
    resolved = resolve(cwd=root)
    board = portfolio.issues(resolved, [{"run_date": "2026-12-30"}], [], [], TODAY, {"CRW-03"})
    assert board == {"CRW-03": "open"}
    assert len(loss._check_findings(resolved.contract, "2026-12-30")) == 1
    check = scorecards._audit_check(
        scorecards_run(resolved.contract), ["audit", "audit.guides", "audit.parts"])
    assert check["counts"]["fail"] == 1


def scorecards_run(contract):
    folder = contract.root / "docs/seo/runs/2026-12-30"
    return SimpleNamespace(folder=folder, checks_file=lambda name: json.loads(
        (folder / "checks" / f"{name}.json").read_text()))


def test_merge_without_family_files_is_a_usage_error(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    assert run_cli(["audit", "run", "--merge"], cwd=root)[0] == 2
    assert run_cli(["audit", "run", "--merge", "--family", "parts"], cwd=root)[0] == 2
