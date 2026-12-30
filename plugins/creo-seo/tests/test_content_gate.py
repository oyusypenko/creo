"""The content gate, run as the command a pull request step would run."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

from conftest import local_server, run_cli

DATA = Path(__file__).parent / "data" / "content"


@pytest.fixture
def project(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    for item in DATA.iterdir():
        shutil.copy(item, root / item.name)
    return root


def gate(root, *args):
    code, out, err = run_cli(["content", "gate", *args, "--today", "2026-12-30", "--json"], cwd=root)
    assert out, err
    return code, json.loads(out)


def checks(result, index=0):
    return {c["check"]: c for c in result["files"][index]["checks"]}


def failed(result):
    return sorted(name for name, c in checks(result).items() if c["status"] == "fail")


def edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new))


def assert_no_figure(value):
    if isinstance(value, dict):
        for key, item in value.items():
            assert not re.search("score|grade", key, re.IGNORECASE), key
            assert_no_figure(item)
    elif isinstance(value, list):
        for item in value:
            assert_no_figure(item)
    elif isinstance(value, str):
        assert not re.search(r"\b(score|grade)\b", value, re.IGNORECASE), value


def test_a_sound_file_passes(project):
    code, result = gate(project, "passing.md")
    assert (code, result["ok"], failed(result)) == (0, True, [])
    assert checks(result)["claims"]["status"] == "pass"
    assert checks(result)["structured_data"]["status"] == "not-checked"
    assert checks(result)["external_links"]["status"] == "not-checked"
    assert_no_figure(result)


@pytest.mark.parametrize("name,check,word", [
    ("unsourced-number.md", "claims", "14"),
    ("to-confirm.md", "to_confirm", "parts in stock"),
    ("stale-year.md", "stale_year", "2024"),
    ("broken-link.md", "internal_links", "no-such-guide"),
])
def test_one_fault_fails_one_check(project, name, check, word):
    code, result = gate(project, name)
    assert (code, failed(result)) == (1, [check])
    finding = result["files"][0]["findings"][0]
    assert finding["id"] == f"content.{check}" and finding["state"] == "measured"
    assert finding["evidence"] == f"{name}:{finding['line']}"
    assert word in finding["message"]
    assert word in (project / name).read_text().split("\n")[finding["line"] - 1]
    assert_no_figure(result)


def test_text_output_counts_checks(project):
    code, out, _ = run_cli(["content", "gate", "passing.md", "broken-link.md"], cwd=project)
    assert code == 1
    assert "internal_links: pass 1, fail 1, not-checked 0" in out
    assert not re.search(r"score|grade", out, re.IGNORECASE)


def test_confirmed_fact_and_source_link_answer_a_claim(project):
    edit(project / "docs/seo/facts.md", "| The site is an invented sample |",
         "| A full tool bag weighs 14 kg | bench scale | 2026-12-01 |\n| The site is an invented sample |")
    assert gate(project, "unsourced-number.md")[0] == 0
    edit(project / "unsourced-number.md", "weigh 14 kg", "weigh 15 kg")
    assert failed(gate(project, "unsourced-number.md")[1]) == ["claims"]
    edit(project / "unsourced-number.md", "when full.",
         "when full ([survey](https://survey.example.net/bags)).")
    assert gate(project, "unsourced-number.md")[0] == 0


def test_a_link_in_another_list_item_does_not_source_a_claim(project):
    edit(project / "passing.md", "- Put heavy items at the bottom.",
         "- [survey](https://survey.example.net/bags)\n- 70% of bags are too heavy.")
    assert failed(gate(project, "passing.md")[1]) == ["claims"]


def test_html_page(project):
    contract = project / ".creo/seo.toml"
    edit(contract, "[policy]", '[policy]\nno_fetch_file = "docs/seo/no-fetch.txt"')
    (project / "docs/seo/no-fetch.txt").write_text("blocked.example.net\n")
    code, result = gate(project, "page.html", "--family", "guides")
    assert code == 1
    assert failed(result) == ["claims", "competitor_claims", "external_links", "placeholders",
                              "structured_data"]
    lines = {name: check["lines"] for name, check in checks(result).items()}
    assert lines["claims"] == [10]  # the sourced paragraph and the pre block do not count
    assert lines["competitor_claims"] == [13]
    assert lines["placeholders"] == [14]
    assert lines["external_links"] == [16]
    assert checks(result)["internal_links"]["status"] == "pass"
    assert {f["family"] for f in result["files"][0]["findings"]} == {"guides"}


def test_mdx_metadata_placeholder_and_listed_phrases(project):
    code, result = gate(project, "component.mdx")
    assert failed(result) == ["placeholders"]
    assert checks(result)["title"]["status"] == "pass"
    assert checks(result)["structured_data"]["status"] == "not-checked"
    found = result["files"][0]["patterns"]
    assert found["counts"] == {"openers": 1, "vague_quantifiers": 1, "buzzwords": 2}
    assert {i["line"] for i in found["items"]} == {12}


def test_listed_phrases_never_fail(project):
    edit(project / "passing.md", "Lay out the tools", "Furthermore, leverage the tools")
    code, result = gate(project, "passing.md")
    assert code == 0 and result["files"][0]["patterns"]["counts"]


def test_missing_title_and_two_headings(project):
    edit(project / "passing.md", "title: How to pack a tool bag for a day job\n", "")
    edit(project / "passing.md", "- Lay out", "# Another top heading\n\n- Lay out")
    assert failed(gate(project, "passing.md")[1]) == ["one_h1", "title"]


def test_rendered_page_is_validated(project):
    page = project / "site/guides/packing/index.html"
    page.parent.mkdir(parents=True)
    page.write_text('<html><head><script type="application/ld+json">{"@type": "Product", '
                    '"url": "x"}</script></head><body><h1>Packing</h1></body></html>')
    with local_server(project / "site") as base:
        edit(project / ".creo/seo.toml", "http://localhost:3000", base)
        code, result = gate(project, "component.mdx", "--url-for",
                            f"component.mdx={base}/guides/packing/")
    assert checks(result)["structured_data"]["status"] == "fail"
    assert "Product" in str(result["files"][0]["findings"])


def test_unreadable_rendered_page_is_not_a_pass(project):
    code, result = gate(project, "passing.md", "--url-for",
                        "passing.md=http://127.0.0.1:9/guides/packing/")
    found = checks(result)["structured_data"]
    assert code == 0 and found["status"] == "not-checked" and "not read" in found["reason"]


def test_disabled_check_does_not_fail(project):
    edit(project / ".creo/seo.toml", "[alarms]",
         '[[checks.disabled]]\nid = "CNT-06"\nreason = "archive pages"\ndate = 2026-12-01\n\n[alarms]')
    code, result = gate(project, "stale-year.md")
    assert code == 0 and checks(result)["stale_year"]["status"] == "not-checked"


@pytest.mark.parametrize("args", [
    ["absent.md"], ["docs/seo/runs/weekly.csv"], ["passing.md", "--family", "nope"],
    ["passing.md", "--url-for", "other.md=/x/"], ["passing.md", "--url-for", "passing.md"],
])
def test_usage_errors(project, args):
    assert run_cli(["content", "gate", *args], cwd=project)[0] == 2


def test_relative_page_link_without_a_url_is_not_checked(project):
    edit(project / "passing.md", "/guides/choosing-a-bolt/", "choosing-a-bolt/")
    code, result = gate(project, "passing.md")
    assert code == 0 and checks(result)["internal_links"]["status"] == "not-checked"
    code, result = gate(project, "passing.md", "--url-for", "passing.md=http://127.0.0.1:9/guides/packing/")
    assert failed(result) == ["internal_links"]


def test_step_labels_are_not_claims(project):
    edit(project / "passing.md", "Lay out the tools", "Step 1: lay out the tools")
    code, result = gate(project, "passing.md")
    assert code == 0, result["files"][0]["findings"]
    assert result["facts"]["claim_check"].startswith("built-in")
