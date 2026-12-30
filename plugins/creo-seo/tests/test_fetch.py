"""Tests for the guarded fetch function. Only loopback servers are used."""

from __future__ import annotations

import argparse
import contextlib
import gzip
import json
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from creo_seo import fetch as fetch_module  # noqa: E402
from creo_seo.fetch import FetchError, FetchPolicy, FetchRefused, fetch  # noqa: E402

SECRET_QUERY = "?key=abc123"


class Handler(BaseHTTPRequestHandler):
    """Behaviour is chosen by the path; every request is recorded on the server."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.server.bodies.append(self.rfile.read(length))
        self.do_GET()

    do_PUT = do_POST

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.server.seen.append((self.command, self.path, dict(self.headers)))
        path = self.path.split("?")[0]
        if path in self.server.redirects:
            status, location = self.server.redirects[path]
            self._answer(status, b"moved", {"Location": location})
        elif path == "/big":
            self._answer(200, b"x" * 5000)
        elif path == "/big-unsized":
            self._answer(200, b"x" * 5000, length=False)
        elif path == "/slow":
            time.sleep(1.0)
            self._answer(200, b"late")
        elif path == "/drip":
            self.send_response(200)
            self.end_headers()
            with contextlib.suppress(OSError):
                for _ in range(40):
                    self.wfile.write(b".")
                    time.sleep(0.05)
        elif path == "/gzip":
            self._answer(200, gzip.compress(b"hello " * 10), {"Content-Encoding": "gzip"})
        elif path == "/bomb":
            self._answer(200, gzip.compress(b"0" * 100_000), {"Content-Encoding": "gzip"})
        elif path == "/short":
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"only this")
        elif path == "/latin":
            self._answer(200, "caf\u00e9".encode("latin-1"),
                         {"Content-Type": "text/plain; charset=latin-1"})
        else:
            self._answer(200, b"ok")

    def _answer(self, status, body, headers=None, length=True):
        with contextlib.suppress(OSError):
            self.send_response(status)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            if length:
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)


@contextlib.contextmanager
def serve():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.seen, server.redirects, server.bodies = [], {}, []
    server.base = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


@pytest.fixture(autouse=True)
def no_user_files(tmp_path, monkeypatch):
    """redact() reads the credentials file: keep it away from the real home."""
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_CREDENTIALS_FILE", raising=False)


@pytest.fixture
def server():
    with serve() as running:
        yield running


def local_policy(server, **options) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=frozenset(), local_url=server.base, **options)


def refused(url, policy, **options) -> FetchRefused:
    with pytest.raises(FetchRefused) as caught:
        fetch(url, policy, **options)
    return caught.value


def fake_dns(monkeypatch, *addresses):
    def getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET6 if ":" in a else socket.AF_INET, socket.SOCK_STREAM, 6, "",
             (a, port, 0, 0) if ":" in a else (a, port))
            for a in addresses
        ]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def public_policy(**options) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=frozenset({"site.example.com"}), **options)


@pytest.mark.parametrize("url", ["file:///etc/hosts", "ftp://site.example.com/x", "gopher://a/"])
def test_non_http_scheme_is_refused(url):
    assert refused(url, public_policy()).code == "scheme"


def test_host_outside_the_allowlist_is_refused(monkeypatch):
    fake_dns(monkeypatch, "93.184.216.34")
    assert refused("https://other.example.org/", public_policy()).code == "host_not_allowed"


@pytest.mark.parametrize("url", ["http://", "http://site.example.com:notaport/",
                                 "http://other.example.org\\@site.example.com/"])
def test_malformed_url_is_refused(monkeypatch, url):
    fake_dns(monkeypatch, "93.184.216.34")
    assert refused(url, public_policy()).code == "host_not_allowed"


def test_wildcard_entry_allows_subdomains_only():
    policy = FetchPolicy(allowed_hosts=frozenset({"*.example.com"}))
    assert policy.is_allowed("a.example.com")
    assert policy.is_allowed("b.a.example.com")
    assert not policy.is_allowed("example.com")
    assert not policy.is_allowed("badexample.com")


def test_no_fetch_list_wins_for_allowed_host_and_subdomains():
    policy = FetchPolicy(
        allowed_hosts=frozenset({"example.org", "*.example.org"}),
        no_fetch=frozenset({"Example.ORG."}),
    )
    for url in ("https://example.org/", "https://shop.example.org/x", "https://EXAMPLE.org./"):
        assert refused(url, policy).code == "no_fetch_list"


def test_no_fetch_list_wins_over_local_url(server):
    policy = local_policy(server, no_fetch=frozenset({"127.0.0.1"}))
    assert refused(server.base, policy).code == "no_fetch_list"
    assert server.seen == []


@pytest.mark.parametrize(
    "address",
    ["10.0.0.5", "172.16.1.1", "192.168.1.10", "127.0.0.1", "0.0.0.0", "100.64.0.1",
     "169.254.10.1", "169.254.169.254", "224.0.0.1", "::1", "fe80::1", "fd00:ec2::254",
     "::ffff:127.0.0.1", "64:ff9b::a00:1", "2002:7f00:1::"],
)
def test_non_public_addresses_are_refused(monkeypatch, address):
    fake_dns(monkeypatch, address)
    assert refused("http://site.example.com/", public_policy()).code == "private_address"


def test_one_private_address_among_public_ones_is_refused(monkeypatch):
    fake_dns(monkeypatch, "93.184.216.34", "10.0.0.1")
    assert refused("http://site.example.com/", public_policy()).code == "private_address"


def test_local_url_exemption_covers_loopback_only(monkeypatch):
    policy = FetchPolicy(allowed_hosts=frozenset(), local_url="http://dev.example.test:3000")
    fake_dns(monkeypatch, "169.254.169.254")
    assert refused("http://dev.example.test:3000/", policy).code == "private_address"


def test_local_url_covers_one_origin_only(server):
    policy = local_policy(server)
    with serve() as other:
        assert refused(other.base, policy).code == "host_not_allowed"
        allowed = FetchPolicy(allowed_hosts=frozenset({"127.0.0.1"}), local_url=server.base)
        assert refused(other.base, allowed).code == "private_address"
        assert other.seen == []


def test_connection_goes_to_the_checked_address(monkeypatch, server):
    """One lookup only, and the original name is kept in the Host header."""
    port = server.server_address[1]
    lookups = []

    def getaddrinfo(host, requested, *args, **kwargs):
        lookups.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    policy = FetchPolicy(allowed_hosts=frozenset(), local_url=f"http://dev.example.test:{port}")
    response = fetch(f"http://dev.example.test:{port}/", policy, headers={"Host": "evil.example"})
    assert response.status == 200
    assert lookups == ["dev.example.test"]
    assert server.seen[0][2]["Host"] == f"dev.example.test:{port}"


def test_redirect_chain_is_recorded(server):
    server.redirects = {"/a": (301, "/b"), "/b": (302, f"{server.base}/c")}
    response = fetch(f"{server.base}/a", local_policy(server))
    assert response.status == 200 and response.body == b"ok"
    assert response.url == f"{server.base}/a"
    assert response.final_url == f"{server.base}/c"
    assert response.chain == [(f"{server.base}/a", 301), (f"{server.base}/b", 302)]


def test_redirect_is_returned_when_not_following(server):
    server.redirects = {"/a": (301, "/b")}
    response = fetch(f"{server.base}/a", local_policy(server), follow=False)
    assert response.status == 301 and response.headers["location"] == "/b"
    assert response.chain == [] and response.body == b"moved"


@pytest.mark.parametrize("method", ["POST", "PUT"])
def test_request_body_is_sent(server, method):
    response = fetch(f"{server.base}/x", local_policy(server), method=method,
                     data=b'{"a":1}', content_type="application/json")
    assert response.status == 200 and response.body == b"ok"
    assert server.bodies == [b'{"a":1}']
    assert server.seen[0][0] == method
    assert server.seen[0][2]["Content-Type"] == "application/json"


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_request_with_a_body_is_never_resent_on_redirect(server, status):
    server.redirects = {"/a": (status, "/b")}
    response = fetch(f"{server.base}/a", local_policy(server), method="POST", data=b"payload")
    assert response.status == status and response.headers["location"] == "/b"
    assert response.final_url == f"{server.base}/a" and response.chain == []
    assert [(m, p) for m, p, _ in server.seen] == [("POST", "/a")]
    assert server.bodies == [b"payload"]


def test_redirect_to_a_private_address_is_refused(server):
    with serve() as private:
        server.redirects = {"/a": (302, f"{private.base}/secret")}
        policy = FetchPolicy(allowed_hosts=frozenset({"127.0.0.1"}), local_url=server.base)
        assert refused(f"{server.base}/a", policy).code == "private_address"
        assert private.seen == []


def test_redirect_to_a_refused_host_or_scheme_raises(server):
    server.redirects = {"/a": (302, "http://other.example.org/"), "/f": (302, "file:///etc/hosts")}
    assert refused(f"{server.base}/a", local_policy(server)).code == "host_not_allowed"
    assert refused(f"{server.base}/f", local_policy(server)).code == "scheme"


def test_too_many_redirects(server):
    server.redirects = {"/loop": (302, "/loop")}
    error = refused(f"{server.base}/loop", local_policy(server, max_redirects=3))
    assert error.code == "too_many_redirects"
    assert len(server.seen) == 4


def test_credential_headers_are_dropped_on_a_new_origin(server, monkeypatch):
    with serve() as other:
        port = other.server_address[1]
        real = socket.getaddrinfo

        def getaddrinfo(host, requested, *args, **kwargs):
            if host == "site.example.com":
                return real("127.0.0.1", port, *args, **kwargs)
            return real(host, requested, *args, **kwargs)

        monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
        monkeypatch.setattr(fetch_module, "_is_public", lambda address: True)
        server.redirects = {"/a": (302, f"http://site.example.com:{port}/x")}
        fetch(f"{server.base}/a", local_policy_with_site(server),
              headers={"Authorization": "Bearer t0ken", "X-Trace": "1"})
        assert "Authorization" in server.seen[0][2]
        assert "Authorization" not in other.seen[0][2]
        assert other.seen[0][2]["X-Trace"] == "1"


def local_policy_with_site(server) -> FetchPolicy:
    return FetchPolicy(allowed_hosts=frozenset({"site.example.com"}), local_url=server.base)


@pytest.mark.parametrize("path", ["/big", "/big-unsized"])
def test_body_larger_than_max_bytes(server, path):
    assert refused(server.base + path, local_policy(server, max_bytes=1000)).code == "too_large"


def test_decompressed_body_is_capped(server):
    assert refused(server.base + "/bomb", local_policy(server, max_bytes=2000)).code == "too_large"


@pytest.mark.parametrize("path", ["/slow", "/drip"])
def test_timeout_covers_the_whole_request(server, path):
    started = time.monotonic()
    assert refused(server.base + path, local_policy(server, timeout=0.3)).code == "timeout"
    assert time.monotonic() - started < 1.5


def test_truncated_body_is_an_error(server):
    with pytest.raises(FetchError):
        fetch(server.base + "/short", local_policy(server))


def test_gzip_response_is_decoded(server):
    response = fetch(server.base + "/gzip", local_policy(server))
    assert response.body == b"hello " * 10
    assert response.headers["content-encoding"] == "gzip"


def test_head_request(server):
    response = fetch(server.base + "/big", local_policy(server, max_bytes=10), method="HEAD")
    assert response.status == 200 and response.body == b""
    assert response.headers["content-length"] == "5000"
    assert server.seen[0][0] == "HEAD"


def test_text_uses_the_declared_charset(server):
    assert fetch(server.base + "/latin", local_policy(server)).text() == "caf\u00e9"


def test_user_agent_can_be_overridden(server):
    fetch(server.base, local_policy(server))
    fetch(server.base, local_policy(server), user_agent="TestBot/1.0")
    assert server.seen[0][2]["User-Agent"] == "creo-seo/2.0 (+site audit)"
    assert server.seen[1][2]["User-Agent"] == "TestBot/1.0"


def test_query_secret_never_appears_in_errors_or_repr(server, monkeypatch):
    server.redirects = {"/a": (302, f"http://other.example.org/{SECRET_QUERY}")}
    policy = local_policy(server, max_bytes=1000, timeout=0.3)
    errors = [
        refused(f"{server.base}/a{SECRET_QUERY}", policy),
        refused(f"{server.base}/big{SECRET_QUERY}", policy),
        refused(f"{server.base}/slow{SECRET_QUERY}", policy),
        refused(f"ftp://site.example.com/{SECRET_QUERY}", policy),
        refused(f"http://site.example.com:bad/{SECRET_QUERY}", policy),
    ]
    with pytest.raises(FetchError) as broken:
        fetch(f"{server.base}/short{SECRET_QUERY}", local_policy(server))
    errors.append(broken.value)
    for error in errors:
        assert "abc123" not in str(error)
        assert "abc123" not in repr(error)
    response = fetch(f"{server.base}/{SECRET_QUERY}", local_policy(server))
    assert server.seen[-1][1] == f"/{SECRET_QUERY}"
    assert "abc123" not in repr(response)


class FakeContract:
    def __init__(self, root: Path, no_fetch_file: str | None = "no-fetch.txt"):
        self.root = root
        self.hosts = ["example.com", "www.example.com"]
        self.repo = {"local_url": "http://localhost:3000"}
        self._policy = {"no_fetch_file": no_fetch_file} if no_fetch_file else {}

    def policy(self, key, default=None):
        return self._policy.get(key, default)


def test_policy_from_contract(tmp_path):
    (tmp_path / "no-fetch.txt").write_text("# never\nexample.org  # partner\n\n*.example.net\n")
    policy = FetchPolicy.from_contract(FakeContract(tmp_path), ["docs.example.test"])
    assert policy.allowed_hosts == {"example.com", "www.example.com", "docs.example.test"}
    assert policy.local_url == "http://localhost:3000"
    assert policy.no_fetch == {"example.org", "example.net"}


def test_policy_reads_local_url_from_repo_commands(tmp_path):
    contract = FakeContract(tmp_path, None)
    contract.repo = {"commands": {"local_url": "http://localhost:8000"}}
    assert FetchPolicy.from_contract(contract).local_url == "http://localhost:8000"


def test_policy_without_a_no_fetch_file(tmp_path):
    assert FetchPolicy.from_contract(FakeContract(tmp_path, None)).no_fetch == frozenset()


def test_declared_but_missing_no_fetch_file_refuses(tmp_path):
    with pytest.raises(FetchRefused) as caught:
        FetchPolicy.from_contract(FakeContract(tmp_path))
    assert caught.value.code == "no_fetch_list"


def run_command(monkeypatch, contract, argv):
    """Run ``fetch get`` with a stand-in resolver."""
    import types

    import creo_seo
    from creo_seo.commands import fetch as command

    resolver = types.ModuleType("creo_seo.resolver")
    resolver.resolve = lambda arg=None, cwd=None: types.SimpleNamespace(contract=contract)
    monkeypatch.setitem(sys.modules, "creo_seo.resolver", resolver)
    monkeypatch.setattr(creo_seo, "resolver", resolver, raising=False)
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true")
    command.register(parser.add_subparsers())
    args = parser.parse_args(argv)
    return args.func(args)


def test_command_prints_json(server, tmp_path, monkeypatch, capsys):
    contract = FakeContract(tmp_path, None)
    contract.repo = {"local_url": server.base}
    server.redirects = {"/a": (301, "/b")}
    code = run_command(monkeypatch, contract,
                       ["--json", "fetch", "get", f"{server.base}/a{SECRET_QUERY}", "--body"])
    output = capsys.readouterr().out
    result = json.loads(output)
    assert code == 0 and result["status"] == 200 and result["body"] == "ok"
    assert result["chain"][0]["status"] == 301 and result["bytes"] == 2
    assert "abc123" not in output


def test_command_refusal_exits_1(tmp_path, monkeypatch, capsys):
    code = run_command(monkeypatch, FakeContract(tmp_path, None),
                       ["fetch", "get", "ftp://example.com/"])
    assert code == 1
    assert capsys.readouterr().err.startswith("scheme: ")
