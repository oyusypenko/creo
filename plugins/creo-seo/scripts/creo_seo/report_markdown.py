"""A small markdown renderer for the reports: markdown text to safe HTML.

The text is untrusted (it can hold words from web pages and consoles): every
character is escaped, raw HTML shows as text, only http and https become links
and an image is never loaded. Anything not understood stays as plain text.
HTML comments (the engine's markers) are dropped.
"""

from __future__ import annotations

import html
import re

_LONG = 30          # a longer unbroken word gets places where it may wrap
_CHUNK = 24
_LINE_LIMIT = 20000  # longer lines are shown as they are, without inline markup
_DEPTH = 8

_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))??(?:[ \t]+#+)?[ \t]*$")
_RULE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}> ?")
_ITEM = re.compile(r"^( *)([-*+]|\d{1,9}[.)])(?:[ \t]+(.*))?$")
_TASK = re.compile(r"^\[([ xX])\][ \t]+")
_DELIMITER = re.compile(r"^:?-+:?$")
_PIPE = re.compile(r"(?<!\\)\|")
_COMMENT = re.compile(r"(`+)(?:.(?!\1))*.?\1|<!--.*?-->", re.DOTALL)
_DEST = r"\(\s*<?((?:[^()\s<>]|\([^()\s]*\))*)>?\s*\)"
_INLINE = re.compile(
    r"\\(?P<escaped>[!-/:-@\[-`{-~])"
    r"|(?P<ticks>`+)(?P<code>.+?)(?<!`)(?P=ticks)(?!`)"
    r"|!\[(?P<alt>[^\[\]]*)\]" + _DEST.replace("((", "(?P<src>(", 1) +
    r"|\[(?P<label>(?:[^\[\]]|\[[^\[\]]*\])*)\]" + _DEST.replace("((", "(?P<href>(", 1) +
    r"|<(?P<angle>https?://[^<>\s]+)>"
    r"|(?P<url>\bhttps?://[^\s<>\"'`|]+)"
    r"|\*\*(?=\S)(?P<strong>.+?)(?<=\S)\*\*"
    r"|(?<!\w)__(?=\S)(?P<strong2>.+?)(?<=\S)__(?!\w)"
    r"|\*(?=[^\s*])(?P<em>[^*]+?)(?<=[^\s*])\*"
    r"|(?<!\w)_(?=[^\s_])(?P<em2>.+?)(?<=[^\s_])_(?!\w)")


def escape(text: str) -> str:
    """Escaped text in which very long words (URLs, ids) may wrap."""
    out = []
    for part in re.split(r"(\s+)", str(text).replace("\x00", "")):
        if len(part) <= _LONG:
            out.append(html.escape(part))
            continue
        pieces = []
        for piece in re.split(r"(?<=[/?&=_.,;:-])", part):
            pieces += [piece[i:i + _CHUNK] for i in range(0, len(piece), _CHUNK)]
        out.append("<wbr>".join(html.escape(p) for p in pieces))
    return "".join(out)


def _link(url: str, label: str) -> str:
    return f'<a href="{html.escape(url)}">{label}</a>'


def _web(url: str) -> bool:
    return url.lower().startswith(("http://", "https://"))


def inline(text: str, depth: int = 0) -> str:
    """One run of text with its emphasis, code and links."""
    if len(text) > _LINE_LIMIT or depth > _DEPTH:
        return escape(text)
    out, done = [], 0
    for found in _INLINE.finditer(text):
        out.append(escape(text[done:found.start()]))
        done = found.end()
        kind = found.lastgroup
        if found["escaped"] is not None:
            out.append(html.escape(found["escaped"]))
        elif found["code"] is not None:
            out.append(f"<code>{escape(found['code'].strip() or found['code'])}</code>")
        elif found["src"] is not None:
            # never an <img>: the alternative text and the address, as words
            out.append(f'<span class="image">[image: {escape(found["alt"])}] '
                       f'({escape(found["src"])})</span>')
        elif found["href"] is not None:
            url, label = found["href"], found["label"]
            if _web(url):
                shown = inline(label, depth + 1) if label != url else escape(url)
                out.append(_link(url, shown or escape(url)))
                if label and label != url:
                    out.append(f' <span class="address">({escape(url)})</span>')
            else:
                out.append(f"{inline(label, depth + 1)} ({escape(url)})")
        elif found["angle"] is not None:
            out.append(_link(found["angle"], escape(found["angle"])))
        elif found["url"] is not None:
            url = found["url"].rstrip(".,;:!?*_")
            while url.endswith(")") and url.count(")") > url.count("("):
                url = url[:-1]
            out.append(_link(url, escape(url)))
            done = found.start() + len(url)
            # what was cut off is read again as ordinary text
        else:
            tag = "strong" if kind.startswith("strong") else "em"
            out.append(f"<{tag}>{inline(found[kind], depth + 1)}</{tag}>")
    out.append(escape(text[done:]))
    return "".join(out)


def _drop_comments(lines: list[str]) -> list[str]:
    """Without HTML comments; code (fenced or inline) keeps them."""
    out: list[str] = []
    prose: list[str] = []
    fence = None

    def flush():
        if prose:
            text = _COMMENT.sub(lambda m: m[0] if m[1] else "\x01", "\n".join(prose))
            for line in text.split("\n"):
                if line.strip("\x01 \t") or "\x01" not in line:
                    out.append(line.replace("\x01", ""))
            prose.clear()

    for line in lines:
        found = _FENCE.match(line)
        if fence:
            out.append(line)
            if found and found[1].startswith(fence) and not found[2].strip():
                fence = None
        elif found:
            flush()
            fence = found[1]
            out.append(line)
        else:
            prose.append(line)
    flush()
    return out


def _cells(line: str) -> list[str]:
    parts = _PIPE.split(line.strip())
    if parts and not parts[0].strip():
        parts = parts[1:]
    if parts and not parts[-1].strip():
        parts = parts[:-1]
    return [p.strip().replace("\\|", "|") for p in parts]


def _table_starts(lines: list[str], at: int) -> bool:
    if at + 1 >= len(lines) or "|" not in lines[at] or "|" not in lines[at + 1]:
        return False
    rule = _cells(lines[at + 1])
    return bool(rule) and all(_DELIMITER.match(c) for c in rule)


def _table(lines: list[str], at: int) -> tuple[str, int]:
    head = _cells(lines[at])
    aligns = []
    for cell in _cells(lines[at + 1]):
        aligns.append("center" if cell[:1] == ":" and cell[-1:] == ":" else
                      "right" if cell[-1:] == ":" else "")
    rows, at = [], at + 2
    while at < len(lines) and lines[at].strip() and "|" in lines[at]:
        rows.append(_cells(lines[at]))
        at += 1
    width = max(len(r) for r in [head, *rows])

    def row(cells: list[str], tag: str) -> str:
        out = []
        for n in range(width):
            align = aligns[n] if n < len(aligns) else ""
            style = f' class="{align}"' if align else ""
            out.append(f"<{tag}{style}>{inline(cells[n]) if n < len(cells) else ''}</{tag}>")
        return f"<tr>{''.join(out)}</tr>"

    body = "".join(row(r, "td") for r in rows)
    return f"<table><thead>{row(head, 'th')}</thead><tbody>{body}</tbody></table>", at


def _starts_block(lines: list[str], at: int) -> bool:
    """Does this line end the paragraph before it?"""
    line = lines[at]
    item = _ITEM.match(line)
    # only "1." may interrupt a paragraph: a sentence can start with a year
    if item and item[3] and (not item[2][0].isdigit() or item[2][:-1] == "1"):
        return True
    return bool(_FENCE.match(line) or _HEADING.match(line) or _RULE.match(line)
                or _QUOTE.match(line)) or _table_starts(lines, at)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _list(lines: list[str], at: int, shift: int, depth: int) -> tuple[str, int]:
    first = _ITEM.match(lines[at])
    base, ordered = len(first[1]), first[2][0].isdigit()
    items = []
    while at < len(lines):
        found = _ITEM.match(lines[at])
        if not found or len(found[1]) != base or found[2][0].isdigit() != ordered \
                or _RULE.match(lines[at]):
            break
        content = [found[3] or ""]
        offset = base + len(found[2]) + 1
        at += 1
        while at < len(lines):
            line = lines[at]
            if not line.strip():
                later = next((x for x in lines[at + 1:] if x.strip()), "")
                if _indent(later) > base:
                    content.append("")
                    at += 1
                    continue
                break
            if _indent(line) > base:
                content.append(line[min(_indent(line), offset):])
            elif content[-1] and not _starts_block(lines, at) and not _ITEM.match(line):
                content.append(line)  # a wrapped line of the same item
            else:
                break
            at += 1
        task = _TASK.match(content[0])
        box = ""
        if task:
            content[0] = content[0][task.end():]
            mark = "x" if task[1] != " " else ""
            box = f'<span class="box">{mark}</span>'
        body = _blocks(content, shift, depth + 1)
        if body.startswith("<p>"):
            body = body[3:].replace("</p>", "", 1)
        value = f' value="{int(found[2][:-1])}"' if ordered else ""
        css = ' class="task"' if task else ""
        items.append(f"<li{value}{css}>{box}{body}</li>")
        while at < len(lines) and not lines[at].strip():
            later = next((x for x in lines[at:] if x.strip()), "")
            if not _ITEM.match(later) or _indent(later) != base:
                break
            at += 1
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(items)}</{tag}>", at


def _blocks(lines: list[str], shift: int, depth: int = 0) -> str:
    if depth > _DEPTH:
        return f"<p>{escape(' '.join(lines))}</p>"
    out, at = [], 0
    while at < len(lines):
        line = lines[at]
        if not line.strip():
            at += 1
            continue
        fence = _FENCE.match(line)
        heading = _HEADING.match(line)
        if fence:
            body, at = [], at + 1
            while at < len(lines):
                end = _FENCE.match(lines[at])
                if end and end[1].startswith(fence[1]) and not end[2].strip():
                    at += 1
                    break
                body.append(lines[at])
                at += 1
            label = fence[2].strip()
            if label:
                out.append(f'<p class="codelabel">{escape(label)}</p>')
            out.append(f"<pre><code>{escape(chr(10).join(body))}</code></pre>")
        elif heading:
            level = min(len(heading[1]) + shift, 6)
            out.append(f"<h{level}>{inline(heading[2] or '')}</h{level}>")
            at += 1
        elif _RULE.match(line):
            out.append("<hr>")
            at += 1
        elif _table_starts(lines, at):
            table, at = _table(lines, at)
            out.append(table)
        elif _QUOTE.match(line):
            body = []
            while at < len(lines) and _QUOTE.match(lines[at]):
                body.append(_QUOTE.sub("", lines[at], count=1))
                at += 1
            out.append(f"<blockquote>{_blocks(body, shift, depth + 1)}</blockquote>")
        elif _ITEM.match(line) and _ITEM.match(line)[3]:
            listed, at = _list(lines, at, shift, depth)
            out.append(listed)
        else:
            body = [line]
            at += 1
            while at < len(lines) and lines[at].strip() and not _starts_block(lines, at):
                body.append(lines[at])
                at += 1
            parts = []
            for n, text in enumerate(body):
                hard = n < len(body) - 1 and (text.endswith("  ") or text.endswith("\\"))
                parts.append((text.strip().rstrip("\\").rstrip() if hard else text.strip(), hard))
            joined, run = [], []
            for text, hard in parts:
                run.append(text)
                if hard:
                    joined.append(inline(" ".join(run)))
                    run = []
            if run:
                joined.append(inline(" ".join(run)))
            out.append(f"<p>{'<br>'.join(joined)}</p>")
    return "".join(out)


def render(text: str, *, shift: int = 0, drop_title: bool = False) -> str:
    """The HTML of a markdown text; ``shift`` moves headings down that many levels."""
    text = str(text).lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = _drop_comments(text.replace("\x00", "").replace("\x01", "").expandtabs(4).split("\n"))
    if drop_title:
        for n, line in enumerate(lines):
            if not line.strip():
                continue
            found = _HEADING.match(line)
            if found and len(found[1]) == 1:
                lines = lines[:n] + lines[n + 1:]
            break
    return _blocks(lines, shift)
