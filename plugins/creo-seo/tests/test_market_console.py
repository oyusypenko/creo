"""What the service holds of the site's own: console figures, tracked searches, link changes."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from creo_seo import collectors, live, market, runstore
from creo_seo.analyze import loss
from creo_seo.fetch import Response
from creo_seo.resolver import resolve
from test_market import (TODAY, ingest, linking, project, record, records, run,  # noqa: F401
                         statuses, usage_record)


def contract(root):
    return resolve(None, root).contract


def steps(root, routine="baseline"):
    return {s["step"]: s for s in market.plan(contract(root), TODAY, routine)["steps"]}


def checked(root):
    return market.check(resolve(None, root), TODAY)


def rows_of(found, name):
    return [f for f in found["findings"] if f["id"] == name]


def listed(found, name):
    return json.loads(Path(found["lists"][name]).read_text())["rows"]


def console(rows, start, end, **more):
    return {"capability": "search_performance", "console": "google-search-console",
            "report": "queries, through the service", "property": None, "filters": "none",
            "date_range": {"from": start, "to": end}, "timezone": "unknown",
            "retrieved_at": "2027-01-04T08:00:00Z", "data_through": end, "method": "connector",
            "rows_seen": len(rows), "rows_reported": None, "truncated": False, "not_read": [],
            "state": "measured", "status": "ok", "signed_in": True, "totals": {}, "rows": rows,
            "second_reading": None, **more}


def store(root, tmp_path, variant, document):
    path = tmp_path / f"{variant}.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return run(root, "data", "ingest", "search_performance", "--variant", variant,
               "--file", str(path), "--today", TODAY)


def access(root, mode):
    """Declare how the search console is read."""
    path = root / ".creo" / "seo.toml"
    lines, inside = [], False
    for line in path.read_text().splitlines():
        if line.startswith("["):
            inside = line.strip() == "[sources.search_performance]"
        lines.append(f'access = "{mode}"' if inside and line.startswith("access") else line)
    path.write_text("\n".join(lines) + "\n")


def test_console_figures_are_read_until_they_are_stored(project, tmp_path):  # noqa: F811
    access(project, "browser")
    for routine in ("baseline", "audit", "weekly"):
        assert {"console_queries", "console_daily"} <= set(steps(project, routine))
    assert "console_queries" not in steps(project, "daily")
    assert any("console connected" in n for n in checked(project)["notes"])
    row = {"breakdown": "query", "query": "bolts", "clicks": 1, "impressions": 90, "position": 8}
    assert store(project, tmp_path, "queries", console([row], "2026-10-05", "2027-01-02")) == 0
    env = runstore.load_reading(contract(project), TODAY, "search_performance", "queries")
    assert env["access"] == "mcp" and collectors.validate_reading(env) == []
    left = steps(project)
    assert "console_queries" not in left and "console_daily" in left
    access(project, "api")
    assert "console_daily" not in steps(project)


def test_an_audit_with_good_readings_still_does_the_free_reads(project, tmp_path):  # noqa: F811
    for capability, document in records().items():
        assert ingest(project, tmp_path, capability, document) == 0
    assert list(steps(project, "audit")) == ["project", "console_queries", "console_daily"]


def test_an_unconnected_console_is_said_and_is_the_owners(project, tmp_path):  # noqa: F811
    access(project, "browser")
    ingest(project, tmp_path, "market_usage",
           usage_record(project_exists=True, console_connected=False))
    assert steps(project)["console_queries"]["not_read"] == market.NO_CONSOLE
    assert any("owner" in h for h in market.hints(contract(project), TODAY))
    assert not any("console connected" in n for n in checked(project)["notes"])


def test_the_query_map_reads_the_stored_queries(project, tmp_path):  # noqa: F811
    access(project, "browser")
    rows = [{"breakdown": "query", "query": f"bolt {n}", "clicks": 0, "impressions": 200 - n,
             "position": 9} for n in range(3)]
    store(project, tmp_path, "queries", console(rows, "2026-10-05", "2027-01-02"))
    assert run(project, "research", "query-map", "--today", TODAY) == 0
    found = runstore.load_json(contract(project), TODAY, "lists/query-map.json")
    assert {r["query"] for r in found["rows"]} == {"bolt 0", "bolt 1", "bolt 2"}
    assert any("stored reading" in c for c in found["caveats"])


def test_a_spike_on_excluded_days_is_not_growth(project, tmp_path):  # noqa: F811
    access(project, "browser")
    end = date(2027, 1, 1)
    spike = {"2026-12-15", "2026-12-16"}
    rows = []
    for back in range(112):
        day = (end - timedelta(days=back)).isoformat()
        rows.append({"breakdown": "date", "date": day, "clicks": 2,
                     "impressions": 9000 if day in spike else 100 if back < 28 else 300})
    store(project, tmp_path, "daily", console(rows, rows[-1]["date"], rows[0]["date"]))
    # The console's own total is a day newer than the daily rows.
    store(project, tmp_path, "week", console([], "2026-12-27", "2027-01-02"))

    def change():
        (google,) = [s for s in loss.sources(contract(project), TODAY, date(2027, 1, 4), None)
                     if s["source"] == "google"]
        assert google["data_date"] == "2027-01-01"
        return google["metrics"]["impressions"]["28"]["relative_change"]

    assert change() > 1
    for day in sorted(spike):
        run(project, "data", "exclude-days", "--add", day, "--reason", "machine traffic",
            "--today", TODAY)
    assert change() < -0.6


def test_tracked_searches_are_shown_without_a_list_in_the_plan(project, tmp_path,  # noqa: F811
                                                               statuses):  # noqa: F811
    def row(word, place, volume):
        return {"kind": "tracked", "keyword": word, "position": place, "volume": volume}

    ingest(project, tmp_path, "market_ranks", record({"tracked": 3}, [
        row("small", None, 10), row("big", None, 900), row("brand", 1, 5)]))
    found = checked(project)
    (finding,) = rows_of(found, "market_positions")
    assert finding["level"] == "info" and "2 of 3 tracked searches" in finding["message"]
    assert [r["keyword"] for r in listed(found, "tracked_searches")] == ["brand", "big", "small"]
    text = "\n".join(market.report(contract(project), TODAY)[1])
    assert "Tracked searches with a position: 1 of 3" in text


def test_an_undeclared_capability_is_named(project, tmp_path, statuses):  # noqa: F811
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace(
        '[sources.market_ranks]\nprovider = "ahrefs"\naccess = "mcp"\n', ""))
    ingest(project, tmp_path, "market_usage", usage_record(project_exists=True, tracked_used=41))
    assert any("market_ranks is not declared" in h and "41 searches" in h
               for h in market.hints(contract(project), TODAY))
    (finding,) = rows_of(checked(project), "market_positions")
    assert "not declared in the contract" in finding["message"]


def test_links_without_spam_and_what_changed(project, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(live, "get", lambda url, view, **_: (Response(
        url, url, 200, {"content-type": "text/html"}, b"<html></html>", [], 0.0), []))
    site = "https://www.example.com"
    assert "2026-10-06" in steps(project)["link_changes"]["read"]
    ingest(project, tmp_path, "market_links", record(
        {"linking_domains": 100, "real_linking_domains": 30, "new_linking_domains": 1,
         "lost_linking_domains": 0},
        [linking("old.example", spam=False), linking("news.example", spam=False, change="new",
                                                     authority=60, url=site + "/fine")]))
    found = checked(project)
    assert "70 of 100 linking domains" in rows_of(found, "market_spam_domains")[0]["message"]
    assert [r["domain"] for r in listed(found, "new_links")] == ["news.example"]
    assert listed(found, "lost_links") == [] and not rows_of(found, "market_lost_links")
    text = "\n".join(market.report(contract(project), TODAY)[1])
    assert "not flagged as spam: 30" in text and "new: news.example, authority 60" in text


def test_a_list_read_without_spam_is_no_proof_of_no_spam(project, tmp_path, statuses):  # noqa: F811
    ingest(project, tmp_path, "market_links", record(
        {"linking_domains": 100}, [linking("old.example", spam=False)]))
    assert rows_of(checked(project), "market_spam_domains")[0]["state"] == "not_read"


def test_the_row_cap_does_not_drop_the_changes(project, tmp_path):  # noqa: F811
    path = project / ".creo" / "seo.toml"
    path.write_text(path.read_text().replace("[market]\n", "[market]\nrows_per_list = 2\n"))
    ingest(project, tmp_path, "market_links", record({}, [
        *[linking(f"d{n}.example") for n in range(5)], linking("new.example", change="new"),
        linking("lost.example", change="lost")]))
    env = runstore.load_reading(contract(project), TODAY, "market_links")
    assert {"new.example", "lost.example"} <= {r["domain"] for r in env["rows"]}


def test_a_lost_link_counts_as_a_gap_again(project, tmp_path, statuses):  # noqa: F811
    rivals = contract(project).market["competitors"]
    ingest(project, tmp_path, "market_links", record({}, [
        linking("old.example"), linking("news.example", change="lost"),
        *[linking("news.example", host) for host in rivals]]))
    assert [r["domain"] for r in listed(checked(project), "link_gap")] == ["news.example"]
