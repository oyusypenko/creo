"""The loss check and its timeline."""

from __future__ import annotations

import json

from creo_seo.analyze import loss

from test_analyze_support import BASE, RUN, TODAY, project  # noqa: F401


def _build(project, **kwargs):
    return loss.build(project.resolved, RUN, TODAY, **kwargs)


def test_drop_families_and_timing(project):
    found = _build(project)
    google = next(s for s in found["sources"] if s["source"] == "google")
    assert google["lag_days"] == 3 and google["data_date"] == "2026-12-27"
    drop = next(d for d in found["drops"] if d["id"] == "drop:google:clicks:28d")
    assert drop["relative_change"] == round((23 - 25) / 25, 4)
    assert found["families"][0]["family"] == "parts"
    reasons = " ".join(e["reason"] for e in found["too_early"])
    assert "CH-002 holds guides" in reasons and "Sample core update B" in reasons
    kinds = {e["type"] for e in found["timeline"]}
    assert {"algorithm_update", "seo_change"} <= kinds
    assert any("annotations" in gap for gap in found["gaps"])


def test_steps_say_when_a_console_read_is_needed(project):
    found = _build(project)
    steps = {s["step"]: s for s in found["steps"]}
    assert list(steps) == ["fetchable", "allowed", "crawled", "kept", "shown", "clicked"]
    assert steps["crawled"]["status"] == "needs a console read"
    assert steps["allowed"]["status"] == "needs a console read"
    assert steps["kept"]["status"] == "loss_found"  # the run record's index totals fell
    assert steps["clicked"]["status"] == "loss_found"


def test_inspection_reasons_and_checks_feed_the_steps(project):
    project.write("url_inspection", {
        "port": "url_inspection", "spec": 1, "status": "ok", "reason": None, "source": "sample",
        "access": "api", "generated_at": "2026-12-28T08:00:00Z", "data_through": None,
        "window": None, "caveats": [],
        "rows": [{"url": BASE + "/parts/x/", "robots_txt_state": "DISALLOWED",
                  "page_fetch_state": "SUCCESSFUL", "coverage_state": "Submitted and indexed"}]})
    checks = project.path("x").parents[1] / "checks"
    checks.mkdir()
    (checks / "audit.json").write_text(json.dumps({"findings": [
        {"id": "f1", "catalog_id": "IDX-05", "level": "fail", "message": "a sitemap answers 500"}]}))
    steps = {s["step"]: s for s in _build(project)["steps"]}
    assert steps["allowed"]["status"] == "loss_found"
    assert steps["crawled"]["catalog_id"] == "IDX-05"
    assert steps["fetchable"]["status"] == "no_loss_seen"


def test_since_and_annotations(project):
    panel = project.path("x").parents[1] / "panel"
    panel.mkdir()
    (panel / "annotations.json").write_text(json.dumps({"annotations": [
        {"at": "2026-12-02T10:00:00Z", "type": "deploy", "label": "release 4", "source": "ci"}]}))
    found = _build(project, since="2026-12-14")
    assert any(e["label"] == "release 4" for e in found["timeline"])
    assert any(d["days"] == 14 for d in found["drops"])


def test_no_readings_means_not_read(project):
    for path in project.path("x").parent.glob("*.json"):
        path.unlink()
    found = _build(project)
    assert found["state"] == "not_read" and found["drops"] == []
