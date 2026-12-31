"""Assistant surface: tool agreement, usage from the port, listing state."""

from __future__ import annotations

import json
import shutil
import sys

from creo_seo.geo import assistant_surface as surface
from test_geo_common import DATA, cli, project

USAGE = """import json
rows = [{"day": f"2026-01-{d:02d}", "calls": 10, "errors": 1, "accounts": d - 6,
         "signups_after_connect": 1} for d in range(8, 15)]
print(json.dumps({"port": "assistant_usage", "spec": 1, "status": "ok", "source": "sample",
                  "access": "command", "generated_at": "2026-01-15T09:00:00Z",
                  "data_through": "2026-01-14", "rows": rows}))
"""


def test_tool_names_forms():
    assert surface.tool_names('["a_b", {"name": "c_d"}]') == ["a_b", "c_d"]
    assert surface.tool_names("# c\na_b\nc_d\n") == ["a_b", "c_d"]


def test_surface(copy_fixture):
    root = project(copy_fixture)
    path = root / ".creo/seo.toml"
    path.write_text(path.read_text().replace(
        '[sources.assistant_usage]\naccess = "none"\n', "").replace(
        "[adapters]\n", f'[adapters]\nassistant_usage = "{sys.executable} usage.py"\n'))
    (root / "usage.py").write_text(USAGE)
    shutil.copy(DATA / "tools.json", root / "tools.json")
    (root / "llms.txt").write_text("Tools: `find_part`, `list_brands`, `old_tool`. See `llms.txt`.")
    (root / "page.html").write_text("<p><code>find_part</code> list_brands get_stock</p>")
    result = cli(root, "geo", "surface", "--tools", "tools.json", "--llms", "llms.txt",
                 "--page", "page.html")
    documents = result["agreement"]["documents"]
    assert documents["llms.txt"] == {"state": "measured", "missing": ["get_stock"],
                                     "unlisted": ["old_tool"]}
    assert documents["public pages"]["missing"] == []
    assert result["usage"]["calls"] == {"value": 70, "state": "measured"}
    assert result["usage"]["accounts_peak_day"]["value"] == 8
    assert result["usage"]["summary"]["assistant_calls_7d"]["value"] == 70
    assert result["usage"]["summary"]["assistant_error_share"]["value"] == 0.1
    row = cli(root, "weekly", "record", "--dry-run", code=None)["row"]
    assert row["assistant_calls_7d"] == "70" and row["assistant_error_share"] == "0.1"
    report = cli(root, "geo", "report")
    geo = {c["id"]: c for c in report["scorecards"]["geo"]["checks"]}
    assert geo["geo.assistant_surface"]["result"] == "warn"


def test_no_usage_source_is_not_zero(copy_fixture):
    result = cli(project(copy_fixture), "geo", "surface")
    assert result["usage"]["calls"]["value"] is None
    assert result["agreement"]["state"] == "not_read"
    assert "surface.usage_not_read" in {f["id"] for f in result["findings"]}
    assert json.dumps(result).count('"value": 0') == 0


def test_module_not_listed(copy_fixture):
    cli(copy_fixture("content-locales"), "geo", "surface", code=3)
