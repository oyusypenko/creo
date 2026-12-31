"""Access logs into the crawler_summary shape."""

from __future__ import annotations

import json

from creo_seo import envelope, minischema
from creo_seo.geo import botlogs
from test_geo_common import DATA, cli, project


def test_rows_and_verification(tmp_path):
    ranges = tmp_path / "gptbot.json"
    ranges.write_text(json.dumps({"prefixes": [{"ipv4Prefix": "198.51.100.0/24"}]}))
    lines = (DATA / "access.log").read_text().splitlines()
    result = botlogs.summarize(lines, botlogs.load_ranges([f"GPTBot={ranges}"]))
    rows = {r["bot"]: r for r in result["rows"]}
    assert rows["GPTBot"]["verification"] == "ip_verified"
    assert rows["GPTBot"]["purpose"] == "training"
    assert rows["OAI-SearchBot"] == {"bot": "OAI-SearchBot", "purpose": "search",
                                     "verification": "user_agent_only", "status_class": "4xx",
                                     "hits": 1}
    assert rows["other"]["hits"] == 1
    assert (result["lines"], result["unparsed"], result["not_bots"]) == (6, 1, 1)
    env = envelope.make("crawler_summary", result["rows"], source="x", access="csv")
    assert not minischema.errors(envelope.validate(env))


def test_range_of_one_bot_verifies_no_other(tmp_path):
    ranges = tmp_path / "r.txt"
    ranges.write_text("ClaudeBot 198.51.100.0/24\n")
    lines = (DATA / "access.log").read_text().splitlines()
    result = botlogs.summarize(lines, botlogs.load_ranges([str(ranges)]))
    assert {r["verification"] for r in result["rows"]} == {"user_agent_only"}


def test_command(copy_fixture):
    root = project(copy_fixture)
    result = cli(root, "geo", "botlogs", "--file", str(DATA / "access.log"), "--save")
    assert result["findings"][0]["id"] == "botlogs.search_errors"
    assert (root / "docs/seo/runs/2026-01-15/readings/crawler_logs.json").is_file()
    cli(root, "geo", "botlogs", "--file", "missing.log", code=2)
