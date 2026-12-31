"""Reading pages through the guarded fetch, on a local server only."""

from __future__ import annotations

import contextlib
import http.server
import re
import threading

import pytest

from conftest import local_server
from creo_seo import live
from creo_seo.fetch import FetchPolicy
from creo_seo.resolver import resolve

PAGE = ('<html><head><title>T</title><link rel="canonical" href="https://www.example.com/a/">'
        "</head><body><p>text</p></body></html>")


@contextlib.contextmanager
def redirecting(location):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/a/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("X-Robots-Tag", "otherbot: noindex")
                self.end_headers()
                self.wfile.write(PAGE.encode())
            else:
                self.send_response(301)
                self.send_header("Location", location)
                self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def view_for(copy_fixture, base):
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    path.write_text(re.sub(r'local_url = ".*?"', f'local_url = "{base}"', path.read_text()))
    return live.View(resolve(None, root).contract, base)


def test_public_redirect_stays_local_and_canonical_is_public(copy_fixture):
    with redirecting("https://www.example.com/a/") as base:
        view = view_for(copy_fixture, base)
        facts = live.page_facts("https://www.example.com/old", view.policy, view=view)
        direct = live.page_facts("https://www.example.com/a/", view.policy, view=view)
    assert facts["chain"] == [["https://www.example.com/old", 301]]
    assert facts["final_url"] == "https://www.example.com/a/" and facts["status"] == 200
    assert live.indexable(facts) == (False, ["redirects to https://www.example.com/a/"])
    assert live.indexable(direct) == (True, [])


def test_refusal_is_not_read(copy_fixture):
    with redirecting("http://other.example.net/") as base:
        view = view_for(copy_fixture, base)
        facts = live.page_facts("https://www.example.com/old", view.policy, view=view)
    assert facts["state"] == "not_read" and facts["reason"] == "host_not_allowed"
    refused = live.page_facts("https://other.example.net/", FetchPolicy(frozenset()))
    assert refused["state"] == "not_read"
    assert live.indexable(refused)[0] is False


def test_plain_policy_without_view(tmp_path):
    (tmp_path / "index.html").write_text("<title>x</title>")
    with local_server(tmp_path) as base:
        facts = live.page_facts(base + "/", FetchPolicy(frozenset(), local_url=base))
    assert facts["status"] == 200 and facts["title"] == "x"


@pytest.mark.parametrize("extra, expected", [
    ({"robots_meta": "noindex, follow"}, "noindex in meta"),
    ({"x_robots_tag": "noindex"}, "noindex in header"),
    ({"x_robots_tag": "googlebot: nofollow, noindex"}, "noindex in header"),
    ({"canonical": "https://www.example.com/b/"}, "canonical points at https://www.example.com/b/"),
    ({"status": 404}, "status 404"),
])
def test_not_indexable(extra, expected):
    facts = {"status": 200, "final_url": "https://www.example.com/a/", "chain": [], **extra}
    assert live.indexable(facts) == (False, [expected])
