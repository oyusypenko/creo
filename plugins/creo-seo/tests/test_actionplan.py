"""The action plan: ledger, transitions, propose, batches, render, commands, doctor, board."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest

from conftest import run_cli
from creo_seo import actionplan, approvals, contract as contract_module, doctor, ledgers, portfolio
from creo_seo import runstore
from creo_seo.resolver import resolve

TODAY = "2027-01-04"


@pytest.fixture
def root(copy_fixture, monkeypatch, tmp_path):
    monkeypatch.setenv("CREO_SEO_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CREO_SEO_UNATTENDED", raising=False)
    return copy_fixture("programmatic-recovery")


def edit_contract(root, old, new):
    path = root / ".creo" / "seo.toml"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def finding(ident, kind="code", catalog="IDX-02", level="fail", family="parts", **extra):
    return {"id": ident, "step": "families", "kind": kind, "catalog_id": catalog,
            "level": level, "family": family, "state": "measured",
            "evidence": "https://www.example.com/parts/a/", "message": f"message {ident}", **extra}


def register(resolved, findings, run_date=TODAY):
    runstore.save_json(resolved.contract, run_date, "lists/findings.json",
                       {"run_date": run_date, "findings": findings})


def add(resolved, **fields):
    fields.setdefault("kind", "code")
    fields.setdefault("title", "an item")
    return actionplan.add(resolved, today=TODAY, **fields)["id"]


def test_new_contract_keys_and_defaults(root, copy_fixture):
    resolved = resolve(cwd=root)
    contract = resolved.contract
    assert contract.role_path("action_plan") == root / "docs/seo/ACTION-PLAN.md"
    assert contract.source("edge_config")["access"] == "export"
    assert contract.policy("fixes_per_batch") == 10 and contract.policy("fix_scope") == "family"
    assert contract.policy("fix_settle_days") == 14
    assert resolved.effective["cadence"] == {"daily": True, "weekly_day": "mon",
                                             "panel_days": 28, "baseline_days": 90,
                                             "audit_days": 90}
    old = resolve(cwd=copy_fixture("prelaunch"))
    assert old.contract.role_path("action_plan") is None
    assert old.contract.cadence("weekly_day") == "mon"
    assert "floor.edge_config_write" in approvals.FLOOR
    code, out, _ = run_cli(["--json", "resolve"], cwd=root)
    assert code == 0 and json.loads(out)["effective"]["cadence"]["panel_days"] == 28


def test_fix_policy_only_tightens(root):
    edit_contract(root, "[policy]\n",
                  '[policy]\nfixes_per_batch = 50\nfix_settle_days = 3\nfix_scope = "site"\n')
    resolved = resolve(cwd=root)
    assert resolved.contract.policy("fixes_per_batch") == 10
    assert resolved.contract.policy("fix_settle_days") == 14
    assert resolved.contract.policy("fix_scope") == "site"
    assert len(resolved.clamped) == 2


def test_bad_cadence_is_refused(root):
    edit_contract(root, 'weekly_day = "mon"', 'weekly_day = "monday"')
    with pytest.raises(contract_module.ContractError, match="weekly_day"):
        resolve(cwd=root)


def test_empty_plan_is_operating(root, copy_fixture):
    for directory in (root, copy_fixture("prelaunch")):
        contract = resolve(cwd=directory).contract
        assert actionplan.items(contract) == {} and actionplan.phase(contract) == "operating"
        assert actionplan.open_items(contract) == []


def test_lifecycle_and_phase(root):
    resolved = resolve(cwd=root)
    contract = resolved.contract
    ident = add(resolved, family="parts")
    assert ident == "AP-1" and actionplan.phase(contract) == "operating"  # only proposed
    actionplan.accept(resolved, [ident], today=TODAY, owner_said="yes, do it")
    assert actionplan.phase(contract) == "preparing"
    assert "yes, do it" in actionplan.items(contract)[ident]["note"]
    assert [i["id"] for i in actionplan.open_items(contract, "parts")] == [ident]
    assert actionplan.open_items(contract, "guides") == []
    for state in ("in_progress", "shipped"):
        actionplan.set_state(resolved, [ident], state, today=TODAY, change_id="C-1")
    with pytest.raises(actionplan.ActionPlanError, match="needs a reason"):
        actionplan.set_state(resolved, [ident], "failed", today=TODAY)
    actionplan.set_state(resolved, [ident], "failed", today=TODAY, reason="check still fails")
    with pytest.raises(actionplan.ActionPlanError, match="owner's words"):
        actionplan.set_state(resolved, [ident], "accepted", today=TODAY)
    actionplan.accept(resolved, [ident], today=TODAY, owner_said="retry it")
    assert actionplan.items(contract)[ident]["change_id"] is None
    for state in ("in_progress", "shipped", "verified"):
        actionplan.set_state(resolved, [ident], state, today=TODAY)
    assert actionplan.phase(contract) == "operating"
    with pytest.raises(actionplan.ActionPlanError, match="final"):
        actionplan.set_state(resolved, [ident], "accepted", today=TODAY, note="again")
    state = actionplan.progress(contract)
    assert state["verified"] == state["accepted"] == 1
    assert state["by_kind"]["code"] == {"total": 1, "verified": 1}
    path = ledgers.path(contract, "action-items")
    assert len(ledgers.read_all(path)) == 9 and ledgers.check_lines(path, "action-items") == []


def test_a_refused_move_writes_nothing(root):
    resolved = resolve(cwd=root)
    first, second = add(resolved), add(resolved)
    actionplan.accept(resolved, [first], today=TODAY, owner_said="yes please")
    path = ledgers.path(resolved.contract, "action-items")
    before = path.read_bytes()
    with pytest.raises(actionplan.ActionPlanError, match="AP-2"):
        actionplan.set_state(resolved, [first, second], "in_progress", today=TODAY)
    with pytest.raises(actionplan.ActionPlanError, match="ships as a fix"):
        actionplan.set_state(resolved, [first], "verified", today=TODAY, note="looked")
    with pytest.raises(actionplan.ActionPlanError, match="no action item"):
        actionplan.set_state(resolved, ["AP-9"], "dropped", today=TODAY, reason="x")
    assert path.read_bytes() == before


def test_owner_items_stay_with_the_owner(root, monkeypatch):
    resolved = resolve(cwd=root)
    edge = add(resolved, kind="edge", title="allow the search crawler")
    console = add(resolved, kind="console", title="Verify the property in the console")
    sitemap = add(resolved, kind="console", title="Submit the sitemap")
    current = actionplan.items(resolved.contract)
    assert current[edge]["owner_action"] and current[console]["owner_action"]
    assert not current[sitemap]["owner_action"]
    actionplan.accept(resolved, None, today=TODAY, owner_said="accept all")
    with pytest.raises(actionplan.ActionPlanError, match="only the owner"):
        actionplan.set_state(resolved, [edge], "in_progress", today=TODAY)
    with pytest.raises(actionplan.ActionPlanError, match="note saying"):
        actionplan.set_state(resolved, [edge], "verified", today=TODAY)
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    with pytest.raises(actionplan.ActionPlanError, match="unattended"):
        actionplan.set_state(resolved, [edge], "verified", today=TODAY, note="saw it")
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    actionplan.set_state(resolved, [edge], "verified", today=TODAY, note="rule seen in dashboard")


def test_accept_refused_unattended(root, monkeypatch):
    resolved = resolve(cwd=root)
    ident = add(resolved)
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    code, _, err = run_cli(["actionplan", "accept", ident, "--owner-said", "yes", "--today", TODAY],
                           cwd=root, env={"CREO_SEO_UNATTENDED": "1"})
    assert code == 1 and "unattended" in err
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    runstore.save_json(resolved.contract, TODAY, "plan.json", {"unattended": True})
    with pytest.raises(actionplan.ActionPlanError, match="unattended"):
        actionplan.accept(resolved, [ident], today=TODAY, owner_said="yes please")
    assert actionplan.items(resolved.contract)[ident]["state"] == "proposed"


def test_propose_groups_and_is_idempotent(root):
    resolved = resolve(cwd=root)
    register(resolved, [
        finding("a"), finding("b"), finding("c", family="guides"),
        finding("d", kind="edge", catalog=None, level="warn", check="edge-bots"),
        finding("e", level="info"), finding("f", state="not_read", catalog="IDX-03")])
    result = actionplan.propose(resolved, today=TODAY)
    added = result["added"]
    assert result["run_date"] == TODAY and len(added) == 3
    parts = next(i for i in added if i["family"] == "parts" and i["kind"] == "code")
    assert parts["findings"] == ["a", "b"] and parts["catalog_ids"] == ["IDX-02"]
    assert "audit run --checks IDX-02 --family parts" in parts["verify"] and parts["effect"] == ""
    assert next(i for i in added if i["kind"] == "edge")["owner_action"]
    register(resolved, [finding("a"), finding("g")], run_date="2027-04-04")
    again = actionplan.propose(resolved, today="2027-04-04")
    assert again["added"] == [] and again["updated"] == [parts["id"]]
    assert actionplan.items(resolved.contract)[parts["id"]]["findings"] == ["a", "b", "g"]
    actionplan.set_state(resolved, [parts["id"]], "dropped", today=TODAY, reason="not wanted")
    assert actionplan.propose(resolved, today="2027-04-04")["added"] == []  # answered already
    register(resolved, [finding("a"), finding("h")], run_date="2027-04-04")
    fresh = actionplan.propose(resolved, today="2027-04-04")["added"]
    assert [i["findings"] for i in fresh] == [["h"]]


def test_advice_decides_nothing_and_accept_all_respects_it(root):
    resolved = resolve(cwd=root)
    for name in ("one", "two", "three"):
        add(resolved, title=name)
    code, _, err = run_cli(["actionplan", "set", "AP-2", "--recommend", "drop"], cwd=root)
    assert code == 2 and "--because" in err
    for item, advice in (("AP-2", "drop"), ("AP-3", "later")):
        code, _, _ = run_cli(["actionplan", "set", item, "--recommend", advice, "--because",
                              "a false alarm"], cwd=root)
        assert code == 0
    assert actionplan.items(resolved.contract)["AP-2"]["state"] == "proposed"
    done = actionplan.accept(resolved, None, today=TODAY, owner_said="yes, do them")
    assert [i["id"] for i in done] == ["AP-1"]
    assert actionplan.accept(resolved, ["AP-3"], today=TODAY, owner_said="AP-3 too")
    with pytest.raises(actionplan.ActionPlanError, match="proposed items"):
        actionplan.recommend(resolved, "AP-1", "drop", "no", today=TODAY)


def test_a_long_title_is_cut_between_words():
    assert actionplan.shorten("one two  three", 20) == "one two three"
    assert actionplan.shorten("one two three four", 12) == "one two..."


def test_findings_added_by_reading_stay_apart(root):
    resolved = resolve(cwd=root)
    read = {"catalog": None, "kind": "code", "check": "codebase",
            "source": "lists/findings-added.json"}
    scripted = {"catalog": None, "kind": "code", "check": "audit.titles", "source": "checks/audit"}
    register(resolved, [finding("codebase:1", **read), finding("codebase:2", **read),
                        finding("t:1", **scripted), finding("t:2", **scripted)])
    titles = [i["title"] for i in actionplan.propose(resolved, today=TODAY)["added"]]
    assert titles == ["message t:1 (+1 more)", "message codebase:1", "message codebase:2"]


def test_propose_without_a_register_exits_3(root):
    code, _, err = run_cli(["actionplan", "propose"], cwd=root)
    assert code == 3 and "findings register" in err


def test_next_batch(root):
    resolved = resolve(cwd=root)
    contract = resolved.contract
    later = add(resolved, family="parts", batch=2)
    loose = add(resolved, family="parts", order=1)
    guides = add(resolved, family="guides", batch=1, order=2)
    parts = [add(resolved, family="parts", batch=1, order=n) for n in range(3, 15)]
    owner = add(resolved, kind="decision", title="choose", batch=1, order=1)
    actionplan.accept(resolved, None, today=TODAY, owner_said="all of them")
    result = actionplan.next_batch(contract)
    assert result["batch"] == 1 and result["family"] == "guides"
    assert [i["id"] for i in result["items"]] == [guides]
    assert [i["id"] for i in result["waiting_for_owner"]] == [owner]
    actionplan.set_state(resolved, [guides], "in_progress", today=TODAY)
    result = actionplan.next_batch(contract)
    assert [i["id"] for i in result["items"]] == parts[:10]
    contract.effective_policy["fix_scope"] = "site"
    contract.effective_policy["fixes_per_batch"] = 2
    assert [i["id"] for i in actionplan.next_batch(contract)["items"]] == parts[:2]
    actionplan.set_state(resolved, [later, *parts], "dropped", today=TODAY, reason="x")
    assert [i["id"] for i in actionplan.next_batch(contract)["items"]] == [loose]


def test_render(root):
    resolved = resolve(cwd=root)
    contract = resolved.contract
    path = contract.role_path("action_plan")
    path.write_text(path.read_text(encoding="utf-8") + "\nkeep me | exactly\n", encoding="utf-8")
    head = path.read_text(encoding="utf-8").split(actionplan.START)[0]
    ident = add(resolved, family="parts", title="a | pipe " + actionplan.END, evidence="x\ny")
    dropped = add(resolved, title="old idea")
    actionplan.set_state(resolved, [dropped], "dropped", today=TODAY, reason="superseded")
    assert actionplan.render(contract) == (path, True)
    text = path.read_text(encoding="utf-8")
    assert text.startswith(head) and text.endswith("\n## Owner notes\n\nkeep me | exactly\n")
    assert text.count(actionplan.END + "\n") == 1
    assert f"| - | {ident} | a \\| pipe &lt;!--" in text and "Reason: superseded" in text
    assert "### Waiting for the owner" in text
    assert actionplan.render(contract) == (path, False)


def test_render_without_markers_missing_file_and_missing_role(root, copy_fixture):
    resolved = resolve(cwd=root)
    path = resolved.contract.role_path("action_plan")
    path.write_bytes(b"# Mine\r\ntext")
    actionplan.render(resolved.contract)
    assert path.read_bytes().startswith(b"# Mine\r\ntext\r\n\r\n" + actionplan.START.encode())
    path.unlink()
    actionplan.render(resolved.contract)
    assert "## Owner notes" in path.read_text(encoding="utf-8")
    path.write_text(actionplan.START + "\nunfinished\n", encoding="utf-8")
    with pytest.raises(actionplan.ActionPlanError, match="markers"):
        actionplan.render(resolved.contract)
    code, _, err = run_cli(["actionplan", "render"], cwd=copy_fixture("prelaunch"))
    assert code == 3 and "action_plan" in err


def test_commands(root):
    def cli(*args):
        code, out, err = run_cli(["--json", "actionplan", *args, "--today", TODAY], cwd=root)
        return code, json.loads(out) if out else None, err

    code, item, _ = cli("add", "--kind", "content", "--title", "rewrite", "--family", "guides",
                        "--catalog", "CNT-01", "--finding", "f1")
    assert code == 0 and item["id"] == "AP-1" and item["state"] == "proposed"
    code, _, err = cli("set", "AP-1", "--state", "accepted")
    assert code == 4 and "owner's words" in err
    code, data, _ = cli("accept", "--all", "--owner-said", "go ahead")
    assert code == 0 and [i["id"] for i in data["accepted"]] == ["AP-1"]
    code, item, _ = cli("set", "AP-1", "--effect", "more clicks", "--batch", "1", "--order", "2")
    assert item["effect"] == "more clicks" and item["batch"] == 1 and item["state"] == "accepted"
    assert cli("list", "--state", "accepted", "--batch", "1")[1]["items"][0]["id"] == "AP-1"
    assert cli("list", "--kind", "code")[1]["items"] == []
    assert cli("next")[1]["items"][0]["id"] == "AP-1"
    assert cli("status")[1]["phase"] == "preparing"
    assert cli("set", "AP-1", "--state", "shipped")[0] == 1
    assert cli("set", "AP-9", "--title", "x")[0] == 2
    assert cli("accept", "--owner-said", "yes")[0] == 2
    code, data, _ = cli("render")
    assert code == 0 and data["changed"]
    code, out, _ = run_cli(["ledger", "show", "action-items", "--current"], cwd=root)
    assert code == 0 and json.loads(out)["id"] == "AP-1"


def test_doctor(root, copy_fixture):
    def plans(directory):
        return {c.id: c for c in doctor.run(resolve(cwd=directory)) if c.id.startswith("plans.")}

    assert plans(root)["plans.phase"].status == "ok"
    assert set(plans(copy_fixture("prelaunch"))) == {"plans.phase"}
    resolved = resolve(cwd=root)
    add(resolved)
    assert plans(root)["plans.render"].status == "warn"
    actionplan.render(resolved.contract)
    assert "plans.render" not in plans(root)
    resolved.contract.role_path("action_plan").unlink()
    assert plans(root)["plans.file"].status == "warn"
    with ledgers.path(resolved.contract, "action-items").open("a") as handle:
        handle.write('{"id": "AP-2"}\n')
    assert plans(root)["plans.ledger"].status == "fail"


def test_board_column(root, copy_fixture):
    resolved = resolve(cwd=root)
    add(resolved)
    actionplan.accept(resolved, None, today=TODAY, owner_said="yes please")
    portfolio.add(str(root), "parts", root)
    portfolio.add(str(copy_fixture("prelaunch")), "early", root)
    board = portfolio.build(date(2027, 1, 4))
    assert [p["plan"] for p in board["products"]] == ["preparing 0/1", "operating 0/0"]
    text = portfolio.render(board)
    assert "Phase (verified/accepted)" in text and "preparing 0/1" in text


@pytest.mark.parametrize("name", ["plan.json", "daily.json", "baseline.json"])
def test_any_unattended_state_file_refuses_owner_said(root, name):
    resolved = resolve(cwd=root)
    ident = add(resolved)
    runstore.save_json(resolved.contract, TODAY, name, {"unattended": False})
    assert not runstore.unattended(resolved.contract, TODAY)
    runstore.save_json(resolved.contract, TODAY, name, {"unattended": True})
    assert runstore.unattended(resolved.contract, TODAY)
    with pytest.raises(actionplan.ActionPlanError, match="unattended"):
        actionplan.accept(resolved, [ident], today=TODAY, owner_said="yes please")


@pytest.mark.parametrize("group", ["daily", "baseline"])
def test_a_run_started_unattended_refuses_owner_said(root, group):
    ident = add(resolve(cwd=root))
    code, out, err = run_cli([group, "start", "--unattended", "--today", TODAY], cwd=root)
    assert code == 0, out + err
    code, out, err = run_cli(["actionplan", "accept", ident, "--owner-said", "yes please",
                              "--today", TODAY], cwd=root)
    assert code == 1 and "unattended" in out + err
    (root / "docs/seo/approvals.toml").write_text("")   # no standing approval
    decision = approvals.decide_with_session(
        resolve(cwd=root), "console.sitemap.submit", "https://www.example.com/sitemap.xml",
        today=TODAY, owner_said="yes please")
    assert decision.code == 4 and "unattended" in decision.reason


@pytest.mark.parametrize("name", ["plan.json", "daily.json", "baseline.json"])
def test_the_unattended_mark_expires(root, name, monkeypatch):
    resolved = resolve(cwd=root)
    ident = add(resolved)
    now = datetime.now(timezone.utc)

    def marked(hours=None):
        state = {"unattended": True}
        if hours is not None:
            state["unattended_at"] = (now - timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%SZ")
        runstore.save_json(resolved.contract, TODAY, name, state)
        return runstore.unattended(resolved.contract, TODAY, now=now)

    assert marked(5) and marked()  # inside the window; a 2.0 file without a time
    assert not marked(7)
    monkeypatch.setenv("CREO_SEO_UNATTENDED", "1")
    assert runstore.unattended(resolved.contract, TODAY, now=now)
    monkeypatch.delenv("CREO_SEO_UNATTENDED")
    actionplan.accept(resolved, [ident], today=TODAY, owner_said="yes please")
    assert actionplan.items(resolved.contract)[ident]["state"] == "accepted"


@pytest.mark.parametrize("group, name", [("weekly", "plan.json"), ("daily", "daily.json"),
                                         ("baseline", "baseline.json")])
def test_start_stamps_the_mark_and_an_interactive_start_keeps_it(root, group, name):
    contract = resolve(cwd=root).contract

    def start(*flags):
        code, out, err = run_cli([group, "start", *flags, "--today", TODAY], cwd=root)
        assert code == 0, out + err
        return runstore.load_json(contract, TODAY, name)

    old = "2000-01-01T00:00:00Z"
    stamped = start("--unattended")
    assert stamped["unattended_at"] > old
    runstore.save_json(contract, TODAY, name, {**stamped, "unattended_at": old})
    assert start()["unattended_at"] == old and not runstore.unattended(contract, TODAY)
    assert start("--unattended")["unattended_at"] > old


def test_owner_action_can_be_set_and_cleared_before_work_starts(root):
    resolved = resolve(cwd=root)
    code, edge = add(resolved), add(resolved, kind="edge")

    def run(ident, flag):
        return run_cli(["actionplan", "set", ident, flag, "--today", TODAY], cwd=root)

    assert run(code, "--owner-action")[0] == 0
    assert actionplan.items(resolved.contract)[code]["owner_action"]
    assert run(code, "--no-owner-action")[0] == 0
    assert not actionplan.items(resolved.contract)[code]["owner_action"]
    status, _, err = run(edge, "--no-owner-action")
    assert status == 1 and "every edge item is an owner action" in err
    actionplan.accept(resolved, [code], today=TODAY, owner_said="yes please")
    actionplan.set_state(resolved, [code], "in_progress", today=TODAY)
    status, _, err = run(code, "--owner-action")
    assert status == 1 and "in_progress" in err


def test_set_never_accepts_a_proposed_or_failed_item(root):
    resolved = resolve(cwd=root)
    ident = add(resolved)

    def refused():
        status, _, err = run_cli(["actionplan", "set", ident, "--state", "accepted", "--note",
                                  "yes", "--today", TODAY], cwd=root)
        assert status == 4 and "needs the owner's words" in err

    refused()
    assert actionplan.items(resolved.contract)[ident]["state"] == "proposed"
    actionplan.accept(resolved, [ident], today=TODAY, owner_said="yes please")
    for state in ("in_progress", "failed"):
        actionplan.set_state(resolved, [ident], state, today=TODAY, reason="broken")
    refused()
    assert actionplan.items(resolved.contract)[ident]["state"] == "failed"


def test_propose_makes_one_item_for_one_problem_seen_twice(root):
    resolved = resolve(cwd=root)
    same = {"catalog": None, "level": "warn", "family": None}
    register(resolved, [
        finding("a", check="site-verify", **same) | {"message": "1 URLs match no family pattern"},
        finding("b", check="sitemaps", **same) | {"message": "2 URLs match no family pattern"}])
    added = actionplan.propose(resolved, today=TODAY)["added"]
    assert [i["findings"] for i in added] == [["a", "b"]]
    assert actionplan.propose(resolved, today=TODAY)["added"] == []
