"""Year staleness in content files.

A year in a title, heading or metadata value is stale when it is earlier than
the current year, or is the current year in a file whose own modification date
is older than ``max_age_days``. Code blocks and comments are skipped, and so
is a line that reads as history or as a copyright notice. The exemption covers
that line only, never the whole file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

SUFFIXES = (".md", ".mdx", ".html", ".htm", ".json", ".tsx", ".jsx")
SKIP_DIRS = frozenset(("node_modules", ".git"))
_YEAR = re.compile(r"(?<![0-9/_.-])(20\d{2})(?![0-9/_])(?!-\d)")
_HISTORICAL = re.compile(
    r"copyright|\(c\)|\u00a9|&copy;|\b(since|founded|established|est\.|launched|started|"
    r"back in|history of|as of|until|between|from 20\d\d to)\b|20\d\d\s*(-|\u2013|to)\s*20\d\d",
    re.IGNORECASE)
_KEYS = (r"title|metaTitle|seoTitle|ogTitle|description|metaDescription|ogDescription|"
         r"heading|headline|subtitle|excerpt|h1|h2")


@dataclass
class Finding:
    file: str
    line: int
    year: int
    where: str
    text: str
    reason: str


def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _blank(text: str, pattern: str, flags: int = re.DOTALL) -> str:
    """Remove matches but keep their line breaks, so line numbers stay right."""
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m[0]), text, flags=flags)


def _markdown(text: str):
    lines = text.split("\n")
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
            match = re.match(rf"\s*({_KEYS})\s*:\s*(.+)", lines[index], re.IGNORECASE)
            if match:
                yield index + 1, match[1], match[2].strip("\"' ")
    body = "\n".join([""] * start + lines[start:])
    body = _blank(body, r"^[ \t]*(```|~~~).*?(^[ \t]*\1[^\n]*$|\Z)", re.DOTALL | re.MULTILINE)
    body = _blank(body, r"<!--.*?-->|`[^`\n]*`")
    previous = ""
    for number, line in enumerate(body.split("\n"), 1):
        match = re.match(r"\s{0,3}#{1,6}\s+(.*)", line)
        if match:
            yield number, "heading", match[1]
        elif re.match(r"\s{0,3}(=+|-+)\s*$", line) and previous.strip():
            yield number - 1, "heading", previous.strip()
        previous = line


def _tags(text: str):
    for match in re.finditer(r"<(title|h[1-6])\b[^>]*>(.*?)</\1\s*>", text, re.DOTALL | re.IGNORECASE):
        inner = " ".join(re.sub(r"<[^>]*>", " ", match[2]).split())
        yield _line_of(text, match.start(2)), match[1].lower(), inner


def _html(text: str):
    clean = _blank(text, r"<!--.*?-->|<(pre|code|style)\b.*?</\1\s*>")
    for match in re.finditer(r"<meta\b[^>]*>", clean, re.IGNORECASE):
        tag = match[0]
        name = re.search(r"""(?:name|property)\s*=\s*["']([^"']+)["']""", tag, re.IGNORECASE)
        content = re.search(r"""content\s*=\s*(["'])(.*?)\1""", tag, re.IGNORECASE | re.DOTALL)
        if name and content and name[1].lower() in (
                "description", "og:title", "og:description", "twitter:title", "twitter:description"):
            yield _line_of(clean, match.start()), name[1].lower(), content[2]
    for match in re.finditer(r"<script\b[^>]*ld\+json[^>]*>(.*?)</script>", clean, re.DOTALL | re.IGNORECASE):
        for line, key, value in _json(match[1]):
            yield line + _line_of(clean, match.start(1)) - 1, f"jsonld.{key}", value
    yield from _tags(_blank(clean, r"<script\b.*?</script\s*>"))


def _json(text: str):
    pattern = rf'"((?:{_KEYS}|name))"\s*:\s*"((?:[^"\\\n]|\\.)*)"'
    for match in re.finditer(pattern, text, re.IGNORECASE):
        try:
            value = json.loads(f'"{match[2]}"')
        except ValueError:
            value = match[2]
        yield _line_of(text, match.start(2)), match[1], value


def _code(text: str):
    clean = _blank(text, r"/\*.*?\*/")
    clean = _blank(clean, r"(?<![:\"'\\/])//[^\n]*", 0)
    literal = rf"""\b({_KEYS})\b["']?\s*(?::|=)\s*\{{?\s*(["'`])((?:\\.|(?!\2)[^\\\n])*)\2"""
    for match in re.finditer(literal, clean):
        yield _line_of(clean, match.start(3)), match[1], match[3]
    yield from _tags(clean)


def _extract(path: Path, text: str):
    suffix = path.suffix.lower()
    if suffix in (".md", ".mdx"):
        yield from _markdown(text)
        if suffix == ".mdx":
            yield from _tags(_blank(text, r"^[ \t]*(```|~~~).*?(^[ \t]*\1[^\n]*$|\Z)",
                                    re.DOTALL | re.MULTILINE))
    elif suffix in (".html", ".htm"):
        yield from _html(text)
    elif suffix == ".json":
        yield from _json(text)
    else:
        yield from _code(text)


def modified_date(text: str, date_field: str = "dateModified") -> date | None:
    """The most recent modification date the file states about itself."""
    names = "|".join(map(re.escape, (date_field, "updated", "lastUpdated", "lastmod", "updatedAt",
                                     "article:modified_time")))
    value = r"(\d{4}-\d{2}-\d{2})"
    patterns = (rf"""(?<![\w])(?:{names})["']?\s*[:=]\s*["']?{value}""",
                rf"""article:modified_time["'][^>]*content=["']{value}""")
    found = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            try:
                found.append(date.fromisoformat(match[1]))
            except ValueError:
                pass
    return max(found) if found else None


def check_text(path: Path, text: str, *, today: date, max_age_days: int = 90,
               date_field: str = "dateModified", shown: str | None = None) -> list[Finding]:
    modified = modified_date(text, date_field)
    age = (today - modified).days if modified else None
    out, seen = [], set()
    for line, where, value in _extract(path, text):
        if _HISTORICAL.search(value):
            continue
        for match in _YEAR.finditer(value):
            year = int(match[1])
            if year < today.year:
                reason = f"names a past year ({year})"
            elif year == today.year and age is not None and age > max_age_days:
                reason = f"names {year} but was last modified {age} days ago ({modified})"
            else:
                continue
            if (line, year) not in seen:
                seen.add((line, year))
                out.append(Finding(shown or str(path), line, year, where, value[:200], reason))
    return sorted(out, key=lambda f: (f.line, f.year))


def find_files(root: Path, patterns: list[str]) -> list[Path]:
    """Files under ``root`` matching the globs; a directory means all its content files."""
    found: set[Path] = set()
    for pattern in patterns:
        parts = Path(pattern).parts
        if Path(pattern).is_absolute() or ".." in parts:
            raise ValueError(f"expected a pattern inside the project root: {pattern}")
        for match in [root / pattern] if (root / pattern).is_dir() else root.glob(pattern):
            candidates = match.rglob("*") if match.is_dir() else [match]
            for path in candidates:
                if (path.is_file() and path.suffix.lower() in SUFFIXES
                        and not SKIP_DIRS & set(path.relative_to(root).parts)):
                    found.add(path)
    return sorted(found)


def check(root: Path, patterns: list[str], *, today: date, max_age_days: int = 90,
          date_field: str = "dateModified", allow: tuple[str, ...] = ()
          ) -> tuple[list[Finding], list[Path]]:
    """(findings, files read). Paths in ``allow`` (relative to root) are skipped."""
    files = [p for p in find_files(root, patterns) if p.relative_to(root).as_posix() not in allow]
    findings = []
    for path in files:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        findings += check_text(path, text, today=today, max_age_days=max_age_days,
                               date_field=date_field, shown=path.relative_to(root).as_posix())
    return findings, files
