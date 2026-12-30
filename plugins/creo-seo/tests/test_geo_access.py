"""Access as each AI agent, against a local server that treats agents differently."""

from __future__ import annotations

import contextlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from creo_seo.geo import access
from test_geo_common import cli, project

PAGE = """<!doctype html><html><head><title>Guide</title>
<meta name="robots" content="index, max-snippet:0"></head><body><h1>Guide</h1>
<p>One two three four five six seven eight nine ten.</p>
<p data-nosnippet>Members only words.</p></body></html>"""
ROBOTS = """User-agent: *
Disallow: /account/

User-agent: Claude-SearchBot
Disallow: /
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        agent = self.headers.get("User-Agent", "")
        status, body, headers = 200, PAGE, {"Content-Type": "text/html"}
        if self.path == "/robots.txt":
            body = ROBOTS
        elif self.path == "/llms.txt":
            status = 404
        elif "OAI-SearchBot" in agent:
            status, body = 403, "no"
        elif "PerplexityBot" in agent:
            status, body = 503, "<title>Just a moment...</title>"
            headers["cf-mitigated"] = "challenge"
        elif "bingbot" in agent:
            body = "<html><head><title>Guide</title></head><body><div id=app></div></body></html>"
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())


@contextlib.contextmanager
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_access_reports_blocks_challenges_and_controls(copy_fixture):
    with server() as base:
        root = project(copy_fixture, local_url=base)
        agents = ["OAI-SearchBot", "PerplexityBot", "bingbot", "Claude-SearchBot",
                  "Google-Extended", "GPTBot"]
        result = cli(root, "geo", "access", "--base", base, "--url",
                     "https://www.example.com/guides/a/",
                     *[w for a in agents for w in ("--agent", a)], code=1)
    rows = {r["agent"]: r for r in result["rows"]}
    assert rows["OAI-SearchBot"]["answer"] == "blocked"
    assert rows["PerplexityBot"]["answer"] == "challenge"
    assert rows["bingbot"]["main_text"] is False
    assert rows["Claude-SearchBot"]["robots_allowed"] is False
    assert rows["Google-Extended"]["answer"] is None
    assert rows["GPTBot"]["answer"] == "ok" and rows["GPTBot"]["main_text"] is True
    page = result["pages"][0]
    assert "max-snippet:0" in page["snippet_controls"]
    assert "data-nosnippet on 1 element(s)" in page["snippet_controls"]
    assert result["classes"]["search"]["answers"]["blocked"] == 1
    ids = {f["id"] for f in result["findings"]}
    assert {"access.blocked", "access.challenge", "access.different_view",
            "access.robots_blocks_search", "access.no_training_decision",
            "access.snippet_control"} <= ids
    assert result["caveats"] == [access.CAVEAT]
    assert result["llms_txt"] == {**result["llms_txt"], "present": False, "state": "measured"}
    assert result["console_setting"]["state"] == "not_read"
    assert (root / "docs/seo/runs/2026-01-15/checks/geo-access.json").is_file()

    report = cli(root, "geo", "report")
    geo = {c["id"]: c for c in report["scorecards"]["geo"]["checks"]}
    assert geo["geo.access"]["result"] == "fail"
    assert geo["geo.llms_txt"]["values"] == {"present": False}
    assert geo["geo.llms_txt"]["result"] == "reported"
    engines = report["scorecards"]["geo"]["engines"]
    chat = {c["id"]: c for c in engines["chatgpt"]["checks"]}
    assert chat["geo.chatgpt.access"]["result"] == "fail"
    assert chat["geo.chatgpt.sampled"]["state"] == "not_read"


def test_classify():
    assert access.classify(200, {}, "Guide") == "ok"
    assert access.classify(403, {}, None) == "blocked"
    assert access.classify(200, {}, "Just a moment...") == "challenge"
    assert access.classify(500, {}, None) == "error"


def test_sample_from_sitemaps(copy_fixture):
    from conftest import local_server
    from creo_seo import live
    from creo_seo.resolver import resolve

    root = copy_fixture("programmatic-recovery")
    with local_server(root / "site") as base:
        path = root / ".creo" / "seo.toml"
        path.write_text(path.read_text().replace("http://localhost:3000", base))
        contract = resolve(None, root).contract
        pairs = access.sitemap_sample(contract, live.View(contract, base), 1)
    families = [family for _, family in pairs]
    assert families and len(families) == len(set(families))
    assert all(url.startswith("https://www.example.com/") for url, _ in pairs)
