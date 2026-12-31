#!/usr/bin/env python3
"""PreToolUse guard for connector (MCP) calls. Standard library only.

Rules: in a directory without .creo/seo.toml or .creo/pointer.toml it does
nothing. Read calls get no decision. A call on the engine floor is denied. A
grantable console write without a valid approval record asks the owner; with
one it gets no decision (the engine scripts still check caps). Any other write
on a console-type server asks. An internal error never blocks a session: the
script exits 0 with no output. Tool names and inputs are data only.
"""

import json
import os
import re
import sys
from datetime import date, datetime, timezone

PATTERNS = os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir,
                        "reference", "patterns.json")


def find_project(cwd):
    """The contract file of exactly this directory, or None. No parent search."""
    direct = os.path.join(cwd, ".creo", "seo.toml")
    if os.path.isfile(direct):
        return direct
    pointer = os.path.join(cwd, ".creo", "pointer.toml")
    return pointer if os.path.isfile(pointer) else None


def words(text):
    """Lower-case words of a tool or server name, camelCase split."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text))
    return [w.lower() for w in re.split(r"[^A-Za-z0-9]+", text) if w]


def split_name(tool_name):
    """("server", "tool") of mcp__server__tool."""
    body = tool_name[len("mcp__"):]
    server, _, tool = body.rpartition("__")
    return server, tool


def classify(tool_name, tool_input, patterns):
    """("none" | "floor" | "grantable" | "unknown", floor id or action name)."""
    server, tool = split_name(tool_name)
    compact = "".join(words(server)) + " " + "".join(words(tool))
    if not any(c in compact for c in patterns["context"]):
        return market_write(words(tool), compact, patterns)
    names = words(tool)
    extra = []
    if isinstance(tool_input, dict):
        for key in patterns["input_action_keys"]:
            if isinstance(tool_input.get(key), str):
                extra += words(tool_input[key])
    all_words = set(names) | set(extra)
    verbs = all_words & set(patterns["write_verbs"])
    reads = all_words & set(patterns["read_verbs"])
    if "validate" in all_words and "fix" in all_words:
        verbs.add("validate")
    # A leading read verb names a read ("get_removal_requests") unless the name also
    # holds a write verb ("check_and_submit_url"): that one asks.
    leading_read = bool(names) and names[0] in patterns["read_verbs"]
    if leading_read and set(names) & set(patterns["write_verbs"]):
        return "unknown", None
    # "manage" with a read operation in the input is a read.
    if verbs == {"manage"} and reads:
        return "none", None
    if leading_read and not set(extra) & set(patterns["write_verbs"]):
        return "none", None
    if not verbs:
        return "none", None
    return classify_write(all_words, verbs, compact, patterns)


def market_write(names, compact, patterns):
    """A write to a market data service: create a project, track searches, set
    competitors, start a crawl. A call whose name starts with a read verb is a read."""
    if not names or names[0] in patterns["read_verbs"]:
        return "none", None
    found = set(names)
    gone = patterns["market_delete"]
    if found & set(gone["verbs"]) and found & set(gone["nouns"]) \
            and any(c in compact for c in patterns["market_context"]):
        return "floor", "floor.market_delete"
    for rule in patterns["market"]:
        if found & set(rule["verbs"]) and found & set(rule["nouns"]) and (
                not rule["context"] or any(c in compact for c in rule["context"])):
            return "grantable", rule["action"]
    return "none", None


def classify_write(all_words, verbs, compact, patterns):
    def has(key):
        return bool(all_words & set(patterns[key]))

    sitemap = has("sitemap_words") or "sitemap" in compact.split(" ")[1]
    if has("removal_nouns"):
        return "floor", "floor.url_removal"
    if has("access_nouns"):
        return "floor", "floor.property_or_user_change"
    if any(set(pair) <= all_words for pair in patterns["crawl_setting_words"]):
        return "floor", "floor.crawl_rate"
    if has("move_words"):
        return "floor", "floor.property_or_user_change"
    if sitemap:
        if verbs & set(patterns["delete_verbs"]):
            return "grantable", "console.sitemap.delete_stale"
        if verbs & {"submit", "resubmit", "add", "create", "update", "upload", "manage", "send"}:
            return ("unknown", None) if verbs == {"manage"} else ("grantable",
                                                                  "console.sitemap.submit")
        return "unknown", None
    if verbs & set(patterns["delete_verbs"]) and has("url_nouns"):
        return "floor", "floor.url_removal"
    if has("property_nouns") and verbs & set(patterns["property_verbs"]):
        return "floor", "floor.property_or_user_change"
    action = action_of(all_words, verbs, compact)
    return ("grantable", action) if action else ("unknown", None)


def action_of(all_words, verbs, compact):
    """The vocabulary action a write stands for, or None."""
    sending = verbs & {"submit", "resubmit", "send", "ping", "notify", "add", "push", "request"}
    if "indexnow" in compact and sending:
        return "indexnow.ping"
    if "validate" in verbs:
        return "console.validate_fix"
    if all_words & {"recheck", "rescan", "recommendation"}:
        return "console.bing.recheck"
    if verbs & {"request", "submit"} and all_words & {"indexing", "index"}:
        return "console.request_indexing"
    if "submit" in verbs and all_words & {"url", "urls"}:
        return "console.bing.submit_url"
    return None


def project_file(contract, role):
    """(absolute path of a [paths] role) or None."""
    import tomllib

    path = contract
    if os.path.basename(path) == "pointer.toml":
        with open(path, "rb") as handle:
            target = tomllib.load(handle)["contract"]
        cwd = os.path.dirname(os.path.dirname(path))
        path = os.path.normpath(os.path.join(cwd, target))
    with open(path, "rb") as handle:
        value = tomllib.load(handle).get("paths", {}).get(role)
    if not isinstance(value, str):
        return None
    root = os.path.dirname(path)
    if os.path.basename(root) == ".creo":
        root = os.path.dirname(root)
    return os.path.join(root, value)


def approval_for(contract, action, today):
    """True when the approvals file holds a record for the action that counts today."""
    try:
        import tomllib

        with open(project_file(contract, "approvals"), "rb") as handle:
            records = tomllib.load(handle).get("approval", [])
        superseded = set()
        for record in records:
            if str(record.get("date", "")) <= today:
                superseded.update(record.get("supersedes") or [])
        return any(
            record.get("action") == action
            and record.get("id") not in superseded
            and str(record.get("date", "9999")) <= today
            and str(record.get("expires", "9999-12-31")) >= today
            for record in records)
    except Exception:  # an unreadable file is not an approval
        return False


def decide(data, today):
    """(decision, reason) or None for no decision."""
    tool_name = data.get("tool_name")
    cwd = data.get("cwd")
    if not isinstance(tool_name, str) or not tool_name.startswith("mcp__") or not cwd:
        return None
    contract = find_project(cwd)
    if contract is None:
        return None
    with open(PATTERNS, encoding="utf-8") as handle:
        patterns = json.load(handle)
    kind, name = classify(tool_name, data.get("tool_input"), patterns)
    if kind == "none":
        return None
    if kind == "floor":
        return "deny", (f"{patterns['floor'][name]} No approval can grant it; the owner does "
                        "this step personally.")
    if kind == "unknown":
        return "ask", ("This looks like a write to a search console or indexing service that "
                       "no approval covers. Check the exact call before allowing it.")
    approved = approval_for(contract, name, today)
    if name == "console.sitemap.delete_stale":
        sentence = patterns["floor"]["floor.sitemap_delete_live"]
        if not approved:
            return "deny", (f"{sentence} Removing a stale entry needs an approval for {name}.")
        return "ask", (f"{sentence} This hook cannot see whether the sitemap is live: allow only "
                       "if it answers 404 and is absent from the sitemap index.")
    if approved:
        return None
    return "ask", f"No valid approval for {name} in the project's approvals file."


def main():
    try:
        data = json.load(sys.stdin)
        found = decide(data, datetime.now(timezone.utc).date().isoformat())
        if found:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": found[0],
                "permissionDecisionReason": "creo-seo-guard: " + found[1]}}))
    except Exception:  # the guard never breaks a session
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
