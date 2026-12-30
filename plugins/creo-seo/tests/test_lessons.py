"""The lessons outbox: drafts, format check, scrub."""

from __future__ import annotations

import json

import pytest

from creo_seo import lessons, resolver
from conftest import run_cli

CLEAN = {
    "symptom": "A templated family lost most of its indexed pages.",
    "tried": "Thin pages were set to noindex.",
    "result": "The indexed share of the kept tier rose by 12% after the hold period.",
    "proposed": "Name the hold period before judging the kept tier.",
}


@pytest.fixture
def project(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    path = root / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(
        'ledgers_dir = "docs/seo/ledgers"',
        'ledgers_dir = "docs/seo/ledgers"\nupstream_outbox = "docs/seo/upstream"'))
    return root


def draft(project, **changes):
    contract = resolver.resolve(None, project).contract
    values = {**CLEAN, "today": "2027-01-04", "catalog_id": "IDX-01",
              "change_ids": ["CH-001"], **changes}
    return contract, lessons.new(contract, **values)


def test_a_lesson_that_names_its_site_is_rejected_and_the_cleaned_one_passes(project):
    contract, path = draft(project, symptom="partsbin-sample lost its parts pages.")
    result = lessons.check(contract, path)[0]
    assert result["problems"] == []
    assert {"site-name", "family-id"} <= {f["rule"] for f in result["findings"]}
    path.write_text(path.read_text().replace("partsbin-sample lost its parts pages.",
                                             CLEAN["symptom"]))
    result = lessons.check(contract, path)[0]
    assert result == {"file": str(path), "problems": [], "findings": []}


def test_draft_takes_class_and_modules_from_the_entry(project):
    _, path = draft(project)
    text = path.read_text()
    assert "class: indexation" in text and "modules: [programmatic]" in text
    assert "kind: entry_change" in text and "change_ids: [CH-001]" in text


def test_unfinished_draft_and_unknown_entry_fail(project):
    contract, path = draft(project, result="")
    assert any("Result" in p for p in lessons.check(contract, path)[0]["problems"])
    path.write_text(path.read_text().replace("catalog_id: IDX-01", "catalog_id: ZZZ-99"))
    assert any("ZZZ-99" in p for p in lessons.check(contract, path)[0]["problems"])
    with pytest.raises(lessons.LessonError):
        draft(project, catalog_id="ZZZ-99")
    with pytest.raises(lessons.LessonError):
        draft(project, catalog_id="new")  # no class
    with pytest.raises(lessons.LessonError):
        draft(project, stage="later")


def test_a_second_draft_does_not_overwrite_the_first(project):
    assert draft(project)[1] != draft(project)[1]


def test_commands(project):
    args = ["lessons", "new", "--class", "crawl", "--today", "2027-01-04"]
    for name, value in CLEAN.items():
        args += [f"--{name}", value]
    code, out, _ = run_cli(args, cwd=project)
    assert code == 0 and "human step" in out
    code, out, _ = run_cli(["lessons", "check", "--json"], cwd=project)
    assert code == 0 and json.loads(out)["ok"]
    code, out, _ = run_cli(["lessons", "list"], cwd=project)
    assert code == 0 and "1 lessons" in out
    assert run_cli(args + ["--symptom", "Seen at www.example.com"], cwd=project)[0] == 0
    code, out, _ = run_cli(["lessons", "check"], cwd=project)
    assert code == 1 and "host" in out
    assert run_cli(["lessons", "check", "missing.md"], cwd=project)[0] == 2


def test_no_outbox_means_unavailable(copy_fixture):
    code, _, err = run_cli(["lessons", "list"], cwd=copy_fixture("prelaunch"))
    assert code == 3 and "upstream_outbox" in err
