"""The three classifiers agree, and the generated files match the ruleset."""

from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
from urllib.parse import urlsplit

import pytest

from conftest import run_cli
from creo_seo.stats import channels

# (referrer, utm_source, utm_medium, click_id, channel, ai_source)
AI = "ai_assistant"
CASES = [
    ("https://chatgpt.com/", "", "", "", AI, "chatgpt"),
    ("https://chat.openai.com/c/1", "", "", "", AI, "chatgpt"),
    ("", "chatgpt.com", "", "", AI, "chatgpt"),
    ("https://www.perplexity.ai/search?q=x", "", "", "", AI, "perplexity"),
    ("", "Perplexity", "", "", AI, "perplexity"),
    ("https://gemini.google.com/app", "", "", "", AI, "gemini"),
    ("", "gemini", "referral", "", AI, "gemini"),
    ("https://copilot.microsoft.com/", "", "", "", AI, "copilot"),
    ("https://copilot.cloud.microsoft/", "", "", "", AI, "copilot"),
    ("https://claude.ai/chat/1", "", "", "", AI, "claude"),
    ("", "claude", "", "", AI, "claude"),
    ("https://chat.deepseek.com/", "", "", "", AI, "other"),
    ("https://duck.ai/", "", "", "", AI, "other"),
    ("https://chat.mistral.ai/", "", "", "", AI, "other"),
    ("https://you.com/search", "", "", "", AI, "other"),
    ("", "grok", "", "", AI, "other"),
    ("https://CHATGPT.COM/", "", "", "", AI, "chatgpt"),
    ("HTTPS://WWW.Claude.AI/x", "", "", "", AI, "claude"),
    ("https://news.example.com/", "chatgpt.com", "", "", AI, "chatgpt"),
    ("https://google.com/", "perplexity", "", "", AI, "perplexity"),
    ("https://www.google.com/", "", "", "", "organic_search", None),
    ("https://google.de/search?q=a", "", "", "", "organic_search", None),
    ("https://google.co.uk/", "", "", "", "organic_search", None),
    ("https://bing.com/", "", "", "", "organic_search", None),
    ("https://duckduckgo.com/", "", "", "", "organic_search", None),
    ("https://uk.search.yahoo.com/", "", "", "", "organic_search", None),
    ("https://yandex.ru/", "", "", "", "organic_search", None),
    ("", "", "organic", "", "organic_search", None),
    ("https://blog.example.com/", "", "ORGANIC", "", "organic_search", None),
    ("https://facebook.com/", "", "", "", "organic_social", None),
    ("https://l.instagram.com/", "", "", "", "organic_social", None),
    ("https://t.co/abc", "", "", "", "organic_social", None),
    ("https://www.linkedin.com/feed", "", "", "", "organic_social", None),
    ("https://old.reddit.com/r/x", "", "", "", "organic_social", None),
    ("https://youtube.com/watch?v=1", "", "", "", "organic_social", None),
    ("https://news.ycombinator.com/item", "", "", "", "organic_social", None),
    ("https://www.google.com/", "", "cpc", "", "paid_search", None),
    ("https://bing.com/", "", "", "msclkid", "paid_search", None),
    ("", "google.com", "ppc", "", "paid_search", None),
    ("https://facebook.com/", "", "paid_social", "", "paid_social", None),
    ("", "linkedin.com", "CPC", "", "paid_social", None),
    ("", "google", "cpc", "", "paid_search", None),
    ("", "Bing", "ppc", "", "paid_search", None),
    ("", "duckduckgo", "paid_search", "", "paid_search", None),
    ("", "facebook", "cpc", "", "paid_social", None),
    ("", "linkedin", "paid_social", "", "paid_social", None),
    ("", "x", "cpm", "", "paid_social", None),
    ("", "google", "", "", "referral", None),
    ("", "mail", "cpc", "", "other_paid", None),
    ("https://news.example.com/", "", "cpm", "", "other_paid", None),
    ("", "", "", "gclid", "other_paid", None),
    ("", "partner", "retargeting", "", "other_paid", None),
    ("", "", "display-cpv", "", "other_paid", None),
    ("https://chatgpt.com/", "", "", "gclid", "other_paid", None),
    ("https://perplexity.ai/", "perplexity", "cpc", "", "other_paid", None),
    ("https://google.com/", "", "", "fbclid", "organic_search", None),
    ("", "", "email", "", "email", None),
    ("", "newsletter", "e-mail", "", "email", None),
    ("", "Email", "", "", "email", None),
    ("https://chatgpt.com/", "", "e_mail", "", "email", None),
    ("https://blog.example.com/post", "", "", "", "referral", None),
    ("https://mail.google.com/", "", "", "", "referral", None),
    ("https://maps.google.com/", "", "", "", "referral", None),
    ("https://api.chatgpt.com/", "", "", "", "referral", None),
    ("https://sub.facebook.com/", "", "", "", "referral", None),
    ("https://notchatgpt.com/", "", "", "", "referral", None),
    ("https://user@example.org:8443/a#b", "", "", "", "referral", None),
    ("", "partner-site", "", "", "referral", None),
    ("", "", "affiliate", "", "referral", None),
    ("", "", "", "", "direct", None),
    ("  ", " ", "", "", "direct", None),
    ("www.bing.com", "", "", "", "organic_search", None),
    ("//claude.ai/x", "", "", "", AI, "claude"),
    ("https://perplexity.ai./", "", "", "", AI, "perplexity"),
]
INTERNAL = [
    # (referrer, is_test, own referrer, channel)
    ("https://app.example.com/", False, True, "direct"),
    ("https://google.com/", True, False, "test"),
    ("https://chatgpt.com/", True, False, "test"),
    ("", True, False, "test"),
]


def _all_cases() -> list[dict]:
    rows = [{"referrer": r, "utm_source": s, "utm_medium": m, "click_id": c, "is_test": False,
             "own": False, "expected": [channel, ai]} for r, s, m, c, channel, ai in CASES]
    rows += [{"referrer": r, "utm_source": "", "utm_medium": "", "click_id": "", "is_test": test,
              "own": own, "expected": [channel, None]} for r, test, own, channel in INTERNAL]
    return rows


def _own_hosts(case: dict) -> list[str]:
    return ["app.example.com"] if case["own"] else []


def _python(case: dict) -> list:
    return list(channels.classify(
        case["referrer"], case["utm_source"], case["utm_medium"], case["click_id"],
        is_test=case["is_test"], own_hosts=tuple(_own_hosts(case))))


def _stored_host(referrer: str) -> str:
    """What a product's session table holds, parsed independently of the engine."""
    text = referrer.strip()
    return (urlsplit(text).hostname or "").rstrip(".") if "//" in text else text


def test_enough_cases_and_every_channel():
    cases = _all_cases()
    assert len(cases) >= 60
    seen = {c["expected"][0] for c in cases}
    assert seen == set(channels.channels()) - {"unknown"}
    assert {c["expected"][1] for c in cases} - {None} == set(channels.ai_source_ids())


@pytest.mark.parametrize("case", _all_cases(), ids=lambda c: f"{c['referrer']}|{c['utm_source']}|{c['utm_medium']}")
def test_python_classifier(case):
    assert _python(case) == case["expected"]


def test_sql_agrees():
    cases = _all_cases()
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE session_touch (id INTEGER, referrer_host TEXT, utm_source TEXT, "
               "utm_medium TEXT, click_id TEXT, is_test INTEGER, is_own_referrer INTEGER)")
    db.executemany("INSERT INTO session_touch VALUES (?,?,?,?,?,?,?)", [
        (i, _stored_host(c["referrer"]) or None, c["utm_source"] or None, c["utm_medium"] or None,
         c["click_id"] or None, int(c["is_test"]), int(c["own"])) for i, c in enumerate(cases)])
    got = {row[0]: [row[1], row[2]] for row in db.execute(channels.SQL_FILE.read_text())}
    for index, case in enumerate(cases):
        assert got[index] == _python(case), case


def test_javascript_agrees(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    shutil.copy(channels.JS_FILE, tmp_path / "classifier.mjs")
    (tmp_path / "run.mjs").write_text(
        'import fs from "node:fs";\nimport { classify } from "./classifier.mjs";\n'
        'const cases = JSON.parse(fs.readFileSync(0, "utf8"));\n'
        "console.log(JSON.stringify(cases.map((c) => { const r = classify(c); "
        "return [r.channel, r.ai_source]; })));\n")
    cases = _all_cases()
    done = subprocess.run([node, str(tmp_path / "run.mjs")], capture_output=True, text=True, timeout=60,
                          input=json.dumps([{**c, "own_hosts": _own_hosts(c)} for c in cases]))
    assert done.returncode == 0, done.stderr
    for case, got in zip(cases, json.loads(done.stdout), strict=True):
        assert got == _python(case), case


def test_checked_in_classifiers_are_the_generated_ones():
    assert channels.SQL_FILE.read_text(encoding="utf-8") == channels.render_sql()
    assert channels.JS_FILE.read_text(encoding="utf-8") == channels.render_js()


def test_host_lists_come_from_the_ruleset():
    rules = json.loads(channels.RULESET_FILE.read_text())
    rules["search_hosts"] = ["search.example.test"]
    assert channels.classify("https://search.example.test/", ruleset=rules)[0] == "organic_search"
    assert channels.classify("https://google.com/", ruleset=rules)[0] == "referral"


def test_untranslatable_paid_pattern_is_refused():
    rules = {**channels.load_ruleset(), "paid_medium_pattern": "^(cp[cm])$"}
    with pytest.raises(ValueError):
        channels.render_sql(rules)


def test_cli_classify():
    code, out, _ = run_cli(["--json", "stats", "classify", "--referrer", "https://claude.ai/"])
    assert code == 0 and json.loads(out)["ai_source"] == "claude"
    code, out, _ = run_cli(["stats", "classify", "--referrer", "", "--utm-source", "x",
                            "--utm-medium", "email"])
    assert code == 0 and "channel: email" in out


def test_source_names_come_from_the_host_lists():
    rules = channels.load_ruleset()
    for names, hosts in (("search_sources", "search_hosts"), ("social_sources", "social_hosts")):
        labels = {label for host in rules[hosts] for label in host.split(".")}
        assert set(rules[names]) <= labels, names
