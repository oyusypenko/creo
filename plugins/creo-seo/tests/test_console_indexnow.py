"""IndexNow pings. The fetch is patched: no network."""

from __future__ import annotations

import json
import sys

import pytest

from creo_seo import cli, live
from creo_seo.console import indexnow
from creo_seo.fetch import Response

SITE = "https://www.example.com"
TODAY = "2027-01-04"
KEY = "0123456789abcdef0123456789abcdef"
LEDGER = "docs/seo/ledgers/console-actions.jsonl"
ONE, TWO = f"{SITE}/guides/one/", f"{SITE}/guides/two/"


class Web:
    def __init__(self):
        self.posts, self.gets = [], []
        self.status, self.key_body = 200, KEY

    def __call__(self, url, policy, **kwargs):
        if kwargs.get("method") == "POST":
            assert "api.indexnow.org" in policy.allowed_hosts
            self.posts.append((url, json.loads(kwargs["data"])))
            return Response(url, url, self.status, {}, b"", [], 0.0)
        self.gets.append(url)
        return Response(url, url, 200, {}, self.key_body.encode(), [], 0.0)


@pytest.fixture
def web(monkeypatch):
    fake = Web()
    monkeypatch.setattr(indexnow, "fetch", fake)
    monkeypatch.setattr(live, "fetch", fake)
    monkeypatch.setenv("SAMPLE_INDEXNOW_KEY", KEY)
    return fake


def approval(extra: str = "") -> str:
    return ('[[approval]]\nid = "A-IN"\ndate = 2027-01-01\nby = "owner"\n'
            'action = "indexnow.ping"\nlimit = "changed URLs"\nconditions = ""\n'
            f'source = "test"\n{extra}')


@pytest.fixture
def root(copy_fixture, tmp_path):
    root = copy_fixture("programmatic-recovery")
    contract = root / ".creo/seo.toml"
    contract.write_text(contract.read_text()
                        + '\n[sources.indexnow]\naccess = "api"\nkey_env = "SAMPLE_INDEXNOW_KEY"\n')
    (root / "docs/seo/approvals.toml").write_text(approval())
    (root / "changed.txt").write_text(f"# changed\n{ONE}\n{TWO}\n"
                                      "https://www.example.org/x/\n")
    return root


def ping(root, *args) -> int:
    return cli.main(["--cwd", str(root), "indexnow", "ping", *args, "--today", TODAY])


def ledger(root) -> list[dict]:
    return [json.loads(x) for x in (root / LEDGER).read_text().splitlines()]


def test_received_is_recorded_and_never_indexed(web, root, capsys):
    assert ping(root, "--url", ONE, "--url", TWO, "--changed-file", "changed.txt") == 0
    (url, body), = web.posts
    assert url == indexnow.ENDPOINT
    assert body == {"host": "www.example.com", "key": KEY, "urlList": [ONE, TWO],
                    "keyLocation": f"{SITE}/{KEY}.txt"}
    assert [e["result"] for e in ledger(root)[-2:]] == ["received", "received"]
    out = capsys.readouterr()
    assert KEY not in out.out + out.err + (root / LEDGER).read_text()
    assert ping(root, "--url", ONE, "--changed-file", "changed.txt") == 1  # once a day
    assert len(web.posts) == 1


def test_url_outside_the_contract_hosts_is_never_sent(web, root):
    before = ledger(root)
    assert ping(root, "--url", ONE, "--url", "https://www.example.org/x/",
                "--changed-file", "changed.txt") == 1
    assert web.posts == [] and ledger(root) == before


def test_unchanged_url_is_refused(web, root):
    assert ping(root, "--url", f"{SITE}/guides/three/", "--changed-file", "changed.txt") == 1
    assert web.posts == []


def test_without_an_approval_nothing_is_sent(web, root):
    (root / "docs/seo/approvals.toml").write_text("")
    before = ledger(root)
    assert ping(root, "--url", ONE, "--changed-file", "changed.txt") == 4
    assert web.posts == [] and web.gets == [] and ledger(root) == before


def test_approval_limit_covers_the_whole_batch(web, root):
    (root / "docs/seo/approvals.toml").write_text(approval("max_per_day = 1\n"))
    assert ping(root, "--url", ONE, "--url", TWO, "--changed-file", "changed.txt") == 1
    assert web.posts == []


def test_key_file_is_checked_first(web, root):
    web.key_body = "something else"
    before = ledger(root)
    assert ping(root, "--url", ONE, "--changed-file", "changed.txt") == 1
    assert web.posts == [] and ledger(root) == before
    assert cli.main(["--cwd", str(root), "indexnow", "check-key"]) == 1
    web.key_body = KEY + "\n"
    assert cli.main(["--cwd", str(root), "indexnow", "check-key"]) == 0


@pytest.mark.parametrize("status, code, result", [(202, 0, "received"), (403, 1, "failed")])
def test_answers(web, root, status, code, result):
    web.status = status
    assert ping(root, "--url", ONE, "--changed-file", "changed.txt") == code
    assert ledger(root)[-1]["result"] == result


def test_changed_urls_port(web, root):
    (root / "changed.py").write_text(
        "import json, sys\n"
        "print(json.dumps({'port': 'changed_urls', 'spec': 1, 'status': 'ok', 'reason': None,\n"
        " 'source': 'files', 'access': 'command', 'generated_at': '2027-01-04T00:00:00Z',\n"
        " 'data_through': None, 'window': None, 'caveats': [],\n"
        f" 'rows': [{{'url': '{ONE}', 'lastmod': '2027-01-03'}}]}}))\n")
    contract = root / ".creo/seo.toml"
    contract.write_text(contract.read_text().replace(
        "[adapters]\n", f'[adapters]\nchanged_urls = "{sys.executable} changed.py"\n'))
    (root / "urls.txt").write_text(TWO + "\n")
    assert ping(root, "--urls", "urls.txt") == 1
    assert ping(root, "--url", ONE) == 0
    assert web.posts[-1][1]["urlList"] == [ONE]


def test_unavailable_sources_exit_3(web, root, monkeypatch):
    assert ping(root, "--url", ONE) == 3  # no adapter, no file
    monkeypatch.delenv("SAMPLE_INDEXNOW_KEY")
    assert ping(root, "--url", ONE, "--changed-file", "changed.txt") == 3
    assert web.posts == []


def test_console_do_performs_the_ping(web, root):
    args = ["--cwd", str(root), "console", "do", "indexnow.ping", "--target", ONE,
            "--changed-file", "changed.txt", "--today", TODAY]
    assert cli.main(args) == 0
    assert web.posts[0][1]["urlList"] == [ONE]
    assert ledger(root)[-1]["result"] == "received"
    web.key_body = "wrong"
    args[args.index(ONE)] = TWO
    assert cli.main(args) == 1  # the key check fails: reported, nothing sent
    assert len(web.posts) == 1


def test_owner_said_on_ping(web, root, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    (root / "docs/seo/approvals.toml").write_text("")
    before = ledger(root)
    args = ["--url", ONE, "--changed-file", "changed.txt"]
    assert ping(root, *args) == 4
    said = [*args, "--owner-said", "yes, ping it"]
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    assert ping(root, *said) == 4 and ledger(root) == before
    assert not web.posts
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    assert ping(root, *said) == 0
    entry = ledger(root)[-1]
    assert entry["approval"] == "session" and 'owner said: "yes, ping it"' in entry["note"]
