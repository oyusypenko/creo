"""Channel classification, driven only by reference/channel-ruleset.json.

Rules (spec section 3 and the ruleset notes), first match wins:
test, paid (paid_search, paid_social, other_paid), email, ai_assistant,
organic_social, organic_search, referral, direct. No host list is written in
this file. A host is compared whole, lowercased, without a leading "www.".

``render_sql`` and ``render_js`` generate the reference classifiers so that
the three implementations cannot drift apart. Run this file directly to
rewrite them.
"""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
RULESET_FILE = PLUGIN_ROOT / "reference" / "channel-ruleset.json"
SQL_FILE = PLUGIN_ROOT / "reference" / "stats" / "classifier.sql"
JS_FILE = PLUGIN_ROOT / "reference" / "stats" / "classifier.js"
PAID_CHANNELS = ("paid_search", "paid_social", "other_paid")
_ORGANIC_MEDIUM = "organic"


@functools.lru_cache(maxsize=4)
def load_ruleset(path: Path = RULESET_FILE) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def channels(ruleset: dict | None = None) -> tuple[str, ...]:
    """The ordered channel enumeration, with ``paid`` expanded, plus the fallback."""
    ruleset = ruleset or load_ruleset()
    out: list[str] = []
    for item in ruleset["order"]:
        out.extend(PAID_CHANNELS if item["channel"] == "paid" else [item["channel"]])
    return (*out, ruleset["fallback_channel"])


def ai_source_ids(ruleset: dict | None = None) -> tuple[str, ...]:
    return tuple(source["id"] for source in (ruleset or load_ruleset())["ai_sources"])


def _clean(text: object) -> str:
    return str(text or "").strip(" ").lower()


def referrer_host(referrer: str | None) -> str:
    """The host of a referrer URL or host name, without port and leading "www."."""
    text = _clean(referrer)
    if "://" in text:
        text = text.split("://", 1)[1]
    elif text.startswith("//"):
        text = text[2:]
    text = re.split(r"[/?#]", text, maxsplit=1)[0].rsplit("@", 1)[-1]
    if text.startswith("["):
        text = text.split("]", 1)[0] + "]"
    else:
        text = text.split(":", 1)[0]
    return text.rstrip(".").removeprefix("www.")


def _ai_source(host: str, source: str, ruleset: dict) -> str | None:
    """The campaign tag is looked at first, then the referrer host."""
    for key, wanted in (("utm_sources", source), ("hosts", host)):
        if wanted:
            for entry in ruleset["ai_sources"]:
                if wanted in entry[key]:
                    return entry["id"]
    return None


def classify(referrer: str | None, utm_source: str | None = None, utm_medium: str | None = None,
             click_id: str | None = None, *, is_test: bool = False,
             own_hosts: tuple[str, ...] = (), ruleset: dict | None = None
             ) -> tuple[str, str | None]:
    """``(channel, ai_source)``; ``ai_source`` is set only for ``ai_assistant``.

    ``click_id`` is the NAME of a click-id parameter seen on the landing URL
    (for example "gclid"), never its value. ``is_test`` marks internal,
    synthetic or automated-test traffic, which only the product can know. A
    referrer on ``own_hosts`` counts as no referrer.
    """
    rules = ruleset or load_ruleset()
    if is_test:
        return "test", None
    host, source, medium = referrer_host(referrer), _clean(utm_source), _clean(utm_medium)
    if host in {referrer_host(own) for own in own_hosts}:
        host = ""
    search, social = set(rules["search_hosts"]), set(rules["social_hosts"])
    paid = (_clean(click_id) in rules["paid_click_ids"] or medium in rules["paid_mediums"]
            or re.search(rules["paid_medium_pattern"], medium) is not None)
    if paid:
        if host in search or source in search or source in rules["search_sources"]:
            return "paid_search", None
        if host in social or source in social or source in rules["social_sources"]:
            return "paid_social", None
        return "other_paid", None
    if medium in rules["email_mediums"] or source in rules["email_mediums"]:
        return "email", None
    ai = _ai_source(host, source, rules)
    if ai:
        return "ai_assistant", ai
    if host in social:
        return "organic_social", None
    if host in search or medium == _ORGANIC_MEDIUM:
        return "organic_search", None
    # A campaign without a referrer is not "direct" (spec: no referrer and no campaign).
    if host or source or medium:
        return "referral", None
    return "direct", None


# --- generated reference classifiers -----------------------------------------

def _wrap(items: list[str], indent: str, width: int = 150) -> str:
    """Comma-separated items, several to a line."""
    lines, line = [], ""
    for index, item in enumerate(items):
        piece = item + ("," if index < len(items) - 1 else "")
        if line and len(indent) + len(line) + len(piece) + 1 > width:
            lines.append(line)
            line = piece
        else:
            line = f"{line} {piece}" if line else piece
    lines.append(line)
    return "\n".join(indent + text for text in lines)


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _sql_in(column: str, values: list[str], indent: str) -> str:
    return f"{column} IN (\n{_wrap([_quote(v) for v in values], indent + '  ')}\n{indent})"


def _like_patterns(pattern: str) -> list[str]:
    """Translate ``^(a.*|b)$`` into LIKE patterns; refuse anything richer."""
    match = re.fullmatch(r"\^\((.*)\)\$", pattern)
    if not match:
        raise ValueError(f"cannot translate the paid medium pattern to SQL: {pattern}")
    out = []
    for part in match[1].split("|"):
        literal = part.replace(".*", "")
        if not re.fullmatch(r"[a-z0-9 -]+", literal):
            raise ValueError(f"cannot translate the paid medium pattern to SQL: {part}")
        out.append(part.replace(".*", "%"))
    return out


def render_sql(ruleset: dict | None = None) -> str:
    """The classifier as one portable SELECT over a table ``session_touch``."""
    rules = ruleset or load_ruleset()
    likes = " OR ".join(f"medium LIKE {_quote(p)}" for p in _like_patterns(rules["paid_medium_pattern"]))
    ai_cases = []
    for key, column in (("utm_sources", "source"), ("hosts", "host")):
        for entry in rules["ai_sources"]:
            ai_cases.append(f"      WHEN {_sql_in(column, entry[key], '      ')} "
                            f"THEN {_quote(entry['id'])}")
    return f"""-- GENERATED from channel-ruleset.json version {rules['version']}. Do not edit.
-- Input table (or view) session_touch: id, referrer_host, utm_source, utm_medium,
-- click_id (parameter NAME such as gclid, or NULL), is_test (1 or 0),
-- is_own_referrer (1 or 0). Output: id, channel, ai_source.
WITH raw AS (
  SELECT id,
    lower(trim(coalesce(referrer_host, ''))) AS h,
    lower(trim(coalesce(utm_source, ''))) AS source,
    lower(trim(coalesce(utm_medium, ''))) AS medium,
    lower(trim(coalesce(click_id, ''))) AS click,
    is_test, is_own_referrer
  FROM session_touch
),
n AS (
  SELECT id, source, medium, click, is_test,
    CASE WHEN is_own_referrer = 1 THEN ''
         WHEN substr(h, 1, 4) = 'www.' THEN substr(h, 5) ELSE h END AS host
  FROM raw
),
f AS (
  SELECT id, host, source, medium, is_test,
    CASE WHEN {_sql_in('click', rules['paid_click_ids'], '      ')}
      OR {_sql_in('medium', rules['paid_mediums'], '      ')}
      OR {likes} THEN 1 ELSE 0 END AS paid,
    CASE WHEN {_sql_in('source', rules['search_hosts'] + rules['search_sources'], '      ')} THEN 1 ELSE 0 END AS search_src,
    CASE WHEN {_sql_in('source', rules['social_hosts'] + rules['social_sources'], '      ')} THEN 1 ELSE 0 END AS social_src,
    CASE WHEN {_sql_in('host', rules['search_hosts'], '      ')} THEN 1 ELSE 0 END AS search_ref,
    CASE WHEN {_sql_in('host', rules['social_hosts'], '      ')} THEN 1 ELSE 0 END AS social_ref,
    CASE WHEN {_sql_in('medium', rules['email_mediums'], '      ')}
      OR {_sql_in('source', rules['email_mediums'], '      ')} THEN 1 ELSE 0 END AS email,
    CASE
{chr(10).join(ai_cases)}
    END AS ai
  FROM n
),
c AS (
  SELECT id, ai,
    CASE
      WHEN is_test = 1 THEN 'test'
      WHEN paid = 1 AND (search_ref = 1 OR search_src = 1) THEN 'paid_search'
      WHEN paid = 1 AND (social_ref = 1 OR social_src = 1) THEN 'paid_social'
      WHEN paid = 1 THEN 'other_paid'
      WHEN email = 1 THEN 'email'
      WHEN ai IS NOT NULL THEN 'ai_assistant'
      WHEN social_ref = 1 THEN 'organic_social'
      WHEN search_ref = 1 OR medium = {_quote(_ORGANIC_MEDIUM)} THEN 'organic_search'
      WHEN host <> '' OR source <> '' OR medium <> '' THEN 'referral'
      ELSE 'direct'
    END AS channel
  FROM f
)
SELECT id, channel, CASE WHEN channel = 'ai_assistant' THEN ai END AS ai_source
FROM c
"""


def _js_list(values: list[str]) -> str:
    return "[\n" + _wrap([json.dumps(v) for v in values], "  ") + "\n]"


def render_js(ruleset: dict | None = None) -> str:
    """The classifier as an ES module exporting ``classify``."""
    rules = ruleset or load_ruleset()
    ai = "\n".join(
        f"  [{json.dumps(e['id'])}, new Set({_js_list(e['hosts'])}), new Set({_js_list(e['utm_sources'])})],"
        for e in rules["ai_sources"])
    sets = "\n".join(
        f"const {name} = new Set({_js_list(rules[key])});"
        for name, key in (("SEARCH", "search_hosts"), ("SOCIAL", "social_hosts"),
                          ("SEARCH_SOURCES", "search_sources"), ("SOCIAL_SOURCES", "social_sources"),
                          ("PAID_MEDIUMS", "paid_mediums"), ("EMAIL", "email_mediums"),
                          ("CLICK_IDS", "paid_click_ids")))
    return f"""// GENERATED from channel-ruleset.json version {rules['version']}. Do not edit.
export const RULESET_VERSION = {json.dumps(rules['version'])};
{sets}
const PAID_PATTERN = new RegExp({json.dumps(rules['paid_medium_pattern'])});
const AI = [
{ai}
];

const clean = (value) => String(value ?? "").replace(/^ +| +$/g, "").toLowerCase();

export function referrerHost(referrer) {{
  let text = clean(referrer);
  if (text.includes("://")) text = text.slice(text.indexOf("://") + 3);
  else if (text.startsWith("//")) text = text.slice(2);
  text = text.split(/[/?#]/)[0];
  text = text.slice(text.lastIndexOf("@") + 1);
  text = text.startsWith("[") ? text.split("]")[0] + "]" : text.split(":")[0];
  return text.replace(/\\.+$/, "").replace(/^www\\./, "");
}}

function aiSource(host, source) {{
  if (source) for (const [id, , sources] of AI) if (sources.has(source)) return id;
  if (host) for (const [id, hosts] of AI) if (hosts.has(host)) return id;
  return null;
}}

// click_id is the NAME of a click-id parameter (for example "gclid"), never its value.
export function classify({{ referrer, utm_source, utm_medium, click_id, is_test = false, own_hosts = [] }} = {{}}) {{
  const out = (channel, ai = null) => ({{ channel, ai_source: ai }});
  if (is_test) return out("test");
  let host = referrerHost(referrer);
  if (own_hosts.map(referrerHost).includes(host)) host = "";
  const source = clean(utm_source);
  const medium = clean(utm_medium);
  if (CLICK_IDS.has(clean(click_id)) || PAID_MEDIUMS.has(medium) || PAID_PATTERN.test(medium)) {{
    if (SEARCH.has(host) || SEARCH.has(source) || SEARCH_SOURCES.has(source)) return out("paid_search");
    if (SOCIAL.has(host) || SOCIAL.has(source) || SOCIAL_SOURCES.has(source)) return out("paid_social");
    return out("other_paid");
  }}
  if (EMAIL.has(medium) || EMAIL.has(source)) return out("email");
  const ai = aiSource(host, source);
  if (ai) return out("ai_assistant", ai);
  if (SOCIAL.has(host)) return out("organic_social");
  if (SEARCH.has(host) || medium === {json.dumps(_ORGANIC_MEDIUM)}) return out("organic_search");
  if (host || source || medium) return out("referral");
  return out("direct");
}}
"""


if __name__ == "__main__":
    SQL_FILE.write_text(render_sql(), encoding="utf-8")
    JS_FILE.write_text(render_js(), encoding="utf-8")
    print(f"wrote {SQL_FILE} and {JS_FILE}")
