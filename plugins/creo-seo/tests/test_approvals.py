"""Approvals, the floor and the built-in caps."""

from __future__ import annotations

import json

from datetime import date, datetime, timedelta, timezone

import pytest

from creo_seo import approvals, cli, ledgers, resolver

TODAY = "2026-12-30"
PAGE = "https://www.example.com/guides/new-page/"


@pytest.fixture
def project(copy_fixture):
    return copy_fixture("programmatic-recovery")


def resolved_of(project):
    return resolver.resolve(cwd=project)


def ledger_of(project):
    return project / "docs/seo/ledgers/console-actions.jsonl"


def approve(project, action, ident="A-1", extra="", date="2026-12-01", limit="once"):
    with (project / "docs/seo/approvals.toml").open("a") as handle:
        handle.write(f'\n[[approval]]\nid = "{ident}"\ndate = {date}\nby = "owner"\n'
                     f'action = "{action}"\nlimit = "{limit}"\nconditions = "changed only"\n'
                     f'source = "plan"\n{extra}\n')


def no_approvals(project):
    (project / "docs/seo/approvals.toml").write_text("")


def decide(project, action, target=PAGE, today=TODAY, **kw):
    return approvals.decide(resolved_of(project), action, target, today=today, **kw)


def log(project, action, target=PAGE, today=TODAY, run_date=None):
    return approvals.record(resolved_of(project), action, target, "ok", approval_id=None,
                            run_date=run_date, at=f"{today}T09:00:00Z")


def test_unapproved_console_action_needs_the_owner_and_writes_nothing(project):
    before = ledger_of(project).read_bytes()
    decision = decide(project, "console.validate_fix")
    assert (decision.allowed, decision.code) == (False, 4)
    with pytest.raises(approvals.ApprovalRefused) as caught:
        log(project, "console.validate_fix")
    assert caught.value.code == 4
    assert ledger_of(project).read_bytes() == before


@pytest.mark.parametrize("action", [*approvals.FLOOR, "merge", "everything"])
def test_floor_is_refused_whatever_approvals_exist(project, action):
    approve(project, action)
    decision = decide(project, action)
    assert (decision.allowed, decision.code) == (False, 1)
    assert "No approval can grant it" in decision.reason
    with pytest.raises(approvals.ApprovalRefused):
        log(project, action)


@pytest.mark.parametrize("broad", ["everything", "go ahead", "console.*"])
def test_broad_record_never_matches(project, broad):
    no_approvals(project)
    approve(project, broad)
    records = approvals.load(resolved_of(project).contract)
    assert "not a grantable action" in records[0]["problems"][0]
    assert decide(project, "console.sitemap.submit").code == 4


@pytest.mark.parametrize("extra, date", [
    ("expires = 2026-12-29", "2026-12-01"),
    ("", "2026-12-31"),
    ("expiry = 2026-12-01", "2026-12-01"),  # a misspelled field must not grant forever
])
def test_expired_future_or_malformed_does_not_match(project, extra, date):
    approve(project, "indexnow.ping", extra=extra, date=date)
    assert decide(project, "indexnow.ping").code == 4


def test_expiry_day_is_included(project):
    approve(project, "indexnow.ping", extra=f"expires = {TODAY}")
    decision = decide(project, "indexnow.ping")
    assert decision.allowed and decision.approval_id == "A-1"
    assert decision.conditions == ["changed only"] and decision.cap["limit_text"] == "once"


def test_superseded_does_not_match(project):
    approve(project, "indexnow.ping")
    approve(project, "panel.run", ident="A-2", extra='supersedes = ["A-1"]')
    assert decide(project, "indexnow.ping").code == 4


@pytest.mark.parametrize("action, days", [
    ("console.sitemap.submit", 1), ("console.request_indexing", 30), ("console.validate_fix", 28),
    ("console.bing.submit_url", 1), ("indexnow.ping", 1),
    ("console.bing.recheck", 28), ("console.sitemap.delete_stale", 1),
])
def test_per_target_repeat_window(project, action, days):
    no_approvals(project)
    approve(project, action)
    log(project, action)
    start = date.fromisoformat(TODAY)
    inside = (start + timedelta(days=days - 1)).isoformat()
    assert decide(project, action, today=inside).code == 1
    assert decide(project, action, "HTTPS://WWW.example.com/guides/new-page/#top", today=inside).code == 1
    assert decide(project, action, today=(start + timedelta(days=days)).isoformat()).allowed


def test_request_indexing_per_run_cap(project):
    for n in range(5):
        log(project, "console.request_indexing", f"{PAGE}{n}/", run_date=TODAY)
    refused = decide(project, "console.request_indexing", run_date=TODAY)
    assert refused.code == 1 and "5 of 5" in refused.reason
    # Naming another run date on the same day does not reset the cap.
    assert decide(project, "console.request_indexing", run_date="2027-01-04").code == 1
    assert decide(project, "console.request_indexing", today="2027-01-04").allowed


def test_approval_tightens_and_never_loosens(project):
    no_approvals(project)
    approve(project, "console.request_indexing", extra="max_per_run = 99")
    approve(project, "console.request_indexing", ident="A-2", extra="max_per_run = 1")
    log(project, "console.request_indexing", PAGE + "one/")
    refused = decide(project, "console.request_indexing")
    assert refused.code == 1 and "approval cap" in refused.reason


def test_bing_daily_and_panel_monthly(project):
    approve(project, "console.bing.submit_url")
    for n in range(10):
        log(project, "console.bing.submit_url", f"{PAGE}{n}/")
    assert decide(project, "console.bing.submit_url").code == 1
    assert decide(project, "panel.run", "panel", today="2026-11-02").allowed  # monthly default
    log(project, "panel.run", "panel", today="2026-11-02")
    assert decide(project, "panel.run", "panel", today="2026-11-30").code == 1
    assert decide(project, "panel.run", "panel").allowed


@pytest.mark.parametrize("paid, extra, code", [
    ("never", "max_per_month = 5", 1), ("ask", "max_per_month = 5", 4),
    ("capped", "", 4), ("capped", "max_per_month = 1", 0),
])
def test_paid_api_follows_policy(project, paid, extra, code):
    path = project / ".creo/seo.toml"
    path.write_text(path.read_text().replace('paid_api = "ask"', f'paid_api = "{paid}"'))
    approve(project, "paid.api_call", extra=extra)
    assert decide(project, "paid.api_call", "panel-provider").code == code
    if code == 0:
        log(project, "paid.api_call", "panel-provider")
        assert decide(project, "paid.api_call", "panel-provider").code == 1


def test_wrong_approval_id_is_not_recorded(project):
    before = ledger_of(project).read_bytes()
    with pytest.raises(approvals.ApprovalRefused):
        approvals.record(resolved_of(project), "console.sitemap.submit", PAGE, "ok",
                         approval_id="A-2026-12-07-2", run_date=None, at=f"{TODAY}T09:00:00Z")
    assert ledger_of(project).read_bytes() == before


def test_corrupt_ledger_and_approvals_are_errors(project):
    ledger_of(project).write_text("not json\n")
    with pytest.raises(ledgers.LedgerError, match="line 1"):
        decide(project, "console.sitemap.submit")
    (project / "docs/seo/approvals.toml").write_text("[[approval\n")
    with pytest.raises(approvals.ApprovalsError):
        decide(project, "console.sitemap.submit")


def test_refused_lines_count_towards_no_cap_or_repeat_window(project):
    no_approvals(project)
    approve(project, "console.request_indexing")
    for n in range(6):
        ledgers.append(ledger_of(project), {
            "at": f"{TODAY}T08:00:0{n}Z", "action": "console.request_indexing", "target": PAGE,
            "result": "refused", "run_date": TODAY}, "console-actions")
    decision = decide(project, "console.request_indexing", run_date=TODAY)
    assert decision.allowed, decision.reason


def session(project, action="console.sitemap.submit", words="yes, submit it", target=PAGE):
    return approvals.decide_with_session(resolved_of(project), action, target, today=TODAY,
                                         owner_said=words)


def test_session_permission_applies_only_to_exit_4(project, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    no_approvals(project)
    allowed = session(project)
    assert allowed.allowed and allowed.owner_said == "yes, submit it"
    assert allowed.approval_id is None
    assert session(project, words=None).code == 4
    for words in ("", "  ", "y"):
        assert session(project, words=words).code == 4
    floor = session(project, "floor.merge")
    assert floor.code == 1 and floor.owner_said is None
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    refused = session(project)
    assert refused.code == 4 and "unattended" in refused.reason


def test_session_record_line_and_cap(project, monkeypatch):
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    no_approvals(project)

    def record():
        return approvals.record(resolved_of(project), "console.sitemap.submit", PAGE, "ok",
                                approval_id=None, run_date=None, note="sent",
                                at=f"{TODAY}T10:00:00Z", owner_said="yes please")

    entry = record()
    assert entry["approval"] == "session"
    assert entry["note"] == 'sent; owner said: "yes please"'
    with pytest.raises(approvals.ApprovalRefused) as caught:
        record()  # the built-in repeat window still holds
    assert caught.value.code == 1


@pytest.mark.parametrize("command", [
    ("console", "do", "console.sitemap.submit", "--target", PAGE, "--log-refusal"),
    ("console", "record", "console.sitemap.submit", "--target", PAGE, "--result", "ok",
     "--log-refusal"),
    ("indexnow", "ping", "--url", PAGE),
    ("approvals", "record", "console.sitemap.submit", "--target", PAGE, "--result", "ok"),
    ("panel", "ingest", "--file", "answer.json"),
    ("panel", "run"),
], ids=lambda c: "-".join(c[:2]))
def test_an_external_action_takes_only_the_real_date(project, monkeypatch, capsys, command):
    monkeypatch.delenv("CREO_SEO_TEST_CLOCK")
    before = ledger_of(project).read_bytes()
    now = datetime.now(timezone.utc).date()

    def run(day):
        code = cli.main(["--cwd", str(project), *command, "--today", day.isoformat()])
        return code, capsys.readouterr().err

    for day in (date(2001, 1, 1), now + timedelta(days=1), now - timedelta(days=2)):
        code, err = run(day)
        assert code == 2 and "the date of an external action is the real date" in err
        assert ledger_of(project).read_bytes() == before
    _, err = run(now - timedelta(days=1))
    assert "real date" not in err


@pytest.mark.parametrize("command", [
    ("console", "preview", "console.sitemap.submit", "--target", PAGE),
    ("console", "actions"),
    ("approvals", "check", "console.sitemap.submit", "--target", PAGE),
    ("approvals", "list"),
], ids=lambda c: "-".join(c[:2]))
def test_read_only_commands_take_any_date(project, monkeypatch, capsys, command):
    monkeypatch.delenv("CREO_SEO_TEST_CLOCK")
    cli.main(["--cwd", str(project), *command, "--today", "2001-01-01"])
    assert "real date" not in capsys.readouterr().err


# -- the repeat window of indexing requests -----------------------------------

INDEXING = "console.request_indexing"


def set_repeat_days(project, days):
    contract = resolved_of(project).contract.path
    text = contract.read_text()
    assert "[policy]\n" in text
    contract.write_text(text.replace("[policy]\n",
                                     f"[policy]\nrequest_indexing_repeat_days = {days}\n"))


def after(days):
    return (date.fromisoformat(TODAY) + timedelta(days=days)).isoformat()


def test_repeat_window_is_30_days_without_the_key(project):
    approve(project, INDEXING)
    assert resolved_of(project).effective["policy"]["request_indexing_repeat_days"] == 30
    log(project, INDEXING)
    refused = decide(project, INDEXING, today=after(29))
    assert refused.reason == (f"already requested for this target on {TODAY}; allowed again on "
                              f"{after(30)} (once per 30 day(s))")
    assert (refused.last_done, refused.allowed_again) == (TODAY, after(30))
    allowed = decide(project, INDEXING, today=after(30))
    assert allowed.allowed and (allowed.last_done, allowed.allowed_again) == (TODAY, after(30))


def test_repeat_window_raised_to_90_days(project):
    approve(project, INDEXING)
    set_repeat_days(project, 90)
    log(project, INDEXING)
    refused = decide(project, INDEXING, today=after(60))
    assert refused.code == 1 and f"allowed again on {after(90)} (once per 90" in refused.reason
    with pytest.raises(approvals.ApprovalRefused):
        log(project, INDEXING, today=after(60))
    assert decide(project, INDEXING, today=after(91)).allowed


def test_a_shorter_repeat_window_is_a_contract_error(project, capsys):
    set_repeat_days(project, 29)
    code = cli.main(["--cwd", str(project), "approvals", "check", INDEXING, "--target", PAGE])
    assert code == 2
    assert "request_indexing_repeat_days" in capsys.readouterr().err


def test_a_2_0_contract_keeps_the_30_day_window(project):
    contract = resolved_of(project).contract.path
    assert "request_indexing_repeat_days" not in contract.read_text()
    resolved = resolved_of(project)
    assert resolved.effective["policy"]["request_indexing_repeat_days"] == 30


def test_check_prints_the_window_and_the_last_request(project, capsys):
    approve(project, INDEXING)
    base = ["--cwd", str(project), "approvals", "check", INDEXING, "--target", PAGE]
    assert cli.main([*base, "--today", TODAY]) == 0
    out = capsys.readouterr().out
    assert "repeat window: once per target per 30 day(s)" in out and "last requested" not in out
    log(project, INDEXING)
    assert cli.main([*base, "--today", after(1)]) == 1
    assert f"last requested on {TODAY}, allowed again on {after(30)}" in capsys.readouterr().out
    assert cli.main([*base, "--today", after(31)]) == 0
    assert f"last requested on {TODAY}, the window ended on {after(30)}" in capsys.readouterr().out
    assert cli.main(["--json", *base, "--today", after(31)]) == 0
    data = json.loads(capsys.readouterr().out)
    assert (data["last_done"], data["allowed_again"]) == (TODAY, after(30))


# -- ledger check-import ------------------------------------------------------

def check_import(path, capsys):
    code = cli.main(["--json", "ledger", "check-import", "--file", str(path)])
    return code, json.loads(capsys.readouterr().out)


def test_check_import_reads_and_writes_nothing(tmp_path, capsys):
    line = {"at": f"{TODAY}T09:00:00Z", "action": INDEXING, "target": PAGE, "result": "ok"}
    path = tmp_path / "converted.jsonl"
    path.write_text(json.dumps(line) + "\n")
    before = path.read_bytes()
    code, data = check_import(path, capsys)
    assert (code, data["ok"], data["lines"]) == (0, True, 1)
    assert path.read_bytes() == before and list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("change, word", [
    ({"result": None}, "result"), ({"action": "request_indexing"}, "counts towards no cap"),
    ({"target": "/guides/new-page/"}, "not a full URL")])
def test_check_import_reports_unusable_lines(tmp_path, capsys, change, word):
    line = {"at": f"{TODAY}T09:00:00Z", "action": INDEXING, "target": PAGE, "result": "ok",
            **change}
    path = tmp_path / "converted.jsonl"
    path.write_text(json.dumps(line) + "\n")
    code, data = check_import(path, capsys)
    assert code == 1 and word in " ".join(data["problems"])


def test_check_import_never_passes_a_missing_or_empty_file(tmp_path, capsys):
    assert check_import(tmp_path / "absent.jsonl", capsys)[0] == 2
    (tmp_path / "empty.jsonl").write_text("")
    assert check_import(tmp_path / "empty.jsonl", capsys)[0] == 1
