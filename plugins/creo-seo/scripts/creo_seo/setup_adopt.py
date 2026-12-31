"""Map the SEO files a project already has to the roles of a contract.

Rules this module holds:
- nothing is moved or edited; `write` creates only the contract (and, when
  asked, the pointer file) and refuses when either exists;
- a role is mapped only when the file there can be used as it is, so that the
  written contract passes doctor;
- free-text go-aheads are quoted for a human; they never become approvals here.
"""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
import tomllib
from datetime import datetime, timezone
from pathlib import Path

from . import contract as contract_module
from . import setup_detect as sd

FILE_ROLES = ("plan", "action_plan", "history", "as_built", "run_record", "facts", "local_rules", "approvals",
              "prompt_panel")
DIRECTORY_ROLES = ("runs_dir", "ledgers_dir", "drafts_dir", "upstream_outbox")
ROLES = contract_module.ROLES
TEMPLATES = Path(__file__).resolve().parents[2] / "templates"

_SEO_PATH = re.compile(r"(^|[/_.-])(seo|geo|gsc|indexing|search[-_]console)([/_.-]|$)", re.IGNORECASE)
_SEO_TEXT = re.compile(r"\b(SEO|sitemap|Search Console|impressions|indexing|canonical|robots\.txt)\b",
                       re.IGNORECASE)
_EXPORT_DIRS = re.compile(r"(^|/)(gsc-exports|exports|output)(/|$)", re.IGNORECASE)
_DATE_IN_NAME = re.compile(r"(\d{4})-?(\d{2})-?(\d{2})")

# Role: (file stem pattern, score)
_DOC_NAMES = {
    "plan": ((r"^(seo[-_])?plan$", 6), (r"^seo[-_]plan[-_]?\d*", 5), (r"^(?!.*action[-_]?plan).*(plan|roadmap|backlog|queue)", 3)),
    "action_plan": ((r"^(seo[-_])?action[-_]?plan$", 6), (r"action[-_]?plan", 4)),
    "history": ((r"^(seo[-_])?(history|changelog)$", 6), (r"(history|changelog|journal|change[-_]?log)", 4),
                (r"(^|[-_])log$", 2)),
    "as_built": ((r"(as[-_]?built|how[-_]it[-_]works)", 6), (r"^(readme|index)$", 4),
                 (r"(indexing|architecture)", 3)),
    "facts": ((r"^(seo[-_])?facts$", 6), (r"(facts|claims)", 4)),
    "local_rules": ((r"^(seo[-_])?rules$", 6), (r"page[-_]seo[-_]rules|seo[-_]page[-_]rule", 5),
                    (r"rules", 3)),
}
_DIR_NAMES = {
    "runs_dir": r"^(runs|weekly|rank[-_]history|snapshots|seo[-_]reports|evidence)$",
    "ledgers_dir": r"^ledgers?$",
    "drafts_dir": r"^(drafts|outreach)$",
    "upstream_outbox": r"^(upstream|outbox)$",
}


def seo_related(tree: sd.Tree, path: str) -> bool:
    """The path names SEO, or the file is about it."""
    if _SEO_PATH.search(path):
        return True
    if not path.endswith(".md"):
        return False
    return len(_SEO_TEXT.findall(tree.read(path)[:20_000])) >= 3


def _header(tree: sd.Tree, path: str) -> list[str]:
    first = tree.read(path).lstrip("\ufeff").split("\n", 1)[0]
    try:
        return [c.strip().lower() for c in next(csv.reader([first]), [])]
    except csv.Error:
        return []


def _is_run_table(header: list[str]) -> bool:
    dated = any(re.fullmatch(r"run[-_ ]?date|date|week([-_ ]?(start|of|ending))?", c) for c in header)
    measured = any(re.search(r"click|impression|indexed|session|position", c) for c in header)
    return "run_date" in header or (dated and measured)


def _run_records(tree: sd.Tree, notes: list[str]) -> list[tuple[int, str, str]]:
    out = []
    for path in tree.files:
        if not path.endswith(".csv") or sd.in_sample_dir(path) or _EXPORT_DIRS.search(path):
            continue
        header = _header(tree, path)
        if not _is_run_table(header) or not (_SEO_PATH.search(path) or "run_date" in header):
            continue
        out.append((10 if "run_date" in header else 5, path, "run table in CSV"))
    for path in tree.files:
        if path.endswith(".md") and not sd.in_sample_dir(path) and _SEO_PATH.search(path):
            for line in tree.read(path).splitlines():
                cells = [c.strip().lower() for c in line.strip().strip("|").split("|")]
                if line.lstrip().startswith("|") and _is_run_table(cells):
                    notes.append(f"{path} holds a run table in Markdown; the run record is a CSV, "
                                 "so it is not mapped")
                    break
    return out


def _latest(name: str) -> str:
    match = _DATE_IN_NAME.search(name)
    return "".join(match.groups()) if match else "0"


def _documents(tree: sd.Tree, role: str) -> list[tuple[int, str, str]]:
    out = []
    for path in tree.files:
        name = path.rsplit("/", 1)[-1]
        if not name.lower().endswith(".md") or sd.in_sample_dir(path) or name in ("SKILL.md", "CLAUDE.md"):
            continue
        if re.match(r"\.claude/(skills|agents|commands)/", path):
            continue
        stem = name[:-3].lower()
        score = next((s for pattern, s in _DOC_NAMES[role] if re.search(pattern, stem)), 0)
        if not score:
            continue
        in_seo_folder = bool(_SEO_PATH.search(sd._parent(path)))
        if role == "as_built" and not in_seo_folder and not _SEO_PATH.search(name):
            continue
        if not in_seo_folder and not seo_related(tree, path):
            continue
        score += 3 if in_seo_folder else 0
        score += 1 if _SEO_PATH.search(name) else 0
        out.append((score, path, f"name matches {role} in an SEO context"))
    out.sort(key=lambda c: (-c[0], -int(_latest(c[1])), c[1].count("/"), c[1]))
    return out


def _toml(tree: sd.Tree, path: str) -> dict | None:
    try:
        return tomllib.loads(tree.read(path))
    except tomllib.TOMLDecodeError:
        return None


def _approvals(tree: sd.Tree, notes: list[str]) -> list[tuple[int, str, str]]:
    """TOML files the engine's approvals reader accepts."""
    out = []
    for path in tree.files:
        if not path.endswith(".toml") or sd.in_sample_dir(path):
            continue
        data = _toml(tree, path)
        named = "approval" in path.rsplit("/", 1)[-1].lower()
        records = data is not None and isinstance(data.get("approval"), list)
        if data is not None and set(data) <= {"approval"} and (records or named):
            out.append((10 if named and records else 7, path, "approvals file"))
        elif named or records:
            notes.append(f"{path} is not an approvals file the engine can read; not mapped")
    return out


def _prompt_panels(tree: sd.Tree) -> list[tuple[int, str, str]]:
    return [(8, path, "prompt panel file") for path in tree.matching(r"prompt[\w.-]*\.toml$")
            if _SEO_PATH.search(path) and not sd.in_sample_dir(path) and _toml(tree, path) is not None]


def _ledger_usable(tree: sd.Tree, folder: str, notes: list[str]) -> bool:
    """An existing file with an engine ledger name must pass the engine's own check."""
    from . import ledgers
    for name in ledgers.NAMES:
        path = tree.root / folder / f"{name}.jsonl"
        if not path.is_file():
            continue
        try:
            problems = ledgers.check_lines(path, name)
        except ledgers.LedgerError as exc:
            problems = [str(exc)]
        if problems:
            notes.append(f"{folder}/{name}.jsonl is not in the engine's ledger format; "
                         "ledgers_dir is not mapped there")
            return False
    return True


def _directories(tree: sd.Tree, role: str, notes: list[str]) -> list[tuple[int, str, str]]:
    out = []
    for folder in sorted(tree.dirs):
        if sd.in_sample_dir(folder + "/x") or re.match(r"\.claude/(skills|agents|commands)(/|$)", folder):
            continue
        name = folder.rsplit("/", 1)[-1].lower()
        inside = [f for f in tree.files if f.startswith(folder + "/")]
        context = _SEO_PATH.search(folder + "/")
        score = 0
        if context and re.search(_DIR_NAMES[role], name):
            score = 6
        elif context and role == "ledgers_dir" and any(
                f.endswith(".jsonl") and sd._parent(f) == folder + "/" for f in inside):
            score = 4
        elif context and role == "runs_dir" and any(
                re.match(r"\d{4}-\d{2}-\d{2}", f[len(folder) + 1:]) for f in inside):
            score = 4
        elif role == "runs_dir" and folder == ".claude/reports/seo":
            score = 3
        if score and (role != "ledgers_dir" or _ledger_usable(tree, folder, notes)):
            out.append((score, folder, "folder name and content"))
    out.sort(key=lambda c: (-c[0], c[1].count("/"), c[1]))
    return out


def map_roles(tree: sd.Tree, notes: list[str]) -> dict[str, dict]:
    """Best candidate per role with the other candidates listed."""
    candidates = {role: _documents(tree, role) for role in _DOC_NAMES}
    candidates["run_record"] = sorted(_run_records(tree, notes), key=lambda c: (-c[0], c[1]))
    candidates["approvals"] = sorted(_approvals(tree, notes), key=lambda c: (-c[0], c[1]))
    candidates["prompt_panel"] = _prompt_panels(tree)
    for role in DIRECTORY_ROLES:
        candidates[role] = _directories(tree, role, notes)
    record = candidates["run_record"]
    if record and "/" in record[0][1]:
        parent = record[0][1].rsplit("/", 1)[0]
        if _SEO_PATH.search(parent + "/") and not candidates["runs_dir"]:
            candidates["runs_dir"] = [(2, parent, "folder of the run record")]
    mapping, taken = {}, set()
    for role in ROLES:
        free = [c for c in candidates.get(role, []) if c[1] not in taken]
        if not free:
            continue
        _, path, why = free[0]
        taken.add(path)
        mapping[role] = {"path": path, "why": why, "alternatives": [c[1] for c in free[1:6]]}
    return mapping


_DUPLICATES = (
    (r"^\.claude/skills/[^/]*(seo|gsc)[^/]*/", "project SEO skill or cached profile; the plugin's workflows cover it"),
    (r"^\.claude/(agents|commands)/[^/]*(seo|gsc)[^/]*\.md$", "project SEO agent or command; the plugin has its own"),
    (r"(^|/)(gsc_toolkit/|gsc[-_][\w.-]*\.(py|sh|js|mjs|ts)$)", "Search Console script; `data` covers collection"),
    (r"(^|/)(pull_weekly_snapshot|submit_indexnow|indexnow|request_reindex|check_year_staleness|"
     r"check[-_]robots|robots_groups|sitemap_reader|sitemap[-_]check\w*)\.(py|sh|js|mjs|ts)$",
     "script for a job the engine does"),
    (r"(^|/)seo-autofix-ledger\.json$", "older ledger format; the engine keeps its own ledgers"),
    (r"(^|/)seo-site-config\.json$", "older site config; the contract replaces it"),
    (r"^\.github/workflows/seo[-_]weekly\.ya?ml$", "older scheduled SEO workflow; see `setup schedule-template`"),
)


def find_duplicates(tree: sd.Tree) -> list[dict]:
    """Candidates for the project to delete later. The engine never deletes them."""
    out: dict[str, str] = {}
    for path in tree.files:
        if sd.in_sample_dir(path):
            continue
        for pattern, why in _DUPLICATES:
            match = re.search(pattern, path)
            if match:
                folder = path.startswith(".claude/skills/")
                out.setdefault(path[:match.end()] if folder else path, why)
                break
    return [{"path": path, "why": why} for path, why in sorted(out.items())]


def find_adapter_scripts(tree: sd.Tree) -> list[dict]:
    """Project scripts that may answer a port; a human confirms they print the envelope."""
    ports = {"family_counts": r"family[-_]?counts?", "index_policy": r"index[-_]?policy",
             "live_check": r"(live|smoke|seo)[-_]?check", "outcomes": r"outcomes?",
             "crawler_summary": r"crawler[-_]?(summary|logs?)", "assistant_usage": r"assistant[-_]?usage",
             "changed_urls": r"changed[-_]?urls?"}
    runners = {"py": "python3 ", "mjs": "node ", "js": "node ", "cjs": "node ", "sh": "bash "}
    out = []
    for path in tree.matching(r"^(.*/)?(scripts|tools)/seo/[^/]+$"):
        stem, _, suffix = path.rsplit("/", 1)[-1].partition(".")
        port = next((p for p, rx in ports.items() if re.fullmatch(rx, stem, re.IGNORECASE)), None)
        out.append({"path": path, "port": port, "command": runners.get(suffix, "") + path})
    return out


_GO_AHEAD = re.compile(r"\b(go[- ]?aheads?|pre-?approved|standing (permission|approval)|you may|"
                       r"(is|are) approved|approved to|without asking|allowed to (submit|request|ping))\b",
                       re.IGNORECASE)
_APPROVAL_HEADING = re.compile(r"^#{1,6}\s.*(go[- ]?aheads?|approvals|permissions)\b", re.IGNORECASE)


def _redact(text: str) -> str:
    from .credentials import redact
    return redact(text)


def find_go_aheads(tree: sd.Tree) -> list[dict]:
    """Quote every free-text grant with its file and line."""
    out = []
    for path in tree.files:
        if not path.endswith(".md") or sd.in_sample_dir(path) or re.match(r"\.claude/(skills|agents)/", path) \
                or not seo_related(tree, path):
            continue
        in_section = False
        for number, line in enumerate(tree.read(path).splitlines(), 1):
            text = line.strip()
            if text.startswith("#"):
                in_section = bool(_APPROVAL_HEADING.match(text))
                continue
            listed = in_section and re.match(r"([-*+]|\d+\.|\|)\s*\S", text) and not re.match(r"\|[\s:|-]+$", text)
            if text and (listed or _GO_AHEAD.search(text)):
                out.append({"file": path, "line": number, "text": _redact(text[:300])})
    return out[:100]


def product_documents(tree: sd.Tree) -> list[str]:
    """Documents the owner may name as product_context; never mapped without being picked."""
    return [p for p in tree.matching(r"(positioning|audience|personas?|competitors?|brand[-_]voice|"
                                     r"voice[-_]and[-_]tone|messaging)[\w.-]*\.md$")
            if not sd.in_sample_dir(p)][:20]


# ---------------------------------------------------------------- contract

def _site_values(tree: sd.Tree, found: dict, values: dict, to_confirm: list[str],
                 needs: list[str]) -> dict:
    """Values the caller gave win; anything detected is marked to confirm."""
    hints = sd.legacy_hints(tree)

    def pick(key: str, detected, label: str):
        if values.get(key):
            return values[key]
        if detected:
            to_confirm.append(f"{label} = {detected}")
        return detected

    package = sd._json(tree.read("package.json")).get("name") if tree.has("package.json") else None
    name = pick("name", hints.get("project_id", {}).get("value") or package or tree.root.name, "site.name")
    url = values.get("url")
    if not url:
        detected = hints.get("project_url", {}).get("value") or \
            (f"https://{found['hosts'][0]['value']}" if found["hosts"] else None)
        url = pick("url", detected, "site.url")
        if url and "://" not in url:
            url = f"https://{url}"
    if not url:
        needs.append("--url")
        url = "{{SITE_URL}}"
    host = re.sub(r"^https?://", "", url).split("/")[0].split(":")[0]
    if "{{" in host:
        host = "{{SITE_HOST}}"
    domain = ".".join(host.split(".")[-2:])
    hosts = [host] + [h["value"] for h in found["hosts"]
                      if h["value"] != host and (h["value"] == domain or h["value"].endswith("." + domain))]
    if len(hosts) > 1:
        to_confirm.append(f"site.hosts = {', '.join(hosts)}")
    codes = [item["value"] for item in found["locales"]]
    if not codes:
        codes = [str(c) for c in hints.get("known_locales", {}).get("value", [])] or ["en"]
        to_confirm.append(f"site.locales = {', '.join(codes)}")
    stage = pick("stage", None, "site.stage")
    if not stage:
        stage = "launch"
        to_confirm.append("site.stage = launch (not readable from files)")
    branch = values.get("base_branch")
    if not branch:
        branch = found["base_branch"]["value"]
        if found["base_branch"].get("guess"):
            to_confirm.append(f"repo.base_branch = {branch} (guess)")
    return {"name": name, "url": url, "hosts": hosts, "stage": stage, "locales": codes,
            "default_locale": "en" if "en" in codes else codes[0], "base_branch": branch}


def _commented_family(family: dict) -> list[str]:
    return ["# [[families]]", f"# id = {sd.toml_string(family['id'])}",
            f"# kind = {sd.toml_string(family['kind'])}",
            f"# pattern = {sd.toml_string(family['pattern'])}", ""]


def _record_problems(root: Path, text: str, relative: str) -> list[str]:
    """What the engine's run record validator says about an existing table."""
    from . import run_record
    data = tomllib.loads(text)
    contract = contract_module.Contract(root / ".creo" / "seo.toml", contract_module._plain(data))
    problems = run_record.validate(root / relative, contract, strict_latest=False)
    return [f"{p.path}: {p.message}" for p in problems if p.level == "error"]


def render_adopted(site: dict, mapping: dict, families: list[dict], scripts: list[dict],
                   modules: list[dict], search_access: str) -> str:
    """The proposed contract. Proposals stay commented out until a human confirms them."""
    lines = ["# Proposed by `setup adopt`. Check every value marked to confirm in the output.",
             "# Paths point at the project's files where they are.", "",
             "schema = 1", 'engine = ">=2.0, <3.0"', "", "[site]"]
    lines += [f"{key} = {sd.toml_value(site[key])}"
              for key in ("name", "url", "hosts", "stage", "locales", "default_locale")]
    lines.append(f"modules = {sd.toml_value(['locales'] if len(site['locales']) > 1 else [])}")
    for item in modules:
        if item["module"] != "locales":
            lines.append(f"# suggested module {sd.toml_string(item['module'])} "
                         f"(evidence: {item['evidence']})")
    lines += ["", "[repo]", f"base_branch = {sd.toml_value(site['base_branch'])}", 'integrate = "pr"',
              f"pr_target = {sd.toml_value(site['base_branch'])}", 'branch_pattern = "seo/week-{date}"',
              "", "[paths]"]
    lines += [f"{role} = {sd.toml_string(mapping[role]['path'])}" for role in ROLES if role in mapping]
    lines.append("")
    if families:
        lines.append("# Page family proposals, to confirm. Remove \"# \" to use one.")
        for family in families:
            lines += _commented_family(family)
    if site["stage"] != "prelaunch":
        lines += ["# to confirm: how search performance is read (api | mcp | browser | csv)",
                  "[sources.search_performance]", 'provider = "google-search-console"',
                  f"access = {sd.toml_string(search_access)}", ""]
    if scripts:
        lines += ["# Scripts found. Use one only after it prints the port's JSON envelope.", "# [adapters]"]
        lines += [f"# {s['port'] or 'unknown_port'} = {sd.toml_string(s['command'])}" for s in scripts]
        lines.append("")
    lines += ["[policy]", "changes_per_run = 1", 'paid_api = "ask"',
              "read_only_until_plan = true", ""]
    return "\n".join(lines)


def validate_text(text: str) -> list[str]:
    """Errors of a contract that is not in the project yet (loaded from a scratch folder)."""
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch) / ".creo" / "seo.toml"
        target.parent.mkdir()
        target.write_text(text, encoding="utf-8")
        try:
            contract_module.load(target)
        except contract_module.ContractError as exc:
            return [f"{p.path}: {p.message}" for p in exc.problems if p.level == "error"]
    return []


class Refused(Exception):
    """Writing would overwrite a file, or would leave the project folder."""


def targets(directory: Path, pointer_to: str | None) -> tuple[Path, Path | None, Path]:
    """(contract path, pointer path or None, project root of that contract)."""
    directory = Path(directory).resolve()
    if not pointer_to:
        return directory / ".creo" / "seo.toml", None, directory
    relative = Path(pointer_to)
    path = Path(os.path.normpath(directory / relative))
    if relative.is_absolute() or not path.is_relative_to(directory) or path.suffix != ".toml":
        raise Refused(f"--pointer-to expects a relative path to a .toml file inside {directory}")
    root = path.parent.parent if path.parent.name == ".creo" else path.parent
    return path, directory / ".creo" / "pointer.toml", root


# Role -> templates it is made from; paths come from the template contract.
_TEMPLATE_FILES = {"plan": "PLAN.md", "action_plan": "ACTION-PLAN.md", "history": "HISTORY.md", "as_built": "README.md",
                   "run_record": "runs/weekly.csv", "facts": "facts.md", "local_rules": "rules.md",
                   "approvals": "approvals.toml"}
_LEDGERS = tuple(f"{name}.jsonl" for name in ("changes", "console-actions", "action-items",
                                             "daily"))


# What to say about a role file just made from its template: it exists and says nothing.
_EMPTY_NOTES = {
    "local_rules": "empty: fill it before the baseline",
    "facts": "empty: fill it before the baseline",
    "approvals": "holds no approval record: the owner adds them, the baseline lists this",
    "plan": "empty: the strategy workflow writes it after the baseline",
}


def empty_notes(paths) -> list[str]:
    """For the files among ``paths`` that are role templates."""
    names = {_TEMPLATE_FILES[role]: note for role, note in _EMPTY_NOTES.items()}
    return [f"{path}: {names[Path(path).name]}" for path in paths if Path(path).name in names]


def add_missing(root: Path, mapping: dict, site_name: str) -> dict[str, str]:
    """Map each role not found to its default location; return the files to
    create there, as {path relative to the contract root: content}."""
    defaults = tomllib.loads((TEMPLATES / "seo.toml").read_text(encoding="utf-8"))["paths"]
    day = datetime.now(timezone.utc).date().isoformat()

    def content(template: str) -> str:
        text = (TEMPLATES / template).read_text(encoding="utf-8")
        return text.replace("{{SITE_NAME}}", site_name).replace("{{DATE}}", day)

    files: dict[str, str] = {}
    for role in [*_TEMPLATE_FILES, "ledgers_dir", "runs_dir"]:
        if role in mapping:
            continue
        path = defaults[role].rstrip("/")
        if role == "ledgers_dir":
            files.update({f"{path}/{n}": content(f"ledgers/{n}") for n in _LEDGERS})
        elif role != "runs_dir":
            files[path] = content(_TEMPLATE_FILES[role])
        mapping[role] = {"path": path, "why": "default location (--create-missing)",
                         "alternatives": []}
    return files


def propose(directory: Path, *, pointer_to: str | None = None, values: dict | None = None,
            create_missing: bool = False) -> dict:
    """Everything adopt found, and the contract it would write. Writes nothing."""
    directory = Path(directory).resolve()
    path, pointer, root = targets(directory, pointer_to)
    tree = sd.walk(root)
    found = sd.detect(root, tree)
    notes: list[str] = []
    to_confirm: list[str] = []
    needs: list[str] = []
    mapping = map_roles(tree, notes)
    site = _site_values(tree, found, values or {}, to_confirm, needs)
    exports = any(_EXPORT_DIRS.search(f) and f.endswith(".csv") for f in tree.files)
    def render() -> str:
        return render_adopted(site, mapping, found["families"], find_adapter_scripts(tree),
                              found["module_suggestions"], "csv" if exports else "browser")

    text = render()
    record = mapping.get("run_record")
    if record and not needs:
        errors = _record_problems(root, text, record["path"])
        if errors:
            notes.append(f"{record['path']} is a run table the engine cannot use as it is, so it is "
                         f"not mapped: {'; '.join(errors[:3])}. Convert it (standard columns first, "
                         "project columns prefixed x_) or let the engine start a new run record")
            del mapping["run_record"]
            text = render()
    missing = [role for role in ROLES if role not in mapping]
    new_files: dict[str, str] = {}
    if create_missing:
        new_files = add_missing(root, mapping, str(site["name"]))
        text = render()
    if site["stage"] != "prelaunch":
        to_confirm.append(f"sources.search_performance.access = {'csv' if exports else 'browser'}")
    documents = product_documents(tree)
    if documents:
        notes.append(f"product documents the owner may name as paths.product_context: {', '.join(documents)}")
    existing = [str(p) for p in (directory / ".creo" / "seo.toml", path, pointer) if p and p.exists()]
    if existing:
        notes.append(f"already present, so --write will refuse: {', '.join(sorted(set(existing)))}")
    return {
        "directory": str(directory), "root": str(root), "contract_path": str(path),
        "pointer_path": str(pointer) if pointer else None, "contract": text, "mapping": mapping,
        "missing_roles": missing, "would_create": list(new_files), "new_files": new_files,
        "duplicates": find_duplicates(tree), "go_aheads": find_go_aheads(tree),
        "adapter_scripts": find_adapter_scripts(tree), "to_confirm": to_confirm, "needs": needs,
        "errors": [] if needs else validate_text(text), "notes": notes,
    }


def pointer_text(directory: Path, contract: Path) -> str:
    template = (TEMPLATES / "pointer.toml").read_text(encoding="utf-8")
    relative = contract.relative_to(directory).as_posix()
    return template.replace('"{{CONTRACT_PATH}}"', sd.toml_string(relative))


def create_files(directory: Path, files: dict[Path, str]) -> list[Path]:
    """Create new files only: check all of them before writing the first."""
    directory = Path(directory).resolve()
    for path in files:
        if path.exists() or path.is_symlink():
            raise Refused(f"refusing to overwrite an existing file: {path}")
        parent = path.parent
        while not parent.exists():
            parent = parent.parent
        if not parent.is_dir() or not parent.resolve().is_relative_to(directory):
            raise Refused(f"refusing to write outside {directory}: {path}")
    for path, content in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "x", encoding="utf-8", newline="") as handle:
            handle.write(content)
    return list(files)


def write(proposal: dict) -> list[str]:
    """Create the contract (and pointer) of a proposal. Nothing else is touched."""
    directory, path = Path(proposal["directory"]), Path(proposal["contract_path"])
    if proposal["needs"]:
        raise ValueError(f"values are missing: {', '.join(proposal['needs'])}")
    if proposal["errors"]:
        raise ValueError("the proposed contract is not valid: " + "; ".join(proposal["errors"]))
    direct = directory / ".creo" / "seo.toml"
    if direct.exists():
        raise Refused(f"a contract already exists: {direct}")
    files = {path: proposal["contract"]}
    if proposal["pointer_path"]:
        files[Path(proposal["pointer_path"])] = pointer_text(directory, path)
    root = Path(proposal["root"])
    files.update({root / name: content for name, content in proposal.get("new_files", {}).items()})
    written = create_files(directory, files)
    if proposal.get("new_files"):
        runs = proposal["mapping"].get("runs_dir")
        (root / runs["path"]).mkdir(parents=True, exist_ok=True)
    contract_module.load(path)  # fails loudly if the file on disk is not usable
    return [str(p) for p in written]
