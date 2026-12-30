"""The reader against a local panel server that requires the token, and command adapters."""

from __future__ import annotations

import contextlib
import copy
import json
import re
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from conftest import PLUGIN_ROOT, run_cli
from creo_seo.resolver import resolve
from creo_seo.stats import conformance, reader

SAMPLES = Path(__file__).parent / "data" / "stats" / "L3"
TOKEN = "sample-reader-token-123456"
ROOT = "/api/growth-stats/v1"
TODAY = "2026-12-28"
WINDOW = {"from": "2026-12-21", "to": "2026-12-27"}


def samples() -> dict:
    return copy.deepcopy(conformance.load_samples(SAMPLES)[0])


class PanelServer:
    """Serves documents by name; a value may be a function of the query."""

    def __init__(self, documents: dict):
        self.documents = documents
        self.requests: list[str] = []
        self.status: int | None = None

    def handler(self):
        panel = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                parts = urlsplit(self.path)
                panel.requests.append(self.path)
                query = {k: v[0] for k, v in parse_qs(parts.query).items()}
                name = parts.path.removeprefix(ROOT).strip("/").removeprefix("reports/")
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self.reply(401, {"error": "unauthorized"})
                if panel.status:
                    return self.reply(panel.status, {}, {"Retry-After": "30"})
                if name == "funnel" and "by" not in query and "funnel_total" in panel.documents:
                    name = "funnel_total"
                found = panel.documents.get(name)
                if found is None:
                    return self.reply(404, {})
                return self.reply(200, found(query) if callable(found) else found)

            def reply(self, status, body, headers=None):
                data = json.dumps(body).encode()
                self.send_response(status)
                for key, value in {"Content-Type": "application/json",
                                   "Content-Length": str(len(data)), **(headers or {})}.items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

        return Handler


@contextlib.contextmanager
def serve(documents: dict):
    panel = PanelServer(documents)
    server = ThreadingHTTPServer(("127.0.0.1", 0), panel.handler())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    panel.origin = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield panel
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def point_at(project: Path, origin: str) -> Path:
    """Aim the content-locales fixture's [stats] and local_url at the test server."""
    path = project / ".creo" / "seo.toml"
    text = path.read_text()
    text = re.sub(r'local_url = "[^"]*"', f'local_url = "{origin}"', text)
    text = re.sub(r'endpoint = "[^"]*"', f'endpoint = "{origin}{ROOT}"', text)
    path.write_text(text)
    return project


@pytest.fixture(autouse=True)
def engine_home(tmp_path, monkeypatch):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_CREDENTIALS_FILE", raising=False)
    monkeypatch.setenv("GROWTH_STATS_TOKEN", TOKEN)


@pytest.fixture
def panel(copy_fixture):
    with serve(samples()) as server:
        server.project = point_at(copy_fixture("content-locales"), server.origin)
        yield server


def read(panel, report="funnel", **kwargs) -> dict:
    return reader.read_report(resolve(cwd=panel.project), report, WINDOW, **kwargs)


def test_default_window_is_seven_complete_days():
    assert reader.default_window(TODAY) == WINDOW


def test_funnel_envelope_and_summary(panel):
    reply = read(panel)
    assert reply["status"] == "ok" and reply["port"] == "outcomes" and reply["access"] == "stats"
    assert reply["window"] == WINDOW and reply["data_through"] == "2026-12-27"
    assert {k: v["value"] for k, v in reply["summary"].items()} == {
        "sessions_ai_7d": 412, "sessions_organic_7d": 96, "conversions_7d": 26,
        "conversions_ai_7d": 12, "conversions_organic_7d": 8}
    assert TOKEN not in json.dumps(reply)


def test_zero_missing_and_suppressed_stay_apart(panel):
    reply = read(panel)
    ai, organic, direct = reply["rows"]
    assert ai["paid"] == 0 and organic["paid"] is None and ai["trial"] == "suppressed"
    assert direct["paid"] == 0


@pytest.mark.parametrize("value,state", [("suppressed", "not_read"), (None, "unavailable"), (0, "measured")])
def test_summary_states(panel, value, state):
    document = panel.documents["funnel"]
    document["rows"][0][document["columns"].index("signup")] = value
    document["meta"]["suppressed_cells"] += value == "suppressed"
    total = samples()["funnel"]
    total["query"]["by"] = []
    total["columns"].remove("channel")
    total["rows"] = [["2026-12-21", 708, 440, 641, 40, 9, 1]]
    total["meta"]["suppressed_cells"] = 0
    panel.documents["funnel_total"] = total
    summary = read(panel)["summary"]
    assert summary["conversions_ai_7d"]["state"] == state
    assert summary["conversions_ai_7d"]["value"] == (0 if value == 0 else None)
    if value == "suppressed":
        assert summary["conversions_7d"] == {"value": 40, "state": "measured"}


def test_stale_data_is_not_read(panel):
    panel.documents["funnel"]["meta"]["data_through"] = "2026-12-25"
    assert read(panel)["summary"]["conversions_7d"]["state"] == "not_read"


def test_untracked_step_is_not_read(panel):
    panel.documents["funnel"]["meta"]["warnings"] = [
        {"code": "step_not_tracked", "column": "signup", "message": "recorded from 2026-12-24"}]
    assert read(panel)["summary"]["conversions_7d"]["state"] == "not_read"


@pytest.mark.parametrize("status,word", [(429, "retry after 30"), (500, "HTTP 500")])
def test_server_errors_are_unavailable(panel, status, word):
    panel.status = status
    reply = read(panel)
    assert reply["status"] == "unavailable" and word in reply["reason"] and not reply["rows"]


def test_wrong_or_absent_token(panel, monkeypatch):
    monkeypatch.setenv("GROWTH_STATS_TOKEN", "another-token-value")
    reply = read(panel)
    assert reply["status"] == "unavailable" and "another-token-value" not in json.dumps(reply)
    monkeypatch.delenv("GROWTH_STATS_TOKEN")
    assert "GROWTH_STATS_TOKEN is not set" in read(panel)["reason"]


def test_nonconforming_report_is_refused(panel):
    panel.documents["funnel"]["columns"].append("email")
    for row in panel.documents["funnel"]["rows"]:
        row.append(None)
    reply = read(panel)
    assert reply["status"] == "unavailable" and "does not conform" in reply["reason"]


def test_token_is_not_sent_to_other_hosts_or_plain_http(panel):
    resolved = resolve(cwd=panel.project)
    for url in ("https://attacker.example.test/x", "http://www.example.org/api"):
        with pytest.raises(reader.ReaderUnavailable):
            reader.endpoint_for(resolved, url)
    assert not panel.requests


def test_cli_check_and_read(panel):
    code, out, err = run_cli(["--json", "stats", "check", "--today", TODAY], cwd=panel.project)
    report = json.loads(out)
    # The server answers every report with the sample window, so only transport is exercised.
    assert code == 0 and report["level"] == "L3", report
    assert TOKEN not in out + err
    code, out, err = run_cli(["stats", "read", "funnel", "--today", TODAY], cwd=panel.project)
    assert code == 0 and "ai_assistant" in out and TOKEN not in out + err


def test_open_endpoint_does_not_reach_l1(panel):
    class Open:
        def fetch_documents(self, window):
            return samples(), {"token_enforced": False}, []

    assert conformance.check(Open())["level"] == "L0"


def test_cli_read_unavailable_exits_3(panel):
    panel.status = 500
    code, out, _ = run_cli(["stats", "read", "funnel"], cwd=panel.project)
    assert code == 3 and "unavailable" in out


def _with_adapter(project: Path, command: str) -> Path:
    path = project / ".creo" / "seo.toml"
    text = path.read_text().replace('[sources.outcomes]\naccess = "stats"',
                                    '[sources.outcomes]\naccess = "command"')
    path.write_text(text.replace("[adapters]\n", f'[adapters]\noutcomes = "{command}"\n'))
    return project


@pytest.fixture
def adapter_project(copy_fixture):
    project = copy_fixture("content-locales")
    shutil.copy(PLUGIN_ROOT / "reference" / "stats" / "funnel-adapter.py", project / "funnel.py")
    lines = ["date,channel,ai_source,family,locale,sessions,engaged_sessions,visitors,signup,paid",
             "2026-12-22,organic_search,,articles,en,50,30,40,9,0",
             "2026-12-23,organic_search,,articles,en,46,20,40,7,",
             "2026-12-22,ai_assistant,chatgpt,articles,en,30,20,25,3,0",
             "2026-12-22,direct,,home,en,20,9,18,6,0",
             "2026-12-27,direct,,home,en,0,0,0,0,0",
             "2026-12-22,test,,home,en,999,9,18,99,9"]
    (project / "funnel.csv").write_text("\n".join(lines) + "\n")
    return _with_adapter(project, "python3 funnel.py --csv funnel.csv")


def test_reference_adapter(adapter_project):
    resolved = resolve(cwd=adapter_project)
    reply = reader.read_report(resolved, "funnel", WINDOW)
    assert reply["status"] == "ok" and reply["access"] == "command", reply["reason"]
    rows = {r["channel"]: r for r in reply["rows"]}
    assert "test" not in rows and rows["organic_search"]["sessions"] == 96
    assert rows["organic_search"]["paid"] is None and rows["organic_search"]["visitors"] is None
    assert rows["ai_assistant"]["signup"] == "suppressed"
    assert rows["direct"]["signup"] == "suppressed", "a second cell hides the first"
    assert reply["summary"]["conversions_ai_7d"]["state"] == "not_read"
    assert reply["summary"]["conversions_7d"] == {"value": 25, "state": "measured"}
    assert conformance.check({"funnel": {**reply, "summary": None}})["level"] == "L0"


def test_reference_adapter_plain_port_form_and_missing_csv(adapter_project):
    resolved = resolve(cwd=adapter_project)
    plain = reader.envelope.run_adapter("python3 funnel.py --csv funnel.csv", "outcomes",
                                        ["--from", WINDOW["from"], "--to", WINDOW["to"]], adapter_project)
    assert plain["rows"]
    (adapter_project / "funnel.csv").unlink()
    reply = reader.read_report(resolved, "funnel", WINDOW)
    assert reply["status"] == "unavailable" and "cannot read" in reply["reason"]


def test_fixture_adapter_with_only_from_and_to(copy_fixture):
    resolved = resolve(cwd=copy_fixture("programmatic-recovery"))
    reply = reader.read_report(resolved, "funnel", WINDOW)
    assert reply["status"] == "ok" and reply["summary"]["conversions_7d"]["value"] == 14
    assert any("suppressed (small group)" in c for c in reply["caveats"])


def test_no_source_is_unavailable(copy_fixture):
    reply = reader.read_report(resolve(cwd=copy_fixture("prelaunch")), "funnel", WINDOW)
    assert reply["status"] == "unavailable" and "no outcomes source" in reply["reason"]


def test_stats_check_passes_on_the_adapter_fixture(copy_fixture):
    project = copy_fixture("programmatic-recovery")
    code, out, err = run_cli(["stats", "check", "--today", "2026-12-30", "--json"], cwd=project)
    assert code == 0, out + err
    report = json.loads(out)
    assert report["level"] == "L0"
    assert not [f for f in report["findings"] if f["level"] == "error"]


def test_saved_reports_reach_the_analysis(panel):
    span = ["--from", "2026-11-30", "--to", "2026-12-27"]
    landing = panel.documents["landing"]
    landing["query"].update({"from": "2026-11-30", "to": "2026-12-27"})
    funnel = panel.documents["funnel"]
    funnel["query"].update({"from": "2026-11-30", "to": "2026-12-27"})
    day = ["--today", TODAY]
    for args in (["data", "pull", "outcomes", *span, *day],
                 ["stats", "read", "landing", "--save", *day, *span],
                 ["stats", "read", "annotations", "--save", *day, *span]):
        code, out, err = run_cli(args, cwd=panel.project)
        assert code == 0, (args, out, err)
    folder = next(panel.project.rglob(f"{TODAY}/panel"))
    assert {p.name for p in folder.iterdir()} == {"landing.json", "annotations.json"}
    code, out, err = run_cli(["--json", "analyze", "converting-pages", *day],
                             cwd=panel.project)
    assert code == 0, (out, err)
    found = json.loads(out)
    rows = found["candidates"] + found["undetermined"]
    assert any(r["page"] for r in rows), found
