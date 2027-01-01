"""Load .creo/seo.toml, validate it and give typed access to it.

Unknown fields are warnings. Everything else that would make a run act on a
wrong value is an error, and load() raises ContractError with all of them.
"""

from __future__ import annotations

import ipaddress
import re
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlsplit

from . import minischema
from .minischema import Problem

SUPPORTED_SCHEMAS = (1,)
SEARCH_CAPABILITIES = ("search_performance", "bing_performance")
CAPABILITIES = (
    "search_performance", "search_ai_performance", "index_totals", "url_inspection",
    "sitemaps_status", "bing_performance", "bing_ai_performance", "links", "crawler_logs",
    "analytics", "outcomes", "assistant_usage", "ai_panel", "algorithm_updates", "edge_config", "market_links", "market_keywords",
    "market_ranks", "market_ai", "market_crawl", "market_serp",
)
ROLES = (
    "plan", "action_plan", "history", "as_built", "run_record", "runs_dir", "facts", "local_rules",
    "approvals", "ledgers_dir", "prompt_panel", "drafts_dir", "upstream_outbox")

_SECRET_KEY = re.compile(r"(token|secret|password|passwd|key)s?$", re.IGNORECASE)
_ENV_NAME = re.compile(r"^(?=.*_)[A-Z_][A-Z0-9_]{0,63}$")
_SECRET_IN_URL = re.compile(
    r"://[^/\s:@]+:[^/\s@]+@|[?&](api_?key|key|token|secret|password)=(?![{$<])[^&\s]+",
    re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\{\{[^}]*\}\}")
_COMPARATOR = re.compile(r"^(>=|<=|==|!=|>|<|=)\s*(\d+(?:\.\d+)*)$")


class ContractError(Exception):
    """The contract cannot be used. str() is the full diagnosis."""

    def __init__(self, problems: list[Problem], path: Path | None = None):
        self.problems = list(problems)
        self.path = path
        super().__init__(format_diagnosis(path, self.problems))


def format_diagnosis(path: Path | None, problems: list[Problem]) -> str:
    """One line per problem, errors first: level, field path, what was expected."""
    lines = [f"Contract is not usable: {path if path else '(contract)'}"]
    for problem in sorted(problems, key=lambda p: p.level != "error"):
        where = problem.path or "(whole file)"
        lines.append(f"  {problem.level:<7} {where}: {problem.message}")
    lines.append("Fix the errors above, then run: creo_seo.py doctor")
    return "\n".join(lines)


@dataclass
class Family:
    """A group of URLs from one template: the unit of change and hold."""

    id: str
    kind: str
    pattern: str | None = None
    sitemap: str | None = None
    locales: list[str] = field(default_factory=list)
    conversion_page: bool = False
    hold_weeks: int | None = None
    min_listed: int | None = None  # fewest URLs the sitemaps may list


class Contract:
    """A validated contract. `data` holds the file's content, dates as ISO text."""

    def __init__(self, path: Path, data: dict):
        self.path = Path(path)
        parent = self.path.parent
        self.root = parent.parent if parent.name == ".creo" else parent
        self.data = data
        site = data["site"]
        self.schema: int = data["schema"]
        self.engine_range: str | None = data.get("engine")
        self.name: str = site["name"]
        self.url: str = site["url"]
        self.hosts: list[str] = list(site["hosts"])
        self.closed_hosts: set[str] = {h.lower() for h in site.get("closed_hosts", [])}
        self.stage: str = site["stage"]
        default_locale = site.get("default_locale")
        self.locales: list[str] = list(site.get("locales") or ([default_locale] if default_locale else []))
        self.modules: frozenset[str] = frozenset(site.get("modules", []))
        self.families = [Family(**{k: v for k, v in item.items() if k in Family.__dataclass_fields__})
                         for item in data.get("families", [])]
        self.repo: dict = data.get("repo", {})
        self.schedule: dict = data.get("schedule", {})
        self.funnel: dict | None = data.get("funnel")
        self.stats: dict | None = data.get("stats")
        self.market: dict = data.get("market", {})
        self.disabled_checks: dict[str, str] = {
            item["id"]: item["reason"] for item in data.get("checks", {}).get("disabled", [])}
        # The resolver replaces these with the values left after precedence.
        self.effective_policy: dict = dict(data.get("policy", {}))
        self.effective_alarms: dict = dict(data.get("alarms", {}))
        self.effective_cadence: dict = dict(data.get("cadence", {}))

    def has_module(self, name: str) -> bool:
        return name in self.modules

    def role_paths(self, role: str) -> list[Path]:
        value = self.data.get("paths", {}).get(role)
        if value is None:
            return []
        return [self.root / item for item in ([value] if isinstance(value, str) else value)]

    def role_path(self, role: str) -> Path | None:
        found = self.role_paths(role)
        return found[0] if found else None

    def family_for(self, url_or_path: str) -> Family | None:
        """First family whose pattern matches the URL path."""
        text = url_or_path if "://" in url_or_path or url_or_path.startswith("/") else "/" + url_or_path
        path = urlsplit(text).path or "/"
        for family in self.families:
            if family.pattern and re.search(family.pattern, path):
                return family
        return None

    def source(self, capability: str) -> dict | None:
        """None means not declared; {"access": "none"} means declared absent."""
        return self.data.get("sources", {}).get(capability)

    def adapter(self, port: str) -> str | None:
        return self.data.get("adapters", {}).get(port)

    def policy(self, key: str, default=None):
        return self.effective_policy.get(key, default)

    def alarm(self, key: str, default=None):
        return self.effective_alarms.get(key, default)

    def cadence(self, key: str, default=None):
        return self.effective_cadence.get(key, default)


def parse_engine_range(text: str) -> list[tuple[str, tuple[int, ...]]]:
    """Comma-separated comparators, e.g. ">=2.0, <3.0". Raises ValueError."""
    out = []
    for part in text.split(","):
        match = _COMPARATOR.match(part.strip())
        if not match:
            raise ValueError(f"not a comparator: {part.strip()!r}")
        out.append((match[1], tuple(int(n) for n in match[2].split("."))))
    return out


def load(path: Path) -> tuple[Contract, list[Problem]]:
    """Return the contract and its warnings; raise ContractError on any error."""
    path = Path(path)
    data = _plain(read_toml(path))
    number = data.get("schema")
    if isinstance(number, int) and number not in SUPPORTED_SCHEMAS:
        supported = ", ".join(str(n) for n in SUPPORTED_SCHEMAS)
        raise ContractError([Problem(
            "schema", f"schema {number} is not supported; this engine supports: {supported}")], path)
    problems = minischema.validate(data, minischema.load_schema("contract"))
    problems += _value_rules(data)
    if not minischema.errors(problems):
        root = path.parent.parent if path.parent.name == ".creo" else path.parent
        problems += _cross_rules(data, root)
    if minischema.errors(problems):
        raise ContractError(problems, path)
    return Contract(path, data), minischema.warnings(problems)


def read_toml(path: Path) -> dict:
    """Parse a TOML file; any failure becomes a ContractError naming the file."""
    try:
        with Path(path).open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as exc:
        message = f"not valid TOML: {exc}"
    except UnicodeDecodeError:
        message = "not valid TOML: the file is not UTF-8 text"
    except OSError as exc:
        message = f"cannot read the file: {exc.strerror}"
    raise ContractError([Problem("", message)], Path(path))


def _plain(value):
    """TOML dates and times become ISO strings."""
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return value


def _walk(value, path: str = "", key: str = ""):
    """Yield (path, key, leaf) for every scalar in the data."""
    if isinstance(value, dict):
        for name, item in value.items():
            yield from _walk(item, f"{path}.{name}" if path else name, name)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk(item, f"{path}[{index}]", key)
    else:
        yield path, key, value


def _value_rules(data: dict) -> list[Problem]:
    """Rules on any value: no secrets, no unfilled template placeholders."""
    out = []
    for path, key, value in _walk(data):
        if not isinstance(value, str):
            continue
        if _PLACEHOLDER.search(value):
            out.append(Problem(path, "still holds a template placeholder; expected a real value"))
        elif _SECRET_KEY.search(key) and not _ENV_NAME.match(value):
            out.append(Problem(path, "looks like a secret value; expected the NAME of an environment "
                                     "variable such as EXAMPLE_API_KEY (the value is not shown)"))
        elif _SECRET_IN_URL.search(value):
            out.append(Problem(path, "holds a credential inside a URL or command; expected it to come "
                                     "from an environment variable (the value is not shown)"))
    return out


def _cross_rules(data: dict, root: Path) -> list[Problem]:
    """Rules a schema cannot express."""
    out: list[Problem] = []
    out += _search_source_rule(data)
    out += _family_rules(data)
    out += _market_rule(data)
    out += _closed_hosts_rule(data)
    out += _market_command_rule(data)
    out += _repo_rules(data)
    out += _schedule_rule(data)
    out += _funnel_rule(data)
    out += _engine_rule(data)
    out += _path_rules(data, root)
    return out


def _search_source_rule(data: dict) -> list[Problem]:
    if data["site"]["stage"] == "prelaunch":
        return []
    sources = data.get("sources", {})
    if any(sources.get(c, {}).get("access", "none") != "none" for c in SEARCH_CAPABILITIES):
        return []
    return [Problem("sources", "expected at least one search source (sources.search_performance or "
                               "sources.bing_performance with an access mode other than none) unless "
                               "site.stage is prelaunch")]


def _closed_hosts_rule(data: dict) -> list[Problem]:
    """A closed host is a second host of the site, never the one with the pages."""
    site = data["site"]
    own = {h.lower() for h in site["hosts"]}
    main = (urlsplit(site["url"]).hostname or "").lower()
    return [Problem(f"site.closed_hosts[{index}]", "expected one of site.hosts other than the host "
                    "of site.url")
            for index, host in enumerate(site.get("closed_hosts", []))
            if host.lower() not in own or host.lower() == main]


def _market_rule(data: dict) -> list[Problem]:
    """Competitors are other sites, each named once."""
    listed = [h.lower() for h in data.get("market", {}).get("competitors", [])]
    own = {h.lower().removeprefix("*.") for h in data["site"]["hosts"]}
    out = []
    if data.get("market", {}).get("service") == "none" and any(
            name.startswith("market_") and source.get("access", "none") != "none"
            for name, source in data.get("sources", {}).items()):
        out.append(Problem("market.service", 'expected no "none": a market source is declared'))
    for index, host in enumerate(listed):
        if host in own:
            out.append(Problem(f"market.competitors[{index}]",
                               "expected another site, not one of site.hosts"))
        elif host in listed[:index]:
            out.append(Problem(f"market.competitors[{index}]", "expected each competitor once"))
    return out


def _market_command_rule(data: dict) -> list[Problem]:
    adapters = data.get("adapters", {})
    return [Problem(f"adapters.{name}", f"expected an adapter command because sources.{name}.access "
                    'is "command"')
            for name, source in data.get("sources", {}).items()
            if name.startswith("market_") and source.get("access") == "command"
            and not adapters.get(name)]


def _family_rules(data: dict) -> list[Problem]:
    out = []
    families = data.get("families", [])
    if "programmatic" in data["site"].get("modules", []) and not families:
        out.append(Problem("families", "expected at least one [[families]] entry because module "
                                       "programmatic is on"))
    seen = set()
    for index, family in enumerate(families):
        if family["id"] in seen:
            out.append(Problem(f"families[{index}].id", "expected a unique family id"))
        seen.add(family["id"])
        if "pattern" in family:
            try:
                re.compile(family["pattern"])
            except re.error as exc:
                out.append(Problem(f"families[{index}].pattern",
                                   f"expected a valid regular expression ({exc})"))
    return out


def _is_loopback_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        parts.port  # raises ValueError for a bad port
    except ValueError:
        return False
    if parts.scheme not in ("http", "https"):
        return False
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _repo_rules(data: dict) -> list[Problem]:
    repo = data["repo"]
    commands = repo.get("commands", {})
    out = []
    if repo.get("integrate") == "command" and not commands.get("land"):
        out.append(Problem("repo.commands.land", 'expected a land command because repo.integrate is "command"'))
    if "local_url" in commands and not _is_loopback_url(commands["local_url"]):
        out.append(Problem("repo.commands.local_url", "expected a loopback http URL such as "
                                                      "http://localhost:3000"))
    return out


def _schedule_rule(data: dict) -> list[Problem]:
    schedule = data.get("schedule", {})
    if not schedule.get("paused"):
        return []
    return [Problem(f"schedule.{name}", f"expected {name} because schedule.paused is true")
            for name in ("paused_reason", "paused_date") if not schedule.get(name)]


def _funnel_rule(data: dict) -> list[Problem]:
    funnel = data.get("funnel")
    if funnel and funnel["primary"] not in [step["id"] for step in funnel["steps"]]:
        return [Problem("funnel.primary", "expected the id of one of funnel.steps")]
    return []


def _engine_rule(data: dict) -> list[Problem]:
    if "engine" not in data:
        return []
    try:
        parse_engine_range(data["engine"])
    except ValueError:
        return [Problem("engine", 'expected comma-separated comparators such as ">=2.0, <3.0"')]
    return []


def _declared_paths(data: dict):
    for role, value in data.get("paths", {}).items():
        if isinstance(value, str):
            yield f"paths.{role}", value
        elif isinstance(value, list):
            for index, item in enumerate(value):
                if isinstance(item, str):
                    yield f"paths.{role}[{index}]", item
    if "no_fetch_file" in data.get("policy", {}):
        yield "policy.no_fetch_file", data["policy"]["no_fetch_file"]


def _path_rules(data: dict, root: Path) -> list[Problem]:
    """Every project path is relative and stays inside the project root."""
    out = []
    base = root.resolve()
    for where, value in _declared_paths(data):
        windows = PureWindowsPath(value)
        if PurePosixPath(value).is_absolute() or windows.drive or windows.root or value.startswith("~"):
            out.append(Problem(where, "expected a path relative to the project root, not an absolute path"))
        elif ".." in windows.parts:
            out.append(Problem(where, "expected a path inside the project root, without '..'"))
        elif "\x00" in value or not (base / value).resolve().is_relative_to(base):
            out.append(Problem(where, "expected a path inside the project root; a link leads outside"))
    return out
