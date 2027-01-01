"""report pdf: the markdown renderer, the page, the printing and the command."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from creo_seo import actionplan, baseline, cli, report_markdown, report_pages, report_print, runstore
from creo_seo import contract as contract_module

DAY = "2027-01-04"
PAGE = b"%PDF-1.4\n1 0 obj << /Type /Pages >>\n2 0 obj << /Type /Page >>\n%%EOF\n"


@pytest.fixture(autouse=True)
def engine_home(monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "engine-home"))
    monkeypatch.delenv("CREO_SEO_BROWSER", raising=False)
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)


def browser(folder: Path, name: str, what: str) -> Path:
    """A stand-in for a browser: writes a PDF, writes garbage, fails or hangs."""
    folder.mkdir(parents=True, exist_ok=True)
    act = {"good": f"open(out,'wb').write({PAGE!r})", "garbage": "open(out,'wb').write(b'nope')",
           "nothing": "pass", "fails": "sys.exit(3)", "hangs": "time.sleep(60)"}[what]
    path = folder / name
    path.write_text(
        f"#!{sys.executable}\nimport sys, time\n"
        "out = next(a.split('=', 1)[1] for a in sys.argv if a.startswith('--print-to-pdf='))\n"
        f"open({str(path) + '.args'!r}, 'w').write('\\n'.join(sys.argv[1:]))\n{act}\n",
        encoding="utf-8")
    path.chmod(0o755)
    return path


class Project:
    def __init__(self, root: Path):
        self.root = root

    @property
    def contract(self):
        return contract_module.load(self.root / ".creo" / "seo.toml")[0]

    def folder(self, day: str = DAY) -> Path:
        return runstore.run_dir(self.contract, day)

    def put(self, name: str, text: str, day: str = DAY) -> Path:
        path = self.folder(day) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def run(self, *args: str, code: int = 0) -> str:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = cli.main(["--cwd", str(self.root), *args])
        text = out.getvalue() + err.getvalue()
        assert got == code, f"{' '.join(args)} -> {got}\n{text}"
        assert "Traceback" not in text
        return text

    def pdf(self, *args: str, code: int = 0) -> str:
        return self.run("report", "pdf", *args, code=code)


@pytest.fixture
def project(copy_fixture, monkeypatch, tmp_path) -> Project:
    if os.name == "nt":
        pytest.skip("the stand-in browser is a script with a shebang line")
    found = Project(copy_fixture("programmatic-recovery"))
    monkeypatch.setenv("CREO_SEO_BROWSER", str(browser(tmp_path / "bin", "fake", "good")))
    return found


def finding(n: int, level: str, **more) -> dict:
    return {"id": f"F{n}", "step": "site", "kind": "code", "catalog_id": None, "level": level,
            "family": "parts", "state": "measured", "status": "new",
            "evidence": f"https://www.example.com/parts/{n}/", "message": f"message number {n}",
            **more}


def make_baseline(project: Project, *, finished: bool = True, markdown: str = "# T\n\nBody.\n",
                  findings: list | None = None, day: str = DAY) -> None:
    steps = {name: {"status": "done", "reason": None, "needs": [], "declared": True}
             for name in baseline.STEP_NAMES}
    steps["search_bing"] = {"status": "not_read", "reason": "a sign-in page", "needs": [],
                            "declared": True}
    if not finished:
        steps["edge"]["status"] = steps["tracking"]["status"] = "pending"
    state = {"run_date": day, "engine_version": "2.5.0", "unattended": False,
             "previous_baseline": None, "finished_at": "2027-01-04T10:00:00Z" if finished else None,
             "steps": steps}
    runstore.save_json(project.contract, day, baseline.STATE_FILE, state)
    if findings is not None:
        runstore.save_json(project.contract, day, baseline.REGISTER_FILE,
                           {"findings": findings, "steps": {}, "unverified": []})
    project.put("baseline-report.md", markdown, day)


# -- the renderer ---------------------------------------------------------------

class Read(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.tags, self.links, self.text = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag == "a":
            self.links.append(dict(attrs).get("href"))

    def handle_data(self, data):
        self.text.append(data)

    def handle_endtag(self, tag):
        if tag not in ("a", "strong", "em", "code", "span", "wbr"):
            self.text.append(" ")

    @property
    def words(self) -> str:
        return " ".join("".join(self.text).split())


SOURCE = """# Title here

Alpha **bravo** and *charlie* with `delta <x>` and snake_case_name.
Second line of the paragraph.\\
After a break.

## Section

- echo
  - foxtrot nested
    wrapped golf
- [ ] hotel open
- [x] india done

3. juliett
7. kilo

| Lima | Mike |
|:-----|-----:|
| november \\| oscar | papa | extra-cell |
| quebec |

```text
**romeo** <!-- kept -->
```

> sierra quoted

---

[tango](https://www.example.com/t) [uniform](notes.md) <https://www.example.com/a>
See https://www.example.com/v(1), then ![victor](https://www.example.com/w.png).

<!-- creo:marker
xray hidden -->
<div onclick="y()">yankee</div>
2027. zulu is a year
*unclosed and ** stray
"""


def test_the_renderer_builds_the_blocks():
    out = report_markdown.render(SOURCE)
    tags = Read(out).tags
    for tag in ("h1", "h2", "ul", "ol", "li", "table", "thead", "th", "td", "pre", "code",
                "blockquote", "hr", "strong", "em", "br"):
        assert tag in tags, tag
    assert '<li value="3">juliett</li><li value="7">kilo</li>' in out
    assert '<th class="right">Mike</th>' in out and "november | oscar" in out
    assert "snake_case_name" in out and "<span class=\"box\">x</span>" in out
    assert re.search(r"<ul><li>echo<ul><li>foxtrot nested wrapped golf</li></ul></li>", out)
    assert "creo:marker" not in out and "xray" not in out
    assert "&lt;!-- kept --&gt;" in out


def test_no_word_of_the_source_is_lost():
    read = Read(report_markdown.render(SOURCE))
    everything = read.words + " " + " ".join(read.links)
    source = re.sub(r"<!-- creo.*?-->", "", SOURCE, flags=re.S)
    missing = [w for w in re.findall(r"[A-Za-z]{2,}", source) if w not in everything]
    assert not missing


def test_hostile_text_stays_text():
    out = report_markdown.render(
        "<script>alert(1)</script> [go](javascript:alert(2)) ![i](https://evil.example/p.png)\n\n"
        "<img src=x onerror=alert(3)> [d](data:text/html,x) <javascript:alert(4)>\n\n"
        '[q](https://www.example.com/"onmouseover="alert(5))\n')
    read = Read(out)
    assert not {"script", "img", "iframe", "style"} & set(read.tags)
    assert all(link.startswith("https://www.example.com/") for link in read.links)
    assert "onmouseover=" not in re.sub(r'href="[^"]*"', "", out).split("<a")[0]
    assert "<script>" not in out and "alert(1)" in read.words


def test_long_words_may_wrap_and_large_or_deep_input_does_not_fail():
    url = "https://www.example.com/" + "a" * 200
    out = report_markdown.render(url)
    assert "<wbr>" in out and Read(out).links == [url] and url in Read(out).words
    report_markdown.render("> " * 500 + "deep\n\n" + "*" * 50000)
    report_markdown.render("\n".join(" " * n + "- x" for n in range(60)))
    assert "```" not in report_markdown.render("```\nunclosed")


def test_the_page_has_a_strict_policy_and_a_safe_margin_text():
    page = report_pages.markdown_page(
        site='x"}</style><script>', subtitle="s", date=DAY, version="1", stage="s", markdown="m")
    assert "default-src 'none'; style-src 'unsafe-inline'" in page
    assert page.count("</style>") == 1 and "<script>" not in page
    assert "counter(page)" in page and "counter(pages)" in page


# -- the baseline page ----------------------------------------------------------

def test_the_baseline_pdf_and_its_page(project, monkeypatch):
    monkeypatch.setenv("SAMPLE_API_KEY", "s3cretvalue-123456")
    findings = [finding(1, "fail", catalog_id="IDX-01"), finding(2, "warn"),
                finding(3, "info", catalog_id="IDX-01"), finding(4, "info")]
    make_baseline(project, findings=findings,
                  markdown="# SEO report: dropped title\n\n## Alarms\n\n- key s3cretvalue-123456\n")
    for kind, title, extra in (("code", "Fix it", ["--finding", "F1"]),
                               ("decision", "Decide it", []), ("code", "Leave it", [])):
        project.run("actionplan", "add", "--kind", kind, "--title", title, "--today", DAY, *extra)
    project.run("actionplan", "set", "AP-3", "--state", "dropped", "--reason", "not wanted",
                "--today", DAY)
    said = project.pdf("--kind", "baseline", "--html")
    out = project.folder() / "baseline-report.pdf"
    assert out.read_bytes() == PAGE and f"saved {out} (1 page)" in said
    page = out.with_suffix(".html").read_text(encoding="utf-8")
    words = Read(page.split("<body>")[1]).words
    for expected in ("At a glance", "What was checked", "Bing search console", "a sign-in page",
                     "Not read", "separate document", "2 items", "message number 1",
                     "message number 2", "Info findings, as counts", "no catalog id",
                     "lists/findings.json", "Alarms"):
        assert expected in words, expected
    assert "Draft:" not in words and "dropped title" not in words
    assert "message number 3" not in words and "s3cretvalue" not in page
    assert "AP-1" not in words and "Fix it" not in words
    assert "audit started on engine 2.5.0" in words
    assert "search_bing" not in words
    assert not re.search(r"(?i)\bscore\b", words)
    args = (Path(os.environ["CREO_SEO_BROWSER"] + ".args")).read_text()
    assert "--host-resolver-rules=MAP * ~NOTFOUND" in args and "--no-sandbox" not in args
    assert "--no-pdf-header-footer" in args and "--user-data-dir=" in args
    assert not list(project.folder().glob(".report-*"))


def test_a_draft_says_how_many_steps_are_open_and_missing_parts_are_said(project):
    make_baseline(project, finished=False)
    project.pdf("--kind", "baseline", "--html")
    words = Read((project.folder() / "baseline-report.html").read_text().split("<body>")[1]).words
    assert "Draft: 2 steps are still open." in words
    assert "Findings: not read." in words \
        and "No action items are recorded yet." in words
    assert "Findings by level" not in words


def test_an_audit_of_an_older_engine_with_fewer_steps_still_reads(project):
    for finished, wanted in ((True, "not_read"), (False, "pending")):
        make_baseline(project, finished=finished)
        state = runstore.load_json(project.contract, DAY, baseline.STATE_FILE)
        del state["steps"]["codebase"]
        runstore.save_json(project.contract, DAY, baseline.STATE_FILE, state)
        assert baseline.load_state(project.contract, DAY)["steps"]["codebase"]["status"] == wanted
        project.run("baseline", "status", "--today", DAY)


def test_action_plan_goes_to_the_newest_baseline(project):
    make_baseline(project, day="2026-10-01")
    make_baseline(project)
    project.run("actionplan", "add", "--kind", "code", "--title", "Fix it", "--today", DAY)
    project.pdf("--kind", "action-plan", "--html")
    assert (project.folder() / "action-plan.pdf").is_file()
    assert "AP-1" in (project.folder() / "action-plan.html").read_text()


def test_the_action_plan_sorts_by_advice_and_names_shared_titles(project):
    make_baseline(project, findings=[finding(1, "fail"), finding(2, "fail")])

    def add(kind, title, *extra):
        project.run("actionplan", "add", "--kind", kind, "--title", title, "--today", DAY, *extra)

    def change(item, *extra):
        project.run("actionplan", "set", item, *extra, "--today", DAY)

    add("code", "Same title", "--finding", "F1")
    add("code", "Same title", "--finding", "F2")
    for kind, title in (("decision", "Decide it"), ("code", "Wait"), ("code", "False alarm"),
                        ("code", "Twice"), ("code", "Unwanted")):
        add(kind, title)
    change("AP-4", "--recommend", "later", "--because", "after the switch")
    change("AP-5", "--recommend", "drop", "--because", "checked: the page is right")
    change("AP-6", "--state", "dropped", "--reason", "duplicate of AP-1")
    change("AP-7", "--state", "dropped", "--reason", "not wanted")
    project.pdf("--kind", "action-plan", "--html")
    words = Read((project.folder() / "action-plan.html").read_text().split("<body>")[1]).words
    parts = ["by advice", "For you to do or decide", "AP-3: Decide it", "For the engine to do Not yet in a batch",
             "AP-1: Message number 1", "AP-2: Message number 2", "Advice: leave for later",
             "after the switch", "Advice: drop", "checked: the page is right", "Already dropped",
             "Reason: not wanted", "1 duplicate(s)"]
    places = [words.index(p) for p in parts]
    assert places == sorted(places)
    assert "Twice" not in words and "Problem type: Same title" in words


@pytest.mark.parametrize("kind, name", [("weekly", "report.md"), ("daily", "daily-report.md"),
                                        ("audit", "audit-report.md"), ("geo", "geo-report.md")])
def test_each_other_kind_takes_the_newest_run_that_holds_it(project, kind, name):
    project.put(name, "# Old\n", "2026-12-01")
    project.put(name, f"# New {kind}\n\nwords\n")
    project.put("unrelated.txt", "x", "2027-02-01")
    project.pdf("--kind", kind, "--html")
    html = (project.folder() / name).with_suffix(".html").read_text()
    assert f"New {kind}" in html and (project.folder() / name).with_suffix(".pdf").is_file()
    project.pdf("--kind", kind, "--run-date", "2026-12-01")
    assert (project.folder("2026-12-01") / name).with_suffix(".pdf").is_file()


def test_missing_markdown_names_the_file_and_the_workflow(project):
    said = project.pdf("--kind", "weekly", code=1)
    assert "report.md" in said and "/creo-seo:weekly" in said
    said = project.pdf("--kind", "baseline", "--run-date", DAY, code=1)
    assert "baseline-report.md" in said and DAY in said and "/creo-seo:baseline" in said
    assert "baseline.json" in project.pdf("--kind", "action-plan", code=1)
    project.pdf("--kind", "weekly", "--run-date", "soon", code=2)


def test_any_markdown_file_inside_the_project_and_nothing_else(project, tmp_path):
    (project.root / "note.md").write_text("# Note\n", encoding="utf-8")
    project.pdf("--file", "note.md")
    assert (project.root / "note.pdf").read_bytes() == PAGE
    project.pdf("--file", "note.md", "--out", "docs/copy.pdf")
    assert (project.root / "docs" / "copy.pdf").is_file()
    outside = tmp_path / "outside.md"
    outside.write_text("x", encoding="utf-8")
    (project.root / "link.md").symlink_to(outside)
    (project.root / "away").symlink_to(tmp_path)
    (project.root / "disguised.md").symlink_to(project.root / ".creo" / "seo.toml")
    for source in (str(outside), "link.md", "../outside.md", "disguised.md", ".creo/seo.toml",
                   "absent.md"):
        project.pdf("--file", source, code=1)
    for out in (str(tmp_path / "o.pdf"), "away/o.pdf", "../o.pdf", "o.txt", "note.md"):
        project.pdf("--file", "note.md", "--out", out, code=1)
    assert not list(tmp_path.glob("o*.pdf")) and not list(tmp_path.glob("o.txt"))
    (project.root / "mine.pdf").write_text("not a pdf", encoding="utf-8")
    assert "not a PDF" in project.pdf("--file", "note.md", "--out", "mine.pdf", code=1)
    assert (project.root / "mine.pdf").read_text() == "not a pdf"
    project.pdf("--kind", "weekly", "--out", "x.pdf", code=1)


def test_a_run_folder_that_leads_outside_is_refused(project, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "report.md").write_text("x", encoding="utf-8")
    runs = runstore.runs_dir(project.contract)
    runs.mkdir(parents=True, exist_ok=True)
    (runs / DAY).symlink_to(elsewhere)
    assert "outside" in project.pdf("--kind", "weekly", code=1)


def test_a_foreign_html_file_is_not_overwritten(project):
    (project.root / "note.md").write_text("# N\n", encoding="utf-8")
    (project.root / "note.html").write_text("my page", encoding="utf-8")
    project.pdf("--file", "note.md", "--html")
    assert (project.root / "note.html").read_text() == "my page"
    assert report_pages.MARK in (project.root / "note.print.html").read_text()


def test_json_output(project):
    project.put("report.md", "# R\n")
    found = json.loads(project.run("--json", "report", "pdf", "--kind", "weekly"))
    assert found["pages"] == 1 and found["html"] is None and found["pdf"].endswith("report.pdf")


# -- printing -------------------------------------------------------------------

def test_no_browser_keeps_the_html_and_exits_3(project, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_BROWSER", str(tmp_path / "absent"))
    project.put("report.md", "# R\n")
    said = project.pdf("--kind", "weekly", code=3)
    assert (project.folder() / "report.html").is_file()
    assert not (project.folder() / "report.pdf").exists()
    assert "print to PDF" in said and "CREO_SEO_BROWSER" in said


@pytest.mark.parametrize("what", ["garbage", "nothing", "fails", "hangs"])
def test_a_failed_print_keeps_the_previous_pdf(project, monkeypatch, tmp_path, what):
    monkeypatch.setattr(report_print, "TIMEOUT", 1)
    monkeypatch.setenv("CREO_SEO_BROWSER", str(browser(tmp_path / "bad", what, what)))
    project.put("report.md", "# R\n")
    old = project.put("report.pdf", "%PDF old")
    project.pdf("--kind", "weekly", code=3)
    assert old.read_text() == "%PDF old"
    assert (project.folder() / "report.html").is_file()
    assert not list(project.folder().glob(".*"))


def test_the_second_browser_is_tried_when_the_first_fails(project, monkeypatch, tmp_path):
    folder = tmp_path / "path"
    browser(folder, "google-chrome", "fails")
    browser(folder, "chromium", "good")
    monkeypatch.delenv("CREO_SEO_BROWSER")
    monkeypatch.setenv("PATH", str(folder))
    monkeypatch.setattr(report_print, "_locations", lambda: [])
    assert [Path(p).name for p in report_print.candidates()] == ["google-chrome", "chromium"]
    project.put("report.md", "# R\n")
    said = project.pdf("--kind", "weekly")
    assert "exit code 3" in said and (project.folder() / "report.pdf").read_bytes() == PAGE


@pytest.mark.parametrize("there", [True, False])
def test_doctor_says_which_browser_prints(project, monkeypatch, tmp_path, there):
    if not there:
        monkeypatch.setenv("CREO_SEO_BROWSER", str(tmp_path / "absent"))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        cli.main(["--cwd", str(project.root), "--json", "doctor"])
    found = next(c for c in json.loads(out.getvalue())["checks"] if c["id"] == "reports.pdf")
    assert found["status"] == "info"
    assert ("fake" if there else "no Chromium-family browser") in found["message"]


def test_a_real_browser_prints_a_pdf(project, monkeypatch):
    monkeypatch.delenv("CREO_SEO_BROWSER")
    if not report_print.candidates():
        pytest.skip("no Chromium-family browser is installed")
    make_baseline(project, findings=[finding(1, "fail")])
    printed, problems = report_print.to_pdf(
        report_pages.markdown_page(site="s", subtitle="t", date=DAY, version="1", stage="s",
                                   markdown=SOURCE), project.root / "real.pdf")
    if not printed:
        pytest.skip(f"the installed browser cannot print here: {problems}")
    assert report_print.is_pdf(project.root / "real.pdf")
    assert report_print.page_count(project.root / "real.pdf") >= 1
