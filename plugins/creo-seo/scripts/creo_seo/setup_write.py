"""Create the contract and the default project folder of a fresh project.

Rules this module holds: an existing file is never overwritten (all targets are
checked before the first write), the contract is validated before and after it
is written, and the answers cannot place a file outside the project.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath

from . import contract as contract_module
from . import setup_adopt
from .setup_adopt import TEMPLATES, Refused
from .setup_detect import toml_string, toml_value

PROJECT_FILES = ("PLAN.md", "ACTION-PLAN.md", "HISTORY.md", "README.md", "facts.md", "rules.md", "approvals.toml",
                 "ledgers/console-actions.jsonl", "ledgers/changes.jsonl",
                 "ledgers/action-items.jsonl", "ledgers/daily.jsonl", "runs/weekly.csv")
_REQUIRED = ("name", "url", "hosts", "stage")
_DEFAULTS = {"locales": ["en"], "modules": [], "families": [], "base_branch": "main",
             "integrate": "pr", "docs_folder": "docs/seo"}
_OPTIONAL = ("release_branch", "land_command", "search_access", "search_property")
_FAMILY_KEYS = ("id", "kind", "pattern", "sitemap", "locales", "conversion_page", "hold_weeks")


class AnswersError(ValueError):
    """The answers file cannot be used."""


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip()) and "\n" not in value


def _check_types(answers: dict) -> list[str]:
    problems = []
    for key in ("name", "url", "stage", "base_branch", "integrate", "docs_folder", *_OPTIONAL):
        if key in answers and not _text(answers[key]):
            problems.append(f"{key}: expected a non-empty one-line string")
    for key in ("hosts", "locales", "modules"):
        value = answers.get(key)
        if not isinstance(value, list) or not all(_text(v) for v in value) or (key != "modules" and not value):
            problems.append(f"{key}: expected a list of strings")
    families = answers.get("families")
    if not isinstance(families, list) or not all(isinstance(f, dict) for f in families):
        problems.append("families: expected a list of objects")
    else:
        for index, family in enumerate(families):
            unknown = sorted(set(family) - set(_FAMILY_KEYS))
            if unknown:
                problems.append(f"families[{index}]: unknown keys {', '.join(unknown)}")
    return problems


def load_answers(data) -> dict:
    """Answers with defaults applied, or AnswersError naming every problem."""
    if not isinstance(data, dict):
        raise AnswersError("expected one JSON object")
    unknown = sorted(set(data) - set(_REQUIRED) - set(_DEFAULTS) - set(_OPTIONAL))
    problems = [f"unknown key: {key}" for key in unknown]
    problems += [f"{key}: required" for key in _REQUIRED if key not in data]
    answers = {**_DEFAULTS, **data}
    if not problems:
        problems += _check_types(answers)
    if not problems:
        folder = PurePosixPath(answers["docs_folder"])
        if folder.is_absolute() or ".." in folder.parts or "\\" in str(folder) or str(folder) in (".", "") \
                or str(folder).startswith("~"):
            problems.append("docs_folder: expected a folder inside the project, relative to its root")
    if problems:
        raise AnswersError("; ".join(problems))
    answers["docs_folder"] = str(PurePosixPath(answers["docs_folder"]))
    return answers


def read_answers(path: Path) -> dict:
    try:
        return load_answers(json.loads(Path(path).read_text(encoding="utf-8")))
    except OSError as exc:
        raise AnswersError(f"cannot read {path}: {exc.strerror}") from None
    except json.JSONDecodeError as exc:
        raise AnswersError(f"{path} is not valid JSON: {exc}") from None


def _replace_once(text: str, old: str, new: str) -> str:
    if old not in text:
        raise RuntimeError(f"contract template changed: {old!r} not found")
    return text.replace(old, new, 1)


def _search_block(text: str, answers: dict) -> str:
    """The template's search source block; removed in stage prelaunch."""
    pattern = re.compile(r"# At least one search source.*?\nproperty = \"\{\{SEARCH_PROPERTY\}\}\"[^\n]*\n",
                         re.DOTALL)
    if not pattern.search(text):
        raise RuntimeError("contract template changed: search source block not found")
    if answers["stage"] == "prelaunch":
        return pattern.sub("", text, count=1)
    lines = ["[sources.search_performance]", 'provider = "google-search-console"',
             f"access = {toml_string(answers.get('search_access', 'browser'))}"]
    if answers.get("search_property"):
        lines.append(f"property = {toml_string(answers['search_property'])}")
    return pattern.sub(lambda _: "\n".join(lines) + "\n", text, count=1)


def _families_block(families: list[dict]) -> str:
    out = []
    for family in families:
        out.append("[[families]]")
        out += [f"{key} = {toml_value(family[key])}" for key in _FAMILY_KEYS if key in family]
        out.append("")
    return "\n".join(out)


def render_contract(answers: dict) -> str:
    """templates/seo.toml with the answers filled in."""
    text = (TEMPLATES / "seo.toml").read_text(encoding="utf-8")
    locales = answers["locales"]
    default = "en" if "en" in locales else locales[0]
    replacements = (
        ('name = "{{SITE_NAME}}"', f"name = {toml_string(answers['name'])}"),
        ('url = "{{SITE_URL}}"', f"url = {toml_string(answers['url'])}"),
        ('hosts = ["{{SITE_HOST}}"]', f"hosts = {toml_value(answers['hosts'])}"),
        ('stage = "{{STAGE}}"', f"stage = {toml_string(answers['stage'])}"),
        ('locales = ["{{LOCALE}}"]', f"locales = {toml_value(locales)}"),
        ('default_locale = "{{LOCALE}}"', f"default_locale = {toml_string(default)}"),
        ("modules = []", f"modules = {toml_value(answers['modules'])}"),
        ('base_branch = "{{BASE_BRANCH}}"', f"base_branch = {toml_string(answers['base_branch'])}"),
        ('integrate = "pr"', f"integrate = {toml_string(answers['integrate'])}"),
        ('pr_target = "{{BASE_BRANCH}}"', f"pr_target = {toml_string(answers['base_branch'])}"),
        ('release_branch = "{{RELEASE_BRANCH}}"',
         f"release_branch = {toml_string(answers.get('release_branch', 'main'))}"),
    )
    for old, new in replacements:
        text = _replace_once(text, old, new)
    if answers.get("land_command"):
        text = _replace_once(text, '# land = "bin/land {branch}"', f"land = {toml_string(answers['land_command'])}")
    text = _search_block(text, answers)
    if answers["families"]:
        text = _replace_once(text, "# Page families:", _families_block(answers["families"]) + "\n# Page families:")
    folder = toml_string(answers["docs_folder"] + "/")[1:-1]
    return re.sub(r'^(# )?(\w+ = )"docs/seo/', lambda m: f'{m[1] or ""}{m[2]}"{folder}', text, flags=re.MULTILINE)


def write(directory: Path, answers: dict, today: date | None = None) -> list[str]:
    """Create the contract and project files; return every file created."""
    directory = Path(directory).resolve()
    if not directory.is_dir():
        raise AnswersError(f"not a directory: {directory}")
    text = render_contract(answers)
    errors = setup_adopt.validate_text(text)
    if errors:
        raise AnswersError("the answers do not make a valid contract: " + "; ".join(errors))
    for existing in (directory / ".creo" / "seo.toml", directory / ".creo" / "pointer.toml"):
        if existing.exists():
            raise Refused(f"refusing to overwrite an existing file: {existing}")
    day = (today or datetime.now(timezone.utc).date()).isoformat()
    name = answers["name"]
    files = {directory / ".creo" / "seo.toml": text}
    for relative in PROJECT_FILES:
        content = (TEMPLATES / relative).read_text(encoding="utf-8")
        content = content.replace("{{SITE_NAME}}", name).replace("{{DATE}}", day)
        files[directory / answers["docs_folder"] / relative] = content
    written = setup_adopt.create_files(directory, files)
    contract_module.load(directory / ".creo" / "seo.toml")  # fails loudly
    return [str(p) for p in written]
