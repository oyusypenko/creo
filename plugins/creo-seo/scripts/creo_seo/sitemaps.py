"""Read a sitemap or sitemap index.

Rules enforced:

* an index is followed at most ``max_depth`` levels below the root
* gzip bodies are recognised by their magic bytes and size-capped
* XML namespaces are ignored; only <url><loc> and <sitemap><loc> count
* DTD and entity declarations are refused
* the URL count and the number of sitemap files are capped
* a file that could not be read is reported in ``children``, never skipped
"""

from __future__ import annotations

import gzip
import io
import zlib
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field

MAX_SITEMAPS = 1_000
MAX_BYTES = 50 * 1024 * 1024  # protocol limit, uncompressed
PROTOCOL_URLS = 50_000  # protocol limit per file


class SitemapFetchError(Exception):
    """The fetcher could not give a body. ``status`` is the HTTP status, if any."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


@dataclass
class Entry:
    loc: str
    lastmod: str | None
    sitemap: str


@dataclass
class ChildStatus:
    """One sitemap file, the root included."""

    url: str
    status: int | None
    count: int = 0
    error: str | None = None
    kind: str | None = None  # "index" | "urlset"
    depth: int = 0


@dataclass
class SitemapResult:
    urls: list[Entry] = field(default_factory=list)  # first entry of each loc
    children: list[ChildStatus] = field(default_factory=list)
    truncated: bool = False
    duplicates: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(child.error for child in self.children)


def _decompress(body: bytes) -> bytes:
    if body[:2] == b"\x1f\x8b":
        with gzip.GzipFile(fileobj=io.BytesIO(body)) as handle:
            body = handle.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError("sitemap larger than the size cap")
    return body


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_document(body: bytes) -> tuple[str, list[tuple[str, str | None]]]:
    """("index" | "urlset", [(loc, lastmod), ...]) for one document."""
    data = _decompress(body)
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data:
        raise ValueError("DTD or entity declarations are not allowed in a sitemap")
    root = ET.fromstring(data)
    name = _local(root.tag)
    if name not in ("urlset", "sitemapindex"):
        raise ValueError(f"not a sitemap (root element <{name}>)")
    wanted = "url" if name == "urlset" else "sitemap"
    found = []
    for entry in root:
        if _local(entry.tag) != wanted:
            continue
        values = {_local(c.tag): (c.text or "").strip() for c in entry}
        if values.get("loc"):
            found.append((values["loc"], values.get("lastmod") or None))
    return ("urlset" if name == "urlset" else "index"), found


def read(url: str, fetcher: Callable[[str], bytes], *, max_depth: int = 3,
         max_urls: int = 50_000) -> SitemapResult:
    """Read everything under ``url``. Never raises for bad input or a failed fetch."""
    result = SitemapResult()
    seen_urls: set[str] = set()
    seen_maps = {url}
    queue: list[tuple[str, int]] = [(url, 0)]
    while queue:
        current, depth = queue.pop(0)
        if len(result.children) >= MAX_SITEMAPS:
            result.truncated = True
            break
        child = ChildStatus(current, None, depth=depth)
        result.children.append(child)
        try:
            body = fetcher(current)
            child.status = 200
            child.kind, found = parse_document(body)
        except SitemapFetchError as exc:
            child.status, child.error = exc.status, str(exc)
            continue
        except (OSError, ValueError, EOFError, zlib.error, ET.ParseError) as exc:
            child.error = str(exc) or type(exc).__name__
            continue
        child.count = len(found)
        if child.kind == "index":
            if depth >= max_depth:
                child.error = f"sitemap index deeper than {max_depth}"
                continue
            for loc, _ in found:
                if loc not in seen_maps:
                    seen_maps.add(loc)
                    queue.append((loc, depth + 1))
            continue
        for loc, lastmod in found:
            if loc in seen_urls:
                result.duplicates.append(loc)
            elif len(result.urls) >= max_urls:
                result.truncated = True
                return result
            else:
                seen_urls.add(loc)
                result.urls.append(Entry(loc, lastmod, current))
    return result
