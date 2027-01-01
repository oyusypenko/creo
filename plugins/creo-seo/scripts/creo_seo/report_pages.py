"""The HTML page of a report, built from the markdown and the run's own files.

The page references nothing outside itself and holds no script. Counts only:
no score, grade or overall judgement. Data that does not exist is said to be
missing in one line and is never shown as zero.
"""

from __future__ import annotations

import html

from . import actionplan, baseline, catalog, credentials, report_markdown

MARK = '<meta name="generator" content="creo-seo report">'
CSP = "default-src 'none'; style-src 'unsafe-inline'"

STEP_LABELS = {
    "contract": "Project settings",
    "harness": "The project's own SEO tooling",
    "codebase": "Site source code",
    "site": "Live site: pages, robots rules, sitemaps",
    "families": "Page groups and on-page checks",
    "search_google": "Google search console",
    "search_bing": "Bing search console",
    "geo_access": "Access for AI crawlers",
    "geo_panel": "AI answers to sampled questions",
    "offsite": "Listings on other sites",
    "market": "Third-party market data",
    "edge": "Edge (CDN) settings",
    "tracking": "Visit and conversion tracking",
    "analysis": "Analysis of the collected data",
}
STEP_STATES = {"done": "Done", "pending": "Still open", "not_read": "Not read",
               "skipped": "Skipped"}
KIND_LABELS = {
    "code": "Code", "edge": "Edge (CDN) settings", "console": "Search console",
    "schedule": "Schedule", "content": "Content", "offsite": "Other sites",
    "tracking": "Tracking", "harness": "SEO tooling", "decision": "Decision",
}
ITEM_STATES = {
    "proposed": "Proposed, not yet accepted", "accepted": "Accepted", "in_progress": "In progress",
    "shipped": "Shipped, not yet checked", "verified": "Verified", "failed": "Failed",
    "dropped": "Dropped",
}
LEVEL_LABELS = {"fail": "Fail", "warn": "Warning", "info": "Info"}

_STYLE = """
@page { size: A4; margin: 17mm 16mm 18mm 16mm;
  @bottom-left { content: %(left)s; font: 8pt %(font)s; color: #555; }
  @bottom-right { content: "page " counter(page) " of " counter(pages);
    font: 8pt %(font)s; color: #555; } }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { margin: 0; color: #1b1b1b; background: #fff; font: 10.5pt/1.45 %(font)s; }
h1, h2, h3, h4, h5, h6 { break-after: avoid; line-height: 1.25; margin: 1.1em 0 0.4em; }
h1 { font-size: 20pt; margin: 0; }
h2 { font-size: 14pt; color: #14507a; border-bottom: 0.6pt solid #14507a; padding-bottom: 3px;
  margin-top: 1.6em; }
h3 { font-size: 11.5pt; }
h4, h5, h6 { font-size: 10.5pt; }
p { margin: 0.4em 0; orphans: 3; widows: 3; }
ul, ol { margin: 0.4em 0; padding-left: 1.5em; }
li { break-inside: avoid; margin: 0.15em 0; }
li.task { list-style: none; margin-left: -1.3em; }
.box { display: inline-block; width: 0.95em; height: 0.95em; border: 0.8pt solid #444;
  margin-right: 0.35em; font-size: 9pt; line-height: 0.85em; text-align: center; }
a { color: #14507a; text-decoration: none; overflow-wrap: anywhere; }
.address, .image { color: #555; font-size: 9pt; }
code { font-family: ui-monospace, "DejaVu Sans Mono", Menlo, Consolas, monospace; font-size: 9pt;
  overflow-wrap: anywhere; }
pre { background: #f5f5f5; border: 0.5pt solid #ccc; padding: 6px 8px; white-space: pre-wrap;
  overflow-wrap: anywhere; }
.codelabel { font-size: 8.5pt; color: #555; margin-bottom: -0.3em; }
blockquote { margin: 0.5em 0; padding-left: 10px; border-left: 2pt solid #bbb; color: #333; }
hr { border: 0; border-top: 0.5pt solid #bbb; margin: 1em 0; }
table { border-collapse: collapse; width: 100%%; margin: 0.5em 0; font-size: 9.5pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th, td { border-bottom: 0.5pt solid #ccc; padding: 4px 7px 4px 0; text-align: left;
  vertical-align: top; overflow-wrap: break-word; }
th { border-bottom: 1pt solid #555; }
th.right, td.right { text-align: right; }
th.center, td.center { text-align: center; }
.advice td:first-child { white-space: nowrap; }
.advice td:nth-child(2) { width: 50%%; }
.title { border-bottom: 2pt solid #14507a; padding-bottom: 8px; }
.subtitle { font-size: 13pt; margin: 2px 0; }
.meta, .note { color: #555; font-size: 9pt; }
.draft { margin-top: 8px; font-weight: bold; border: 1pt solid #8a4b00; color: #8a4b00;
  padding: 5px 9px; }
.figures { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 8px; break-inside: avoid; }
.figure { border: 0.5pt solid #bbb; padding: 5px 10px; min-width: 25mm; }
.figure b { display: block; font-size: 16pt; line-height: 1.2; }
.figure span { font-size: 8.5pt; color: #444; }
.group { font-size: 9pt; font-weight: bold; margin: 8px 0 3px; break-after: avoid; }
.card { break-inside: avoid; border: 0.5pt solid #bbb; border-left: 2.5pt solid #777;
  padding: 6px 10px; margin: 7px 0; }
.card h4 { margin: 0 0 2px; font-size: 10.5pt; }
.card .facts { margin: 0; color: #444; font-size: 9pt; }
.card dl { display: grid; grid-template-columns: 31mm 1fr; gap: 2px 8px; margin: 4px 0 0; }
.card dt { color: #555; font-size: 9pt; padding-top: 1px; }
.card dd { margin: 0; min-width: 0; overflow-wrap: break-word; }
.tag { display: inline-block; border: 0.8pt solid; border-radius: 2px; padding: 0 5px;
  font-size: 8.5pt; font-weight: bold; white-space: nowrap; }
.fail { color: #9b1c1c; } .warn { color: #8a4b00; } .info { color: #444; }
.card.fail-card { border-left-color: #9b1c1c; color: inherit; }
.card.warn-card { border-left: 2.5pt dashed #8a4b00; }
"""
_FONT = 'system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif'


def _css_string(text: str) -> str:
    """A CSS string literal that can end neither itself nor the style element."""
    safe = "".join(c if c.isascii() and (c.isalnum() or c in " .-") or (ord(c) > 159)
                   else f"\\{ord(c):x} " for c in text)
    return f'"{safe}"'


def clean(value) -> str:
    """A field of a run file as one line of redacted text."""
    return " ".join(credentials.redact(str(value if value is not None else "")).split())


def text(value) -> str:
    return report_markdown.escape(clean(value))


def _tag(level: str) -> str:
    known = level if level in LEVEL_LABELS else "info"
    return f'<span class="tag {known}">{html.escape(LEVEL_LABELS.get(level, level))}</span>'


def document(*, title: str, site: str, date: str, body: str) -> str:
    left = _css_string(f"{clean(site)} - {date}")
    style = _STYLE % {"left": left, "font": _FONT}
    return ("<!DOCTYPE html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"{CSP}\">\n{MARK}\n"
            f"<title>{html.escape(clean(title))}</title>\n<style>{style}</style>\n</head>\n"
            f"<body>\n{body}\n</body>\n</html>\n")


def title_block(site: str, subtitle: str, facts: list[str], draft: str = "") -> str:
    out = (f'<div class="title"><h1>{text(site)}</h1><p class="subtitle">{text(subtitle)}</p>'
           f'<p class="meta">{" &middot; ".join(text(f) for f in facts)}</p></div>')
    if draft:
        out += f'<p class="draft">{text(draft)}</p>'
    return out


def markdown_page(*, site: str, subtitle: str, date: str, version: str, stage: str,
                  markdown: str) -> str:
    """A report that is its title block and its markdown."""
    body = title_block(site, subtitle, [date, f"engine {version}", f"stage {stage}"])
    body += report_markdown.render(credentials.redact(markdown), shift=1)
    return document(title=f"{site}: {subtitle}", site=site, date=date, body=body)


# -- the action plan ----------------------------------------------------------

def _messages(item: dict, findings: dict) -> str:
    known = []
    for identifier in item.get("findings") or []:
        message = clean(findings.get(identifier, {}).get("message"))
        if message and message not in known:
            known.append(message)
    if not known:
        return ""
    more = f'<div class="note">and {len(known) - 3} more</div>' if len(known) > 3 else ""
    return "".join(f"<div>{report_markdown.escape(m)}</div>" for m in known[:3]) + more


def _pages(row: dict) -> str:
    return f"Pages: {text(row.get('family')) or 'whole site'}"


def _headings(items: list[dict], findings: dict) -> dict[str, str]:
    """One telling title per item: a title that several items share says too little."""
    titles = [clean(i.get("title")) for i in items]
    out = {}
    for item in items:
        title = clean(item.get("title"))
        if titles.count(title) > 1:
            first = next((m for f in item.get("findings") or []
                          if (m := clean(findings.get(f, {}).get("message")))), "")
            if first.split(" ")[0].isalpha():  # an address or a path keeps its letters
                first = first[:1].upper() + first[1:]
            title = actionplan.shorten(first, 110) or title
        out[item["id"]] = title
    return out


def _card(item: dict, findings: dict, heading: str) -> str:
    title = clean(item.get("title"))
    facts = [text(ITEM_STATES.get(item.get("state"), item.get("state"))),
             "For you to do" if item.get("owner_action") else "For the engine to do",
             text(KIND_LABELS.get(item.get("kind"), item.get("kind"))),
             _pages(item)]
    if heading != title:
        facts.append(f"Problem type: {text(title)}")
    rows = [("What is wrong", _messages(item, findings) or text(title))]
    if clean(item.get("evidence")):
        rows.append(("Seen at", text(item["evidence"])))
    rows.append(("What fixing it achieves",
                 text(item.get("effect")) or '<span class="note">not written yet</span>'))
    rows.append(("How it is checked",
                 text(item.get("verify")) or '<span class="note">not written yet</span>'))
    if clean(item.get("advice_reason")) and item.get("state") == "proposed":
        rows.append(("Why this advice", text(item["advice_reason"])))
    if item.get("state") == "failed" and clean(item.get("reason")):
        rows.append(("Why it failed", text(item["reason"])))
    listed = "".join(f"<dt>{name}</dt><dd>{value}</dd>" for name, value in rows)
    return (f'<div class="card"><h4>{text(item["id"])}: {text(heading)}</h4>'
            f'<p class="facts">{" &middot; ".join(facts)}</p><dl>{listed}</dl></div>')


def _advice(item: dict) -> str | None:
    """later or drop, while the owner has not decided."""
    found = item.get("advice") if item.get("state") == "proposed" else None
    return found if found in ("later", "drop") else None


def _advised(items: list[dict], headings: dict, findings: dict) -> str:
    rows = "".join(
        f"<tr><td>{text(i['id'])}</td><td><b>{text(headings[i['id']])}</b>"
        f'<div class="note">{_pages(i)}</div></td>'
        f"<td>{text(i.get('advice_reason'))}</td></tr>" for i in items)
    return ('<table class="advice"><thead><tr><th>Item</th><th>What</th><th>Why</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>")


def plan_section(items: list[dict] | None, findings: dict) -> str:
    """``items`` None: there is no ledger to read."""
    if not items:
        return "<p>No action items are recorded yet.</p>"
    items = sorted(items, key=actionplan.sort_key)
    live = [i for i in items if i.get("state") != "dropped"]
    dropped = [i for i in items if i.get("state") == "dropped"]
    repeats = [i for i in dropped if clean(i.get("reason")).lower().startswith("duplicate")]
    headings = {**_headings(live, findings), **_headings(dropped, findings)}
    later = [i for i in live if _advice(i) == "later"]
    unwanted = [i for i in live if _advice(i) == "drop"]
    work = [i for i in live if _advice(i) is None]
    owner = [i for i in work if i.get("owner_action") and i.get("state") != "verified"]
    rest = [i for i in work if i not in owner]
    proposed = [i for i in live if i.get("state") == "proposed"]
    states = [i.get("state") for i in live]
    out = "<h2>At a glance</h2>"
    if proposed:
        advised = [("To do", sum(_advice(i) is None for i in proposed)),
                   ("Leave for later", len(later)), ("Drop", len(unwanted))]
        out += '<p class="group">Waiting for your decision, by advice</p>' + _figures(advised)
    decided = [(ITEM_STATES[s], states.count(s)) for s in actionplan.STATES
               if s in states and s != "proposed"]
    if decided:
        out += '<p class="group">Already decided</p>' + _figures(decided)
    if proposed:
        out += ("<p>Nothing is changed before you accept it. Answer with the item numbers: which "
                "to do, which to leave for later, which to drop.</p>")
    out += "<h2>For you to do or decide</h2>"
    out += "".join(_card(i, findings, headings[i["id"]]) for i in owner) \
        or "<p>Nothing is waiting for you.</p>"
    batches: dict = {}
    for item in rest:
        batches.setdefault(item.get("batch"), []).append(item)
    if batches:
        out += "<h2>For the engine to do</h2>"
    for batch, members in batches.items():
        name = f"Batch {batch}" if batch is not None else "Not yet in a batch"
        out += f"<h3>{text(name)}</h3>" + "".join(
            _card(i, findings, headings[i["id"]]) for i in members)
    if later:
        out += "<h2>Advice: leave for later</h2>" + _advised(later, headings, findings)
    if unwanted:
        out += "<h2>Advice: drop</h2>" + _advised(unwanted, headings, findings)
    if dropped:
        out += "<h2>Already dropped</h2>"
        shown = [i for i in dropped if i not in repeats]
        if shown:
            out += "<ul>" + "".join(
                f"<li>{text(i['id'])}: {text(headings[i['id']])}. Reason: "
                f"{text(i.get('reason')) or 'not recorded'}</li>" for i in shown) + "</ul>"
        if repeats:
            out += (f'<p class="note">{len(repeats)} duplicate(s) of other items were dropped '
                    "and are not listed here; the action plan file names them.</p>")
    return out


def action_plan_page(*, site: str, date: str, version: str, stage: str, items: list[dict] | None,
                     findings: dict, started: str | None = None) -> str:
    body = title_block(site, "SEO action plan",
                       [f"baseline of {date}", *_engine(version, started), f"stage {stage}"])
    body += plan_section(items, findings)
    return document(title=f"{site}: SEO action plan", site=site, date=date, body=body)


def _engine(version: str, started: str | None) -> list[str]:
    """The engine that made the page, and the one the audit began on when it differs."""
    return [f"engine {version}"] + ([f"audit started on engine {started}"]
                                    if started and started != version else [])


# -- the baseline -------------------------------------------------------------

def _figures(pairs: list[tuple[str, object]]) -> str:
    return '<div class="figures">' + "".join(
        f'<div class="figure"><b>{value}</b><span>{html.escape(name)}</span></div>'
        for name, value in pairs) + "</div>"


def _glance(register: dict | None, steps: dict) -> str:
    out = "<h2>At a glance</h2>"
    if register is None:
        out += "<p>Findings: not read. This run has no findings register yet.</p>"
    else:
        levels = [f.get("level") for f in register.get("findings", [])]
        out += '<p class="group">Findings by level</p>' + _figures(
            [(LEVEL_LABELS[x], levels.count(x)) for x in baseline.LEVELS])
    if not steps:
        return out + "<p>Steps: not read. This run has no step record.</p>"
    found = [s.get("status") for s in steps.values()]
    return out + '<p class="group">Steps of the check</p>' + _figures(
        [(STEP_STATES[s], found.count(s)) for s in STEP_STATES
         if s in ("done", "not_read") or s in found])


def _steps(steps: dict) -> str:
    out = "<h2>What was checked</h2>"
    if not steps:
        return out + "<p>No step record exists for this run.</p>"
    rows = ""
    for name in [*baseline.STEP_NAMES, *(n for n in steps if n not in baseline.STEP_NAMES)]:
        if name not in steps:
            continue
        entry = steps[name]
        status = entry.get("status")
        why = text(entry.get("reason")) if status in ("not_read", "skipped") else ""
        css = ' class="tag warn"' if status in ("not_read", "pending") else ""
        rows += (f"<tr><td>{text(STEP_LABELS.get(name, name))}</td>"
                 f"<td><span{css}>{text(STEP_STATES.get(status, status))}</span></td>"
                 f"<td>{why}</td></tr>")
    return (out + "<table><thead><tr><th>Step</th><th>State</th><th>Why not</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def _findings(register: dict | None, register_path: str) -> str:
    out = "<h2>Findings</h2>"
    if register is None:
        return out + "<p>Not read: this run has no findings register yet.</p>"
    rows = register.get("findings", [])
    serious = [f for f in rows if f.get("level") in ("fail", "warn")]
    if not rows:
        out += "<p>The findings register holds no findings.</p>"
    elif not serious:
        out += "<p>No finding of level Fail or Warning.</p>"
    titles = {e.id: e.title for e in catalog.load()[0]}
    kinds = [*baseline.KINDS, *sorted({str(f.get("kind")) for f in serious} - set(baseline.KINDS))]
    for kind in kinds:
        members = sorted((f for f in serious if str(f.get("kind")) == kind),
                         key=lambda f: (baseline.LEVELS.index(f["level"]),
                                        str(f.get("catalog_id") or ""), str(f.get("id"))))
        if not members:
            continue
        out += f"<h3>{text(KIND_LABELS.get(kind, kind))}</h3>"
        for f in members:
            catalog_id = f.get("catalog_id")
            head = " ".join(x for x in (catalog_id, titles.get(catalog_id)) if x)
            # without a catalog entry the message is the title, and is not repeated
            what = f"<dt>What</dt><dd>{text(f.get('message'))}</dd>" if head else ""
            head = head or f.get("message") or "Finding"
            out += (f'<div class="card {f["level"]}-card"><h4>{_tag(f["level"])} {text(head)}</h4>'
                    f'<p class="facts">{_pages(f)}</p><dl>{what}'
                    f"<dt>Evidence</dt><dd>{text(f.get('evidence'))}</dd></dl></div>")
    counts: dict[str, int] = {}
    for f in rows:
        if f.get("level") == "info":
            key = f.get("catalog_id") or "no catalog id"
            counts[key] = counts.get(key, 0) + 1
    if counts:
        listed = "".join(f"<tr><td>{text(k)}</td><td>{text(titles.get(k))}</td>"
                         f'<td class="right">{n}</td></tr>' for k, n in sorted(counts.items()))
        out += ("<h3>Info findings, as counts</h3><table><thead><tr><th>Catalog id</th>"
                '<th>Subject</th><th class="right">Findings</th></tr></thead>'
                f"<tbody>{listed}</tbody></table>")
    out += (f'<p class="note">The full register, with every info finding, is in the file '
            f"<code>{text(register_path)}</code>.</p>")
    left = len(register.get("unverified", []))
    if left:
        out += (f'<p class="note">{left} earlier finding(s) were not checked again in this run '
                "and are not listed here.</p>")
    return out


def _plan_pointer(items: list[dict] | None) -> str:
    """The plan is a document of its own; the audit only says where it is."""
    live = sum(i.get("state") != "dropped" for i in items or [])
    if not live:
        return '<p class="note">No action items are recorded yet.</p>'
    return (f'<p class="note">What to do about it is in a separate document, the action plan '
            f"({live} items): <code>action-plan.pdf</code>.</p>")


def baseline_page(*, site: str, date: str, version: str, stage: str, state: dict | None,
                  register: dict | None, items: list[dict] | None, markdown: str,
                  register_path: str, started: str | None = None) -> str:
    steps = (state or {}).get("steps") or (register or {}).get("steps") or {}
    draft = ""
    if state is None:
        draft = "Draft: this run has no record that the baseline was finished."
    elif not state.get("finished_at"):
        open_steps = sum(s.get("status") == "pending" for s in steps.values())
        if open_steps == 1:
            draft = "Draft: 1 step is still open."
        elif open_steps:
            draft = f"Draft: {open_steps} steps are still open."
        else:
            draft = "Draft: the baseline is not marked as finished yet."
    report = report_markdown.render(credentials.redact(markdown), shift=1, drop_title=True)
    body = (title_block(site, "SEO baseline",
                        [date, *_engine(version, started), f"stage {stage}"], draft)
            + _glance(register, steps) + _plan_pointer(items) + _steps(steps)
            + "<h2>The report</h2>" + (report or "<p>The report file is empty.</p>")
            + _findings(register, register_path))
    return document(title=f"{site}: SEO baseline {date}", site=site, date=date, body=body)
