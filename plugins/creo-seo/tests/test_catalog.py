"""The issue catalog: entry format, selection, staleness and the index."""

from __future__ import annotations

import json
import shutil
from datetime import date

from creo_seo import catalog, resolver
from conftest import run_cli


def resolved_for(root):
    return resolver.resolve(None, root)


def copy_catalog(tmp_path):
    target = tmp_path / "catalog"
    shutil.copytree(catalog.CATALOG_DIR, target)
    return target


def test_every_entry_is_valid_and_under_the_line_limit():
    entries, problems = catalog.load()
    assert problems == [] and catalog.validate() == []
    assert len(entries) == len(catalog.entry_files()) >= 55
    for path in catalog.CATALOG_DIR.glob("*.md"):
        assert len(path.read_text(encoding="utf-8").splitlines()) < 200, path.name


def test_validator_finds_format_errors(tmp_path):
    folder = copy_catalog(tmp_path)
    path = folder / "IDX-01.md"
    text = path.read_text().replace("needs: [url_inspection, index_totals]", "needs: [magic]")
    path.write_text(text.replace("## Verdict", "## Outcome"))
    (folder / "IDX-02.md").rename(folder / "IDX-99.md")
    other = folder / "IDX-03.md"
    other.write_text(other.read_text().replace("class: indexation", "class: nonsense"))
    (folder / "IDX-04.md").write_text((folder / "IDX-04.md").read_text() + "x\n" * 200)
    messages = "\n".join(f"{p.path}: {p.message}" for p in catalog.validate(folder))
    for wanted in ("magic is not a capability", "in this order", "does not equal the file name",
                   "IDX-03.md: class", "stays under 200"):
        assert wanted in messages


def test_checked_in_index_matches_the_entries():
    assert catalog.index_differences() == []
    data = json.loads((catalog.CATALOG_DIR / "index.json").read_text())
    assert [e["id"] for e in data["entries"]] == [p.stem for p in catalog.entry_files()]
    assert len((catalog.CATALOG_DIR / "INDEX.md").read_text().splitlines()) < 200


def test_index_difference_is_detected(tmp_path):
    folder = copy_catalog(tmp_path)
    path = folder / "IDX-01.md"
    path.write_text(path.read_text().replace("title: Templated", "title: Renamed"))
    assert catalog.index_differences(folder) == ["INDEX.md", "index.json"]
    catalog.write_index(folder)
    assert catalog.index_differences(folder) == []


def test_applicable_follows_modules_stage_and_needs(copy_fixture):
    rows = {r["id"]: r for r in catalog.applicable(resolved_for(copy_fixture("prelaunch")))}
    assert "LCH-03" in rows and "IDX-01" not in rows  # stage
    assert "CRW-01" not in rows                        # module edge is off
    assert rows["IDX-02"]["mark"] == "ready"           # adapter declared
    assert rows["ATR-01"]["mark"] == "needs outcomes"
    assert rows["CNT-05"]["mark"] == "manual"


def test_applicable_leaves_out_disabled_checks(copy_fixture):
    root = copy_fixture("prelaunch")
    contract = root / ".creo" / "seo.toml"
    contract.write_text(contract.read_text() + '\n[[checks.disabled]]\nid = "LCH-03"\n'
                        'reason = "not wanted"\ndate = 2026-12-01\n')
    assert "LCH-03" not in {r["id"] for r in catalog.applicable(resolved_for(root))}


def test_stale_after_six_months():
    entries = [e for e in catalog.load()[0] if e.id == "IDX-01"]
    entries[0].last_verified = "2026-08-31"
    assert catalog.stale(date(2027, 2, 28), entries) == []
    assert catalog.stale(date(2027, 3, 1), entries) == entries


def test_commands(copy_fixture):
    root = copy_fixture("content-locales")
    assert run_cli(["catalog", "validate"])[0] == 0
    assert run_cli(["catalog", "index"])[0] == 0
    code, out, _ = run_cli(["catalog", "list", "--class", "locales", "--json"])
    assert code == 0 and [e["id"] for e in json.loads(out)["entries"]] == ["LOC-01", "LOC-02"]
    code, out, _ = run_cli(["catalog", "list", "--module", "edge"])
    assert code == 0 and "CRW-01" in out and "LOC-01" not in out
    code, out, _ = run_cli(["catalog", "show", "idx-01"])
    assert code == 0 and "## Symptom" in out
    assert run_cli(["catalog", "show", "ZZZ-00"])[0] == 2
    code, out, _ = run_cli(["catalog", "applicable", "--json"], cwd=root)
    assert code == 0 and any(e["id"] == "LOC-01" for e in json.loads(out)["entries"])
    assert run_cli(["catalog", "stale", "--today", "2027-01-01"])[0] == 0
    assert run_cli(["catalog", "stale", "--today", "2028-01-01"])[0] == 1
