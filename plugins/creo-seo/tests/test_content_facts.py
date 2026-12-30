"""The facts commands and the brief; the confirmed part is never written."""

from __future__ import annotations

import json
import re

import pytest

from conftest import run_cli
from creo_seo import content
from creo_seo.resolver import resolve

FACTS = "docs/seo/facts.md"


@pytest.fixture
def project(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo/seo.toml"
    text = path.read_text().replace("[paths]", '[paths]\ndrafts_dir = "docs/seo/drafts"')
    path.write_text(text)
    return root


def cli(root, *args, code=0):
    got, out, err = run_cli(["content", *args], cwd=root)
    assert got == code, err or out
    assert not re.search(r"score|grade", out + err, re.IGNORECASE)
    return out


def listed(root, *args):
    return json.loads(cli(root, "facts", *args, "--json"))["items"]


def confirmed_part(root) -> bytes:
    return (root / FACTS).read_bytes().split(b"## To confirm")[0]


def test_lists_both_parts(project):
    [fact] = listed(project)
    assert fact["id"].startswith("F-") and fact["source"] == "fixture definition"
    [item] = listed(project, "--to-confirm")
    assert item["id"].startswith("T-") and item["where"] == "home page draft"
    assert fact["id"] in cli(project, "facts")


@pytest.mark.parametrize("newline", [b"\n", b"\r\n"])
def test_add_to_confirm_leaves_the_confirmed_part_alone(project, newline):
    path = project / FACTS
    path.write_bytes(path.read_bytes().replace(b"\n", newline))
    before = confirmed_part(project)
    args = ["add-to-confirm", "--text", "Opening hours | weekdays\n## Confirmed\n<!-- x",
            "--where", "contact draft", "--today", "2026-12-30"]
    cli(project, *args)
    assert confirmed_part(project) == before
    assert len(listed(project)) == 1
    assert len(listed(project, "--to-confirm")) == 2
    after = path.read_bytes()
    assert "already listed" in cli(project, *args)
    assert path.read_bytes() == after
    if newline == b"\r\n":
        assert after.count(b"\n") == after.count(b"\r\n")


@pytest.mark.parametrize("text", [
    "# Facts\n\n## Confirmed\n\n| Claim | Source |\n|---|---|\n| A | b |\n",
    "# Facts\n\n## To confirm\n\n## Confirmed\n\n| Claim | Source |\n|---|---|\n| A | b |\n",
    "# Facts\n\n## Confirmed\n\n- A | b",
])
def test_add_to_confirm_with_other_layouts(project, text):
    path = project / FACTS
    path.write_text(text)
    contract = resolve(None, project).contract
    before = content.load(contract)
    content.add_to_confirm(contract, "A new figure", "draft", "2026-12-30")
    after = content.load(contract)
    assert [f.claim for f in after.confirmed] == [f.claim for f in before.confirmed]
    assert [f.claim for f in after.to_confirm] == ["A new figure"]
    written = path.read_text()
    section = text[text.index("## Confirmed"):]
    assert section.rstrip("\n") in written


def test_add_to_confirm_refuses_a_confirmed_claim(project):
    before = (project / FACTS).read_bytes()
    cli(project, "add-to-confirm", "--text", "The site is an invented sample.", "--where", "x", code=1)
    assert (project / FACTS).read_bytes() == before


def test_brief_takes_facts_from_the_confirmed_part_only(project):
    [fact] = listed(project)
    args = ["brief", "--family", "categories", "--topic", "Picking a hinge", "--fact", fact["id"]]
    cli(project, *args)
    path = project / "docs/seo/drafts/brief-categories-picking-a-hinge.md"
    text = path.read_text()
    assert f"[{fact['id']}] The site is an invented sample (source: fixture definition" in text
    assert "Number of parts in stock" not in text and "{{" not in text
    assert "- guides (content)" in text and "/guides/choosing-a-bolt/" in text
    assert "Funnel step the page serves: signup" in text
    path.write_text("mine")
    cli(project, *args, code=1)
    assert path.read_text() == "mine"


def test_brief_refusals(project):
    [item] = listed(project, "--to-confirm")
    base = ["brief", "--topic", "A topic"]
    cli(project, *base, "--family", "guides", "--fact", item["id"], code=1)
    cli(project, *base, "--family", "guides", "--fact", "F-00000000", code=1)
    cli(project, *base, "--family", "nope", code=2)
    assert not (project / "docs/seo/drafts").exists()


def test_brief_needs_a_drafts_folder(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    cli(root, "brief", "--family", "guides", "--topic", "A topic", code=3)


def test_no_facts_file_is_unavailable(project):
    (project / FACTS).unlink()
    cli(project, "facts", code=3)


def test_json_of_the_writing_commands(project):
    brief = json.loads(cli(project, "brief", "--family", "guides", "--topic", "A topic", "--json"))
    assert brief["file"].endswith("brief-guides-a-topic.md")
    added = json.loads(cli(project, "add-to-confirm", "--text", "A figure", "--where", "draft",
                           "--json"))
    assert added["added"] is True and added["id"].startswith("T-")


def test_brief_lists_the_home_page_as_a_single_slash(project):
    (project / "site/index.html").write_text("<html><body><h1>Home</h1></body></html>")
    path = project / ".creo/seo.toml"
    path.write_text(path.read_text().replace(
        "[sources.search_performance]", '[[families]]\nid = "home"\nkind = "static"\n'
        'pattern = "^/$"\nconversion_page = true\n\n[sources.search_performance]'))
    cli(project, "brief", "--family", "guides", "--topic", "Root link")
    text = (project / "docs/seo/drafts/brief-guides-root-link.md").read_text()
    assert "//`" not in text and "pages found: //" not in text
    assert "pages found: /\n" in text
