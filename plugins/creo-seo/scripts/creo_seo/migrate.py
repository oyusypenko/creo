"""Find the migrations that apply to a project and show what they would add.

A migration is a module `plugins/creo-seo/migrations/NNNN_name.py` with ID,
TITLE, applies(root) -> list of evidence paths, propose(root, **options) ->
dict and apply(proposal) -> list of files created. A migration previews first;
it creates new files only and never moves, edits or deletes a project file.
"""

from __future__ import annotations

import difflib
import importlib.util
import json
import re
import shlex
from pathlib import Path
from types import ModuleType

from . import ports, setup_adopt
from . import setup_detect as sd

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"


def load_migrations() -> list[ModuleType]:
    """Every migration, in number order."""
    out = []
    for path in sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.py")):
        spec = importlib.util.spec_from_file_location(f"creo_seo_migration_{path.stem}", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        out.append(module)
    return out


def status(root: Path) -> list[dict]:
    out = []
    for module in load_migrations():
        evidence = module.applies(Path(root))
        out.append({"id": module.ID, "title": module.TITLE, "applies": bool(evidence), "evidence": evidence})
    return out


def new_file_diff(relative: str, content: str) -> str:
    """Unified diff that adds one file."""
    lines = difflib.unified_diff([], content.splitlines(keepends=True), "/dev/null", f"b/{relative}")
    return "".join(line if line.endswith("\n") else line + "\n" for line in lines)


def propose(root: Path, **options) -> list[tuple[ModuleType, dict]]:
    """(migration, proposal) for every migration that applies."""
    return [(module, module.propose(Path(root), **options))
            for module in load_migrations() if module.applies(Path(root))]


# -- the project's own SEO tooling (migrate harness) ---------------------------
#
# Reads only: nothing is deleted, moved or edited. Each item gets one verdict:
# replace (an engine command covers it), adapter (it can serve a contract port),
# keep (project knowledge) or review (cannot tell). A file the contract names is
# never "replace".

_SCRIPT_SUFFIXES = (".py", ".sh", ".js", ".mjs", ".cjs", ".ts", ".rb")
_SCRIPT_DIRS = {"scripts", "script", "tools", "bin", "ops", "jobs", "cron", "automation",
                ".claude", "seo", "gsc", "gsc_toolkit"}
_SCRIPT_TOKEN = re.compile(r"^(seo\w*|gsc\w*|geo|bing|indexnow|sitemaps?|rank(s|ing)?|serps?|"
                           r"reindex|indexing|robots)$", re.IGNORECASE)
_ABOUT = re.compile(r"(?<![a-z])(seo|geo|gsc|search[-_ ]console|sitemaps?|indexing|indexnow)"
                    r"(?![a-z])", re.IGNORECASE)
# What the engine covers, by the name of a script.
_COVERS = (
    (r"indexnow", "indexnow ping"),
    (r"re[-_]?index|request[-_]?index", "console do console.request_indexing"),
    (r"year[-_]?staleness|freshness", "site freshness"),
    (r"robots", "site robots"),
    (r"sitemap[-_]?(check|read|valid|lint)|(check|read|valid)\w*[-_]?sitemap", "site sitemaps"),
    (r"weekly[-_]?snapshot", "weekly start and data pull"),
    (r"gsc|search[-_]?console", "data pull search_performance"),
    (r"bing", "data pull bing_performance"),
    (r"autofix[-_]?ledger", "ledger show"),
)
_PORTS = (
    ("family_counts", r"(family|page|url)s?[-_]?counts?|count[-_]?(famil|page|url)"),
    ("index_policy", r"index[-_]?policy"),
    ("live_check", r"(live|smoke|seo)[-_]?check"),
    ("outcomes", r"outcomes?|funnel|signups?|conversions?|revenue"),
    ("crawler_summary", r"crawler[-_]?(summary|logs?)"),
    ("assistant_usage", r"assistant[-_]?usage"),
    ("changed_urls", r"changed[-_]?urls?"),
)
_KNOWLEDGE = re.compile(r"rules?|facts|knowledge|brand|domain|style|guide|lint|validate|assert|"
                        r"guard|test", re.IGNORECASE)
_WORKFLOWS = (
    (r"index|sitemap|canonical|robots", "/creo-seo:audit"),
    (r"content|writer|blog|article", "/creo-seo:content"),
    (r"(?<![a-z])geo(?![a-z])|assistant|ai[-_]", "/creo-seo:geo"),
    (r"strategy|plan", "/creo-seo:strategy"),
    (r"seo|gsc|search[-_]?console", "/creo-seo:weekly and /creo-seo:audit"),
)


def _item(path: str, kind: str, verdict: str, reason: str, **more) -> dict:
    return {"path": path, "type": kind, "verdict": verdict, "reason": reason, **more}


def _named_by_contract(root: Path, contract) -> dict[str, str]:
    """Project files the contract uses, with what it uses them as."""
    if contract is None:
        return {}
    out: dict[str, str] = {}
    commands = dict(contract.data.get("adapters", {}))
    panel = (contract.source("ai_panel") or {}).get("command")
    if panel:
        commands["ai_panel"] = panel
    for port, command in commands.items():
        try:
            words = shlex.split(str(command))
        except ValueError:
            words = str(command).split()
        for word in words:
            path = contract.root / word
            if path.is_file() and path.resolve().is_relative_to(root):
                out[path.resolve().relative_to(root).as_posix()] = f"the {port} adapter"
    for role in contract.data.get("paths", {}):
        for path in contract.role_paths(role):
            if path.is_file() and path.resolve().is_relative_to(root):
                out.setdefault(path.resolve().relative_to(root).as_posix(), f"the {role} file")
    return out


def _covered(path: str) -> str | None:
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return next((command for rx, command in _COVERS if re.search(rx, stem, re.IGNORECASE)), None)


def _duplicate(path: str) -> str | None:
    """The reason of the adopt pattern table, when a path matches it."""
    return next((why for rx, why in setup_adopt._DUPLICATES if re.search(rx, path)), None)


def _port(path: str) -> str | None:
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return next((port for port, rx in _PORTS if re.search(rx, stem, re.IGNORECASE)), None)


def _is_script(path: str) -> bool:
    if not path.endswith(_SCRIPT_SUFFIXES) or sd.in_sample_dir(path):
        return False
    *folders, name = path.split("/")
    # Site source (app/sitemap.ts, a ranking component) is not tooling.
    if folders and not _SCRIPT_DIRS & set(folders):
        return False
    tokens = re.split(r"[-_.]|(?<=[a-z])(?=[A-Z])", name.rsplit(".", 1)[0])
    return (bool({"seo", "gsc", "gsc_toolkit"} & set(folders))
            or any(_SCRIPT_TOKEN.match(t) for t in tokens)
            or bool(_duplicate(path))
            or _port(path) in ("family_counts", "index_policy", "live_check"))


# Tooling lives under these folders; application code under these source roots.
# The outermost of either decides: scripts/lib is tooling, src/app/tools is not.
_TOOLING_DIRS = {"scripts", "script", "tools", "bin", "ops", "jobs", "cron", "automation", "ci",
                 ".ci", ".claude", ".github", ".gitlab", ".circleci", "gsc_toolkit"}
_SOURCE_DIRS = {"src", "app", "pages", "components", "lib", "types"}
_TEST_DIRS = {"e2e", "test", "tests", "spec", "specs", "__tests__"}
_TEST_NAME = re.compile(r"\.(spec|test|e2e)\.[a-z]+$|^test_|_test\.(py|rb)$")
_JS_SUFFIXES = (".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")
_MAX_CANDIDATES = 5


def _root_of(path: str) -> str | None:
    """"tooling", "source" or None, by the outermost folder that says."""
    for folder in path.split("/")[:-1]:
        if folder in _TOOLING_DIRS:
            return "tooling"
        if folder in _SOURCE_DIRS:
            return "source"
    return None


def _is_test(path: str) -> bool:
    *folders, name = path.split("/")
    return bool(_TEST_DIRS & set(folders) or _TEST_NAME.search(name))


def _application_imports(tree: sd.Tree) -> list[tuple[str, str]]:
    """(importing file, imported module as written, with "/" between its parts)."""
    out = []
    for path in tree.files:
        if _root_of(path) != "source" or sd.in_sample_dir(path):
            continue
        if path.endswith(_JS_SUFFIXES):
            text = tree.read(path)
            out += [(path, m) for m in re.findall(
                r"""(?:\bfrom|\bimport|\brequire)\s*\(?\s*['"]([^'"\n]+)['"]""", text)]
        elif path.endswith(".py"):
            out += [(path, m.replace(".", "/")) for m in re.findall(
                r"^\s*(?:from|import)\s+([\w.]+)", tree.read(path), re.MULTILINE)]
    return out


def _imported(path: str, imports: list[tuple[str, str]]) -> bool:
    stem = path.rsplit(".", 1)[0]
    parts = stem.split("/")
    tail = "/".join(parts[-2:])
    for importer, module in imports:
        module = re.sub(r"\.(js|mjs|cjs|ts)$", "", module)
        if module == tail or module.endswith("/" + tail):
            return True
        if module == "./" + parts[-1] and importer.rsplit("/", 1)[0] == stem.rsplit("/", 1)[0]:
            return True
    return False


def _is_site_source(path: str, imports: list[tuple[str, str]]) -> bool:
    root = _root_of(path)
    if root:
        return root == "source"
    return "/" in path and (_is_test(path) or _imported(path, imports))


def _site_item(path: str) -> dict:
    """Site source is the product: never "replace", and nothing for a person to puzzle over."""
    port, command = _port(path), _covered(path)
    more = {"site_source": True}
    if _is_test(path):
        return _item(path, "script", "keep", "site test", **more)
    if port:
        return _item(path, "script", "adapter", f"site source that holds what the {port} port "
                     "asks for: leave it and write a small wrapper that prints the port's JSON "
                     "envelope", port=port, **more)
    if command:
        return _item(path, "script", "keep", f"site source: `{command}` checks what it produces, "
                     "it does not replace it", **more)
    return _item(path, "script", "keep", "site source", **more)


def _ports_report(tree: sd.Tree, contract) -> list[dict] | None:
    """Ports with no adapter, each with files whose name fits; None without a contract."""
    if contract is None:
        return None
    files = [p for p in tree.files if p.endswith(_SCRIPT_SUFFIXES) and not sd.in_sample_dir(p)
             and not _is_test(p)]
    patterns = dict(_PORTS)
    return [{"port": port.name, "level": f"C{port.level}", "consequence": port.consequence,
             "candidates": [p for p in files if re.search(
                 patterns[port.name], p.rsplit("/", 1)[-1].rsplit(".", 1)[0],
                 re.IGNORECASE)][:_MAX_CANDIDATES]}
            for port in ports.missing(contract)]


def _script_item(path: str) -> dict:
    port, command = _port(path), _covered(path)
    if port:
        return _item(path, "script", "adapter", f"its name fits the {port} port: keep the numbers, "
                     "make it print the port's JSON envelope", port=port)
    why = _duplicate(path)
    if command:
        return _item(path, "script", "replace", f"`{command}` covers it", command=command)
    if _KNOWLEDGE.search(path.rsplit("/", 1)[-1]):
        return _item(path, "script", "keep", "a project check: the engine does not know its rules")
    if why:
        return _item(path, "script", "replace", why)
    return _item(path, "script", "review", "no engine command or port is recognised by its name")


def _front(text: str) -> dict:
    out: dict[str, str] = {}
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for line in lines[1:]:
            if line.strip() == "---":
                break
            key, colon, value = line.partition(":")
            if colon:
                out[key.strip()] = value.strip()
    return out


def _prompt_item(tree: sd.Tree, path: str) -> dict | None:
    """A skill, agent or command under .claude/ that is about SEO."""
    match = re.match(r"(?:.*/)?\.claude/(skills|agents|commands)/(.+)\.md$", path)
    if not match or (match[1] == "skills" and not path.endswith("/SKILL.md")):
        return None
    kind = match[1][:-1]
    name = path.split("/")[-2] if kind == "skill" else path.rsplit("/", 1)[-1][:-3]
    front = _front(tree.read(path))
    about_name = _ABOUT.search(name) or _ABOUT.search(front.get("name", ""))
    if not about_name and not _ABOUT.search(front.get("description", "")):
        return None
    if _KNOWLEDGE.search(name):
        return _item(path, kind, "keep", "project knowledge (rules, facts or domain checks)")
    if about_name:
        command = next((c for rx, c in _WORKFLOWS if re.search(rx, name, re.IGNORECASE)),
                       _WORKFLOWS[-1][1])
        return _item(path, kind, "replace", f"{command} covers this kind of work; move any "
                     "project rule into the local rules file first", command=command)
    return _item(path, kind, "review", "only its description mentions SEO")


def _schedule_item(tree: sd.Tree, path: str) -> dict | None:
    if sd.in_sample_dir(path) or not path.endswith((".md", ".yml", ".yaml", ".toml")):
        return None
    folder = re.search(r"(^|/)(scheduled[-_]?tasks?|schedules?)/", path)
    named = re.search(r"seo[^/]*(task|schedule|weekly|daily|cron)[^/]*$", path, re.IGNORECASE)
    if path.startswith(".github/workflows/") or not (folder or named):
        return None
    if not (_ABOUT.search(path) or (folder and setup_adopt.seo_related(tree, path))):
        return None
    return _item(path, "schedule", "replace", "`setup schedule-template` prints the schedule",
                 command="setup schedule-template")


def _caller_item(name: str, kind: str, text: str, scripts: list[dict],
                 seo_named: bool) -> dict | None:
    """A workflow or package script, judged by what it calls."""
    called = [s for s in scripts
              if re.search(rf"(?<![\w.-]){re.escape(s['path'].rsplit('/', 1)[-1])}(?![\w-])", text)]
    duplicate = _duplicate(name)
    if duplicate:
        return _item(name, kind, "replace", duplicate, command="setup schedule-template")
    if not called and not seo_named:
        return None
    listed = ", ".join(s["path"] for s in called)
    if called and all(s["verdict"] == "replace" for s in called):
        return _item(name, kind, "replace", f"calls only scripts the engine replaces: {listed}")
    if called:
        return _item(name, kind, "review", f"calls {listed}; change it when those change")
    return _item(name, kind, "review", "named for SEO but calls no recognised script")


def _package_scripts(tree: sd.Tree, scripts: list[dict]) -> list[dict]:
    out = []
    for path in tree.files:
        if path.rsplit("/", 1)[-1] != "package.json" or sd.in_sample_dir(path):
            continue
        try:
            found = json.loads(tree.read(path)).get("scripts", {})
        except (ValueError, AttributeError):
            continue
        for key, command in found.items() if isinstance(found, dict) else ():
            item = _caller_item(f"{path} scripts.{key}", "package_script", str(command), scripts,
                                bool(_ABOUT.search(key)))
            if item:
                out.append(item)
    return out


def harness(root: Path, contract=None) -> dict:
    """The project's own SEO tooling with a verdict each. Writes nothing."""
    root = Path(root).resolve()
    tree = sd.walk(root)
    imports = _application_imports(tree)
    items = [_site_item(p) if _is_site_source(p, imports) else _script_item(p)
             for p in tree.files if _is_script(p)]
    scripts = [i for i in items if not i.get("site_source")]
    for path in tree.files:
        found = _prompt_item(tree, path) or _schedule_item(tree, path)
        if found:
            items.append(found)
        if re.match(r"\.github/workflows/[^/]+\.ya?ml$", path):
            found = _caller_item(path, "workflow", tree.read(path), scripts,
                                 bool(_ABOUT.search(path)))
            if found:
                items.append(found)
    items += _package_scripts(tree, scripts)
    named = _named_by_contract(root, contract)
    for item in items:
        if item["path"] in named:
            item.pop("command", None)
            item.pop("port", None)
            item.update(verdict="keep", reason=f"the contract uses it as {named[item['path']]}")
    items.sort(key=lambda i: (i["type"], i["path"]))
    findings = [{
        "id": "harness", "catalog_id": None, "family": None, "state": "measured",
        "level": "warn" if i["verdict"] in ("replace", "adapter") else "info",
        "evidence": i["path"],
        "message": f"{i['verdict']} {i['type'].replace('_', ' ')} {i['path']}: {i['reason']}",
    } for i in items]
    return {"root": str(root), "items": items, "findings": findings,
            "ports": _ports_report(tree, contract)}


def report_lines(document: dict) -> list[str]:
    """The text form: one row per item, but kept site source as one count per folder."""
    lines, folders = [], {}
    for item in document["items"]:
        if item.get("site_source") and item["verdict"] == "keep":
            folder = item["path"].rsplit("/", 1)[0]
            folders[folder] = folders.get(folder, 0) + 1
        else:
            lines.append(f"{item['verdict']:<8} {item['type']} {item['path']}: {item['reason']}")
    lines += [f"{'keep':<8} {count} site source file(s) under {folder}/"
              for folder, count in sorted(folders.items())]
    if not document["items"]:
        lines.append("No SEO tooling of the project's own was found.")
    if document["ports"] is None:
        lines += ["", "Ports with no adapter: not read (no usable contract)"]
    elif document["ports"]:
        lines += ["", "Ports with no adapter"]
        for port in document["ports"]:
            found = ", ".join(port["candidates"])
            lines.append(f"  {port['port']}: {port['consequence']}")
            lines.append(f"    candidates by name: {found}" if found else "    no candidate found")
    return lines
