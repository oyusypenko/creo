"""Read a project tree and say what is in it, with the file that shows it.

Rules this module holds:
- read only, no network, no subprocess;
- a file whose name starts with ".env" is never listed and never opened, and
  neither is a key or credential file, also when reached through a link;
- the walk skips dependency, build and version-control folders and is capped;
- every item carries the evidence path; "unknown" is a valid answer.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILES = 20_000
MAX_DEPTH = 12
MAX_BYTES = 512_000

SKIP_DIRS = frozenset({
    "node_modules", ".git", ".hg", ".svn", ".next", ".nuxt", ".svelte-kit", ".astro", ".output",
    ".cache", ".turbo", ".vercel", ".wrangler", "dist", "build", "out", "coverage", "target",
    "vendor", "venv", ".venv", "__pycache__", ".pytest_cache", ".idea", ".ssh",
})
# Sample data inside a repository is not the project's own site or SEO state.
SAMPLE_DIRS = frozenset({"fixtures", "__fixtures__", "testdata", "__tests__", "tests", "test",
                         "examples"})

_SECRET_NAME = re.compile(
    r"^\.env|\.(pem|key|p12|pfx|keystore)$|^id_(rsa|ed25519|ecdsa)|"
    r"(^|[-_.])(credentials?|secrets?|service[-_]?account)([-_.][^/]*)?\.(json|ya?ml|toml|env|txt)$|"
    r"^\.(npmrc|netrc|pypirc)$", re.IGNORECASE)


def forbidden_name(name: str) -> bool:
    """True for a file the engine must never open."""
    return bool(_SECRET_NAME.search(name))


@dataclass
class Tree:
    """The files of one project as relative POSIX paths."""

    root: Path
    files: list[str] = field(default_factory=list)
    dirs: set[str] = field(default_factory=set)
    truncated: bool = False

    def read(self, relative: str) -> str:
        return read_text(self.root, relative)

    def has(self, relative: str) -> bool:
        return relative in self._index

    def __post_init__(self):
        self._index = set(self.files)

    def named(self, *names: str) -> list[str]:
        return [f for f in self.files if f.rsplit("/", 1)[-1] in names]

    def matching(self, pattern: str) -> list[str]:
        rx = re.compile(pattern, re.IGNORECASE)
        return [f for f in self.files if rx.search(f)]


def read_text(root: Path, relative: str) -> str:
    """Up to MAX_BYTES of a project file; "" when refused or unreadable."""
    path = Path(root) / relative
    if forbidden_name(path.name):
        return ""
    try:
        real = path.resolve()
        if forbidden_name(real.name) or not real.is_relative_to(Path(root).resolve()):
            return ""
        if not real.is_file():
            return ""
        with open(real, "rb") as handle:
            return handle.read(MAX_BYTES).decode("utf-8", errors="replace")
    except OSError:
        return ""


def walk(root: Path) -> Tree:
    """List the project's files, skipping dependency and build folders."""
    root = Path(root).resolve()
    files: list[str] = []
    dirs: set[str] = set()
    truncated = False
    for current, names, filenames in os.walk(root, followlinks=False):
        base = Path(current).relative_to(root).as_posix()
        base = "" if base == "." else base + "/"
        keep = []
        for name in sorted(names):
            if name in SKIP_DIRS or (base == ".claude/" and name == "worktrees"):
                continue
            if os.path.exists(os.path.join(current, name, "pyvenv.cfg")):
                continue
            if base.count("/") >= MAX_DEPTH:
                truncated = True
                continue
            keep.append(name)
            dirs.add(base + name)
        names[:] = keep
        for name in sorted(filenames):
            if forbidden_name(name):
                continue
            if len(files) >= MAX_FILES:
                truncated = True
                break
            files.append(base + name)
    return Tree(root, files, dirs, truncated)


def in_sample_dir(relative: str) -> bool:
    return any(part in SAMPLE_DIRS for part in relative.split("/")[:-1])


def _item(value, evidence: str, **more) -> dict:
    return {"value": value, "evidence": evidence, **more}


def _basename(relative: str) -> str:
    return relative.rsplit("/", 1)[-1]


def _parent(relative: str) -> str:
    return relative.rsplit("/", 1)[0] + "/" if "/" in relative else ""


# ---------------------------------------------------------------- manifests

def _json(text: str) -> dict:
    try:
        data = json.loads(text)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def dependencies(tree: Tree) -> list[tuple[str, str]]:
    """(package name, manifest path) from every manifest in the tree."""
    found: list[tuple[str, str]] = []
    for path in tree.files:
        if in_sample_dir(path):
            continue
        name = _basename(path)
        if name in ("package.json", "composer.json"):
            data = _json(tree.read(path))
            for key in ("dependencies", "devDependencies", "require", "require-dev"):
                if isinstance(data.get(key), dict):
                    found += [(dep.lower(), path) for dep in data[key]]
        elif re.fullmatch(r"requirements[\w.-]*\.txt", name):
            for line in tree.read(path).splitlines():
                match = re.match(r"\s*([A-Za-z0-9_.-]+)", line)
                if match:
                    found.append((match[1].lower(), path))
        elif name == "pyproject.toml":
            found += [(m.lower(), path) for m in re.findall(
                r"""^\s*["']?([A-Za-z0-9_-]+)(?:\[[\w,-]*\])?\s*(?:[<>=~!^;]|["']\s*,|\s*=\s*["'{])""",
                tree.read(path), re.MULTILINE)]
        elif name == "Gemfile":
            found += [(m.lower(), path) for m in re.findall(
                r"""^\s*gem\s+["']([\w.-]+)["']""", tree.read(path), re.MULTILINE)]
    return found


# ---------------------------------------------------------------- stack

_FRAMEWORK_DEPS = (
    ("next", "next"), ("astro", "astro"), ("@remix-run/react", "remix"), ("@remix-run/node", "remix"),
    ("nuxt", "nuxt"), ("@sveltejs/kit", "sveltekit"), ("django", "django"), ("rails", "rails"),
    ("laravel/framework", "laravel"),
)
_FRAMEWORK_FILES = (
    (r"next\.config\.\w+", "next"), (r"astro\.config\.\w+", "astro"), (r"remix\.config\.\w+", "remix"),
    (r"nuxt\.config\.\w+", "nuxt"), (r"svelte\.config\.\w+", "sveltekit"), (r"manage\.py", "django"),
    (r"config\.ru", "rails"), (r"artisan", "laravel"),
)


def _apps(tree: Tree, deps: list[tuple[str, str]]) -> list[dict]:
    """One entry per (folder, framework)."""
    seen: dict[tuple[str, str], str] = {}
    for dep, path in deps:
        for wanted, framework in _FRAMEWORK_DEPS:
            if dep == wanted:
                seen.setdefault((_parent(path), framework), path)
    for path in tree.files:
        if in_sample_dir(path):
            continue
        for pattern, framework in _FRAMEWORK_FILES:
            if re.fullmatch(pattern, _basename(path)):
                seen.setdefault((_parent(path), framework), path)
    return [{"dir": folder or ".", "framework": framework, "evidence": evidence}
            for (folder, framework), evidence in sorted(seen.items())]


def _monorepo(tree: Tree, apps: list[dict]) -> dict:
    evidence = [f for f in ("pnpm-workspace.yaml", "turbo.json", "nx.json", "lerna.json") if tree.has(f)]
    if tree.has("package.json") and "workspaces" in _json(tree.read("package.json")):
        evidence.append("package.json")
    folders = sorted({a["dir"] for a in apps})
    return {"value": bool(evidence) or len(folders) > 1, "apps": folders, "evidence": evidence}


# ---------------------------------------------------------------- routes

def _segments(parts: list[str]) -> list[str]:
    return [p for p in parts if p and not (p.startswith("(") and p.endswith(")"))]


def _route_from_folder(parts: list[str]) -> list[str] | None:
    """Segments for folder routers; None for private, slot and intercepting folders."""
    if any(p.startswith(("_", "@", "(.")) for p in parts):
        return None
    return _segments(parts)


def _route_from_file(parts: list[str]) -> list[str] | None:
    """Segments for file routers: index is the folder itself."""
    if not parts or any(p.startswith("_") for p in parts):
        return None
    if parts[0] == "api" or parts[-1] in ("404", "500", "error"):
        return None
    return _segments(parts[:-1] if parts[-1] == "index" else parts)


def _route_from_remix(relative: str) -> list[str] | None:
    """Flat route names: "." separates segments, "$x" is dynamic, "_x" is pathless."""
    stem = re.sub(r"\.(tsx|jsx|ts|js|mdx)$", "", relative)
    stem = re.sub(r"/(route|index)$", "", stem)
    out = []
    for part in re.split(r"[./]", stem):
        if part.startswith("_"):
            continue
        optional = part.startswith("(") and part.endswith(")")
        part = part.strip("()").rstrip("_")
        if part == "$":
            out.append("[...splat]")
        elif part.startswith("$"):
            out.append(f"[[{part[1:]}]]" if optional else f"[{part[1:]}]")
        elif part and part != "index":
            out.append(part)
    return out


def _routes_of(tree: Tree, app: dict) -> list[tuple[list[str], str, str]]:
    """(segments, file, router) for one app."""
    base = "" if app["dir"] == "." else app["dir"]
    framework = app["framework"]
    out = []
    for path in tree.files:
        if not path.startswith(base) or in_sample_dir(path[len(base):]):
            continue
        rel = path[len(base):]
        if rel.startswith("src/"):
            rel = rel[4:]
        parts = rel.split("/")
        segments, router = None, "file"
        if framework == "next" and parts[0] == "app" and re.fullmatch(r"page\.(tsx|jsx|ts|js|mdx)", parts[-1]):
            segments, router = _route_from_folder(parts[1:-1]), "app"
        elif framework == "next" and parts[0] == "pages" and re.search(r"\.(tsx|jsx|ts|js|mdx)$", rel):
            stem = re.sub(r"\.\w+$", "", parts[-1])
            if not re.search(r"\.(test|spec|d)$", stem):
                segments, router = _route_from_file(parts[1:-1] + [stem]), "pages"
        elif framework == "astro" and parts[0] == "pages" and re.search(r"\.(astro|md|mdx|html)$", rel):
            segments = _route_from_file(parts[1:-1] + [re.sub(r"\.\w+$", "", parts[-1])])
        elif framework == "nuxt" and rel.endswith(".vue"):
            inner = parts[1:] if parts[0] == "app" else parts
            if inner and inner[0] == "pages":
                segments = _route_from_file(inner[1:-1] + [inner[-1][:-4]])
        elif framework == "sveltekit" and parts[0] == "routes" and re.fullmatch(r"\+page(@[\w()-]*)?\.(svelte|md|svx)", parts[-1]):
            segments = _segments(parts[1:-1])
        elif framework == "remix" and parts[:2] == ["app", "routes"] and re.search(r"\.(tsx|jsx|ts|js|mdx)$", rel):
            inner = "/".join(parts[2:])
            if len(parts) == 3 or re.fullmatch(r"(route|index)\.\w+", parts[-1]):
                segments = _route_from_remix(inner)
        if segments is not None:
            out.append((segments, path, router))
    return out


def _static_routes(tree: Tree) -> list[tuple[list[str], str, str]]:
    pages = [f for f in tree.files if f.endswith(".html") and not in_sample_dir(f)]
    roots = [f[:-len("index.html")] for f in pages if _basename(f) == "index.html"]
    top = min(roots, key=lambda r: (r.count("/"), len(r)), default="")
    out = []
    for path in pages:
        if not path.startswith(top):
            continue
        parts = path[len(top):].split("/")
        parts[-1] = parts[-1][:-5]
        if parts[-1] == "index":
            parts = parts[:-1]
        out.append((parts, path, "static"))
    return out


def _is_dynamic(segment: str) -> bool:
    return "[" in segment


def route_inventory(tree: Tree, apps: list[dict]) -> list[dict]:
    raw = []
    for app in apps:
        raw += [(app["dir"], *route) for route in _routes_of(tree, app)]
    if not apps:
        raw = [(".", *route) for route in _static_routes(tree)]
    return [{"path": "/" + "/".join(segments), "segments": segments, "file": path, "app": app,
             "router": router, "dynamic": any(_is_dynamic(s) for s in segments)}
            for app, segments, path, router in raw]


# ---------------------------------------------------------------- locales

_LOCALE = r"[a-z]{2}(?:[-_][A-Za-z]{2,4})?"
_LOCALE_DIRS = re.compile(
    rf"(?:^|/)(?:config/locales|public/locales|locales|messages|i18n|lang|locale)/({_LOCALE})"
    r"(?:/|\.(?:json|ya?ml|po|ts|js|php)$)")


_LANGUAGES = frozenset("ar bg cs da de el en es et fi fr he hi hr hu id it ja ko lt lv nl no pl pt ro ru "
                       "sk sl sr sv th tr uk vi zh".split())


def _static_locales(routes: list[dict]) -> list[dict]:
    """Top folders of a static site that are named by a language code."""
    return [_item(r["segments"][0], r["file"]) for r in routes
            if len(r["segments"]) == 1 and r["segments"][0] in _LANGUAGES and r["file"].endswith("index.html")]


def find_locales(tree: Tree) -> list[dict]:
    found: dict[str, str] = {}

    def add(code: str, evidence: str) -> None:
        found.setdefault(code.replace("_", "-"), evidence)

    configs = tree.matching(r"(^|/)(next|astro|nuxt|svelte)\.config\.\w+$|(^|/)i18n[\w.-]*\.(ts|js|mjs|json)$"
                            r"|(^|/)middleware\.(ts|js)$|(^|/)settings\.py$")
    for path in configs:
        if in_sample_dir(path):
            continue
        text = tree.read(path)
        for block in re.findall(r"""\blocales["']?\s*[:=]\s*\[([^\]]*)\]""", text):
            for code in re.findall(rf"""["']({_LOCALE})["']""", block):
                add(code, path)
        if path.endswith("settings.py"):
            block = re.search(r"LANGUAGES\s*=\s*[\[(](.*?)[\])]\s*$", text, re.DOTALL | re.MULTILINE)
            for code in re.findall(rf"""\(\s*["']({_LOCALE})["']""", block[1] if block else ""):
                add(code, path)
    for path in tree.files:
        match = _LOCALE_DIRS.search(path)
        if match and not in_sample_dir(path):
            add(match[1], path)
    return [_item(code, evidence) for code, evidence in sorted(found.items())]


# ---------------------------------------------------------------- families

_LOCALE_PARAM = re.compile(r"^\[{1,2}(?:\.\.\.)?(locale|lang|lng|language)\]{1,2}$", re.IGNORECASE)
_KINDS = (
    ("content", {"blog", "guides", "guide", "articles", "docs", "news", "learn", "posts", "help", "glossary"}),
    ("tool", {"tools", "tool", "calculator", "calculators", "generator", "checker"}),
    ("listing", {"category", "categories", "tags", "tag", "collections", "browse", "locations", "search",
                 "topics"}),
)


def _regex_text(text: str) -> str:
    return re.sub(r"([.^$*+?{}\[\]\\|()])", r"\\\1", text)


def _segment_regex(segment: str) -> str:
    if re.fullmatch(r"\[\[\.\.\..+\]\]", segment):
        return "(?:/.*)?"
    if re.fullmatch(r"\[\[[^\]]+\]\]", segment):
        return "(?:/[^/]+)?"
    if re.fullmatch(r"\[\.\.\..+\]", segment):
        return "/.+"
    pieces = re.split(r"(\[[^\]]+\])", segment)
    return "/" + "".join("[^/]+" if p.startswith("[") else _regex_text(p) for p in pieces)


def route_pattern(segments: list[str], locales: list[str], localised: bool) -> str:
    """Anchored regular expression over the URL path, trailing slash optional."""
    prefix = ""
    if localised:
        codes = "|".join(locales) if locales else r"[a-z]{2}(?:-[A-Za-z]{2})?"
        prefix = f"(?:/(?:{codes}))?"
    return "^" + prefix + "".join(_segment_regex(s) for s in segments) + "/?$"


def _split_locale(segments: list[str], locales: list[str]) -> tuple[list[str], bool]:
    if segments and (_LOCALE_PARAM.match(segments[0]) or segments[0] in locales):
        return segments[1:], True
    return segments, False


def _kind(static: list[str], is_parent: bool) -> str:
    words = {s.lower() for s in static}
    for kind, names in _KINDS:
        if words & names:
            return kind
    return "hub" if is_parent else "record"


def propose_families(routes: list[dict], locales: list[str]) -> list[dict]:
    """One proposal per dynamic route template. Every proposal is to confirm."""
    grouped: dict[tuple, dict] = {}
    for route in routes:
        segments, localised = _split_locale(route["segments"], locales)
        if not any(_is_dynamic(s) for s in segments):
            continue
        entry = grouped.setdefault(tuple(segments), {"files": [], "localised": False})
        entry["files"].append(route["file"])
        entry["localised"] = entry["localised"] or localised
    out, used = [], set()
    ordered = sorted(grouped, key=lambda s: (-sum(not _is_dynamic(p) for p in s), -len(s), s))
    for segments in ordered:
        static = [s for s in segments if not _is_dynamic(s)]
        is_parent = any(len(other) > len(segments) and other[:len(segments)] == segments for other in grouped)
        base = re.sub(r"[^A-Za-z0-9_-]+", "-", "-".join(static)).strip("-_") or "root"
        identifier, number = base, 1
        while identifier in used:
            number += 1
            identifier = f"{base}-{number}"
        used.add(identifier)
        entry = grouped[segments]
        family = {"id": identifier, "kind": _kind(static, is_parent),
                  "pattern": route_pattern(list(segments), locales, entry["localised"]),
                  "route": "/" + "/".join(segments), "evidence": sorted(set(entry["files"]))[0],
                  "conversion_page": bool(_CONVERSION.search("/".join(static))), "status": "to confirm"}
        if not static:
            family["warning"] = "broad pattern with no fixed segment; keep it after the other families"
        out.append(family)
    return out


# ---------------------------------------------------------------- hosts

_HOST_SOURCES = (
    (r"(^|/)CNAME$", 0),
    (r"(^|/)robots\.(txt|ts|js)$", 1),
    (r"(^|/)(next|astro|nuxt|svelte|vite|remix|gatsby|next-sitemap)[.\w-]*\.config\.\w+$", 1),
    (r"(^|/)(sitemap[\w.-]*\.(xml|ts|js)|sitemaps?\.py|sitemap\.rb)$", 2),
    (r"(^|/)(wrangler\.(toml|jsonc?)|vercel\.json|netlify\.toml)$", 2),
    (r"(^|/)(package\.json|settings\.py|production\.rb|config/app\.php)$", 3),
)
_URL_HOST = re.compile(r"""https?://([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)""")
_HOST_KEY = re.compile(r"""(?:\bpattern|\bzone_name|\bcustom_domain|\bALLOWED_HOSTS)\b[^\n]*?["']([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)""")
_THIRD_PARTY = re.compile(
    r"(^|\.)(w3\.org|schema\.org|sitemaps\.org|github(usercontent)?\.com|github\.io|npmjs\.(com|org)|"
    r"google(apis|tagmanager|-analytics|usercontent)?\.com|gstatic\.com|cloudflare\.com|vercel\.com|"
    r"netlify\.com|nextjs\.org|nodejs\.org|mozilla\.org|astro\.build|nuxt\.com|svelte\.dev|remix\.run|"
    r"schemastore\.org|json-schema\.org|facebook\.com|twitter\.com|x\.com|linkedin\.com|youtube\.com)$")


def legacy_hints(tree: Tree) -> dict:
    """Values written by earlier versions of this toolkit, with their evidence."""
    out: dict = {}
    config = ".claude/project-config.md"
    if tree.has(config):
        text = tree.read(config)
        for key in ("project_id", "project_url", "locales", "reports_path"):
            match = re.search(rf"""^[ \t>*-]*{key}["'`*]*[ \t]*[:=][ \t]*(.+)$""", text, re.MULTILINE)
            if match:
                out[key] = _item(match[1].split(" #")[0].strip().strip("\"'`"), config)
    for path in tree.named("seo-site-config.json"):
        data = _json(tree.read(path))
        if isinstance(data.get("target_domain"), str):
            out.setdefault("target_domain", _item(data["target_domain"], path))
        if isinstance(data.get("known_locales"), list):
            out.setdefault("known_locales", _item(data["known_locales"], path))
    return out


def find_hosts(tree: Tree) -> list[dict]:
    """Candidate site hosts, strongest evidence first."""
    ranked: dict[str, tuple[int, str]] = {}

    def add(host: str, rank: int, evidence: str) -> None:
        host = host.lower().strip(".")
        if _THIRD_PARTY.search(host) or host.endswith((".localhost", ".local")) \
                or re.fullmatch(r"[\d.]+", host) or "." not in host:
            return
        if host not in ranked or rank < ranked[host][0]:
            ranked[host] = (rank, evidence)

    hints = legacy_hints(tree)
    for key in ("project_url", "target_domain"):
        if key in hints:
            value = hints[key]["value"]
            add(re.sub(r"^https?://", "", value).split("/")[0].split(":")[0], 0, hints[key]["evidence"])
    for path in tree.files:
        if in_sample_dir(path):
            continue
        for pattern, rank in _HOST_SOURCES:
            if not re.search(pattern, path):
                continue
            text = tree.read(path)
            if path.endswith("CNAME"):
                add(text.strip().split("\n")[0], rank, path)
            elif path.endswith("package.json"):
                homepage = _json(text).get("homepage")
                match = _URL_HOST.match(homepage) if isinstance(homepage, str) else None
                if match:
                    add(match[1], rank, path)
            else:
                for host in _URL_HOST.findall(text) + _HOST_KEY.findall(text):
                    add(host, rank, path)
            break
    return [_item(host, evidence, rank=rank)
            for host, (rank, evidence) in sorted(ranked.items(), key=lambda i: (i[1][0], i[0]))]


# ---------------------------------------------------------------- other signals

_CONVERSION = re.compile(
    r"(^|[/_.-])(sign[-_]?up|register|registration|checkout|pricing|plans|contact|demo|book[-_]demo|"
    r"subscribe|waitlist|get[-_]started|trial|quote)($|[/_.-])", re.IGNORECASE)
_CODE = re.compile(r"\.(tsx|jsx|ts|js|mjs|astro|vue|svelte|py|rb|php|html)$")


def find_conversion_points(tree: Tree, routes: list[dict]) -> list[dict]:
    out, seen = [], set()
    for route in routes:
        if _CONVERSION.search(route["path"]):
            out.append(_item(route["path"], route["file"], source="route"))
            seen.add(route["file"])
    for path in tree.files:
        if path not in seen and _CODE.search(path) and _CONVERSION.search(path) and not in_sample_dir(path) \
                and not re.search(r"\.(test|spec)\.", path):
            out.append(_item(_basename(path), path, source="file"))
    return out[:50]


_ANALYTICS = (
    ("product analytics", r"^(posthog(-js|-node|-python|-ruby)?|mixpanel(-browser)?|amplitude(-js)?|@amplitude/.+|@heap/.+|heap-api)$"),
    ("web analytics", r"^(plausible-tracker|next-plausible|fathom-client|@vercel/analytics|react-ga4?|ga-4-react|matomo.*|@umami/.+|ahoy_matey|@analytics/google-analytics)$"),
    ("tag manager", r"^(react-gtm-module|@next/third-parties|vue-gtm|@gtm-support/.+)$"),
    ("customer data platform", r"^(@segment/.+|analytics-node|segment-analytics-python|@rudderstack/.+|rudder-sdk-js)$"),
    ("session replay", r"^(@hotjar/browser|react-hotjar|logrocket|@fullstory/.+|@microsoft/clarity)$"),
    ("advertising pixel", r"^(react-facebook-pixel|react-linkedin-insight)$"),
)


def find_analytics(tree: Tree, deps: list[tuple[str, str]]) -> list[dict]:
    out, seen = [], set()
    for dep, path in deps:
        for category, pattern in _ANALYTICS:
            if re.match(pattern, dep) and (category, dep) not in seen:
                seen.add((category, dep))
                out.append({"category": category, "package": dep, "evidence": path})
    markup = tree.matching(r"(^|/)(layout|_app|_document|app|index|base|application)[\w.]*\."
                           r"(tsx|jsx|astro|vue|svelte|html|erb|php)$")
    for path in markup[:200]:
        if not in_sample_dir(path) and "googletagmanager.com" in tree.read(path):
            out.append({"category": "tag manager", "package": "script tag", "evidence": path})
    return out


def find_sources(tree: Tree) -> dict:
    """Code and files that produce the sitemap, robots rules and structured data."""
    code = [f for f in tree.files if not in_sample_dir(f)]
    sitemap = [f for f in code if re.search(r"(^|/)(sitemap[\w.-]*\.(xml|ts|js|py|rb|php)|next-sitemap\.config\.\w+)$", f)
               or re.search(r"(^|/)sitemap[\w.-]*/(route|\+server)\.(ts|js)$", f)]
    robots = [f for f in code if re.search(r"(^|/)robots\.(txt|ts|js|py)$|(^|/)robots\.txt/(route|\+server)\.(ts|js)$", f)]
    schema = [f for f in code if _CODE.search(f) and re.search(r"(json[-_]?ld|structured[-_]?data|schema[-_]?org)", f, re.IGNORECASE)]
    scanned = [f for f in code if _CODE.search(f) and f not in schema]
    for path in scanned[:1500]:
        if len(schema) >= 30:
            break
        if "application/ld+json" in tree.read(path):
            schema.append(path)
    return {"sitemap_sources": sitemap[:50], "robots_sources": robots[:20], "structured_data": schema[:30]}


def find_hosting(tree: Tree) -> list[dict]:
    rules = (("edge worker", r"(^|/)wrangler\.(toml|jsonc?)$|(^|/)serverless\.ya?ml$|(^|/)netlify/edge-functions/"),
             ("container", r"(^|/)(Dockerfile[\w.-]*|(docker-)?compose[\w.-]*\.ya?ml)$"),
             ("hosting platform", r"(^|/)(vercel\.json|netlify\.toml|fly\.toml|render\.yaml|railway\.(json|toml)|Procfile)$"))
    return [{"category": category, "evidence": path}
            for category, pattern in rules for path in tree.matching(pattern)[:10] if not in_sample_dir(path)]


def find_workflows(tree: Tree) -> list[dict]:
    out = []
    for path in tree.matching(r"^\.github/workflows/[^/]+\.ya?ml$"):
        text = tree.read(path)
        crons = re.findall(r"""^\s*-\s*cron:\s*["']?([^"'\n#]+)""", text, re.MULTILINE)
        if crons:
            out.append({"evidence": path, "cron": [c.strip() for c in crons]})
    return out


def find_assistant_surface(tree: Tree, deps: list[tuple[str, str]]) -> list[dict]:
    out = [_item("MCP server library", path) for dep, path in deps
           if dep in ("@modelcontextprotocol/sdk", "mcp", "fastmcp")]
    for folder in sorted(tree.dirs):
        if not in_sample_dir(folder + "/x") and not folder.startswith(".") \
                and re.search(r"(^|/)(mcp|mcp[-_]server|public[-_]api|api/public)$", folder):
            out.append(_item("assistant or public API folder", folder))
    return out


def suggest_modules(locales: list, hosting: list, surface: list) -> list[dict]:
    out = []
    if len(locales) > 1:
        out.append({"module": "locales", "evidence": locales[0]["evidence"]})
    edge = next((h for h in hosting if h["category"] in ("edge worker", "container")), None)
    if edge:
        out.append({"module": "edge", "evidence": edge["evidence"]})
    if surface:
        out.append({"module": "assistant-surface", "evidence": surface[0]["evidence"]})
    return out


def base_branch(root: Path) -> dict:
    """The default branch read from the git folder; a guess is marked as one."""
    git = Path(root) / ".git"
    try:
        if git.is_file():
            git = (Path(root) / git.read_text().split(":", 1)[1].strip()).resolve()
            common = git / "commondir"
            if common.is_file():
                git = (git / common.read_text().strip()).resolve()
        head = git / "refs" / "remotes" / "origin" / "HEAD"
        if head.is_file():
            return _item(head.read_text().strip().rsplit("/", 1)[-1], ".git/refs/remotes/origin/HEAD")
        for name in ("main", "master", "dev"):
            if (git / "refs" / "heads" / name).is_file():
                return _item(name, f".git/refs/heads/{name}")
    except (OSError, IndexError, UnicodeDecodeError):
        pass
    return _item("main", "", guess=True)


def detect(root: Path, tree: Tree | None = None) -> dict:
    """Everything setup can learn from the files of one project."""
    tree = tree or walk(root)
    deps = dependencies(tree)
    apps = _apps(tree, deps)
    routes = route_inventory(tree, apps)
    static = not apps and bool(routes)
    locales = find_locales(tree)
    if static and not locales:
        locales = _static_locales(routes)
    codes = [item["value"] for item in locales]
    hosting = find_hosting(tree)
    surface = find_assistant_surface(tree, deps)
    frameworks = sorted({a["framework"] for a in apps})
    notes = []
    for framework in ("django", "rails", "laravel"):
        if framework in frameworks:
            notes.append(f"{framework} routes are declared in code; no route inventory is read from files")
    for app in apps:
        app["routers"] = sorted({r["router"] for r in routes if r["app"] == app["dir"]})
    return {
        "root": str(tree.root),
        "stack": {
            "framework": frameworks[0] if len(frameworks) == 1 else
                         ("multiple" if frameworks else ("static" if static else "unknown")),
            "apps": apps,
            "monorepo": _monorepo(tree, apps),
        },
        "hosts": find_hosts(tree),
        "locales": locales,
        "base_branch": base_branch(tree.root),
        "routes": [{k: v for k, v in r.items() if k != "segments"} for r in routes],
        "families": propose_families(routes, codes),
        **find_sources(tree),
        "conversion_points": find_conversion_points(tree, routes),
        "analytics": find_analytics(tree, deps),
        "hosting": hosting,
        "scheduled_workflows": find_workflows(tree),
        "assistant_surface": surface,
        "module_suggestions": suggest_modules(locales, hosting, surface),
        "truncated": tree.truncated,
        "notes": notes,
    }


def toml_string(text: str) -> str:
    """A TOML basic string."""
    return json.dumps(str(text), ensure_ascii=False).replace("\x7f", "\\u007f")


def toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(v) for v in value) + "]"
    return toml_string(value)
