"""The families, rollout and removal commands end to end."""

from __future__ import annotations

import json

from conftest import run_cli
from test_families import HOST, TODAY, inspection, serve


def call(root, *args):
    code, out, err = run_cli([*args, "--today", TODAY, "--json"], cwd=root)
    return code, json.loads(out) if out.strip() else None, err


def test_list_counts_sample_policy(copy_fixture, tmp_path):
    root = copy_fixture("programmatic-recovery")
    with serve(root) as base:
        code, data, _ = call(root, "families", "list")
        assert code == 0 and len(data["families"]) == 4
        code, data, err = call(root, "families", "counts")
        assert code == 0 and data["path"].endswith("family_counts.json"), err
        out = tmp_path / "urls.txt"
        code, data, err = call(root, "families", "sample", "--base", base, "--out", str(out))
        assert code == 0 and len(out.read_text().split()) == 5, err
        code, data, err = call(root, "families", "policy", "--base", base)
        assert code == 0 and data["read"] == 5, err
        page = root / "site" / "guides" / "choosing-a-bolt" / "index.html"
        page.write_text(page.read_text().replace("index, follow", "noindex"))
        code, data, _ = call(root, "families", "policy", "--base", base)
        assert code == 1
        assert "IDX-02" in {f["catalog_id"] for f in data["findings"]}


def test_coverage_rollout_and_removal(copy_fixture):
    root = copy_fixture("programmatic-recovery")
    code, data, _ = call(root, "families", "coverage")
    assert code == 3
    inspection(root, TODAY, {"parts": (9, 1)})
    code, data, _ = call(root, "families", "coverage")
    assert code == 0 and data["families"][0]["share"] == 0.9
    assert call(root, "rollout", "plan", "--family", "parts", "--total", "150")[0] == 0
    urls = root / "batch.txt"
    urls.write_text(f"{HOST}/parts/p0/\n{HOST}/parts/p1/\n")
    assert call(root, "rollout", "next", "--family", "parts", "--urls", str(urls))[0] == 0
    assert call(root, "rollout", "next", "--family", "nope")[0] == 2
    code, data, _ = call(root, "removal", "check", "--urls", str(urls))
    assert code == 1 and data["protected"] == 2
