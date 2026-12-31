"""Who reads each capability, decided by the declared access mode.

Credentials are reported by environment variable NAME and presence only; a
value is never returned or printed.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from . import credentials, market
from .contract import CAPABILITIES
from .collectors import BadInput, Unavailable

RECIPES = "reference/console-recipes"
_RECIPE_FILES = {
    "search_performance": "google-search-console.md",
    "search_ai_performance": "google-search-console.md",
    "index_totals": "google-search-console.md",
    "url_inspection": "google-search-console.md",
    "sitemaps_status": "google-search-console.md",
    "links": "google-search-console.md",
    "bing_performance": "bing-webmaster.md",
    "bing_ai_performance": "bing-webmaster.md",
    "ai_panel": "ai-assistants.md",
    "edge_config": "edge-config.md",
}
CONNECTED = "reference/connected-servers.md"


def recipe_for(contract, capability: str) -> str | None:
    source = contract.source(capability) or {}
    if capability.startswith("market_"):
        return market.recipe(contract, capability)
    if source.get("access") == "mcp" and capability != "edge_config":
        return CONNECTED
    name = _RECIPE_FILES.get(capability)
    if capability == "links" and "bing" in source.get("provider", ""):
        name = "bing-webmaster.md"
    return f"{RECIPES}/{name}" if name else None


def _credential_names(contract, capability: str, source: dict) -> list[str]:
    access = source.get("access")
    if access == "stats":
        token = (contract.stats or {}).get("token_env")
        return [token] if token else []
    if source.get("credentials_env"):
        return [source["credentials_env"]]
    if access != "api":
        return []
    if capability.startswith("bing"):
        return ["BING_WEBMASTER_API_KEY"]
    if capability in ("search_performance", "search_ai_performance", "url_inspection",
                      "sitemaps_status"):
        return ["GSC_KEY_FILE", "GOOGLE_APPLICATION_CREDENTIALS"]
    return []


def _present(name: str) -> bool:
    try:
        return credentials.get(name) is not None
    except credentials.CredentialError:
        return False


def _reader(access: str) -> str:
    return {"api": "script", "stats": "script", "provider": "script", "command": "adapter",
            "browser": "agent", "mcp": "agent", "export": "agent",
            "csv": "owner file"}.get(access, "none")


def plan(resolved) -> list[dict]:
    """One entry per capability of PROJECT-CONTRACT section 4."""
    contract = resolved.contract
    out = []
    for capability in CAPABILITIES:
        source = contract.source(capability)
        access = (source or {}).get("access")
        if capability == "algorithm_updates" and access != "none":
            out.append({"capability": capability, "declared": source is not None,
                        "access": "built_in", "reader": "built in", "detail": "data updates",
                        "recipe": None, "credentials": []})
            continue
        entry = {"capability": capability, "declared": source is not None, "access": access,
                 "reader": _reader(access), "detail": "", "recipe": None, "credentials": []}
        if source is None:
            entry["detail"] = "not declared"
        elif access == "none":
            entry["detail"] = "declared absent"
        else:
            if entry["reader"] == "agent":
                entry["recipe"] = recipe_for(contract, capability)
                entry["detail"] = "read by the agent, returned with data ingest"
            entry["credentials"] = [{"env": name, "present": _present(name)}
                                    for name in _credential_names(contract, capability, source)]
        out.append(entry)
    return out


def declared_access(contract, capability: str) -> str:
    """The access mode, or Unavailable when the capability is not declared."""
    if capability not in CAPABILITIES:
        raise BadInput(f"unknown capability: {capability} (known: {', '.join(CAPABILITIES)})")
    if capability == "algorithm_updates":
        if (contract.source(capability) or {}).get("access") == "none":
            raise Unavailable("algorithm_updates is declared absent")
        return "built_in"
    source = contract.source(capability)
    if source is None:
        raise Unavailable(f"{capability} is not declared in the contract")
    if source.get("access", "none") == "none":
        raise Unavailable(f"{capability} is declared absent (access none)")
    return source["access"]


class AgentRead(Unavailable):
    """This capability is read by the agent, not by a script."""


def read(resolved, capability: str, *, start: date, end: date, run_date: str, today: str,
         files: list[str] | None = None, urls_file: str | None = None, search_type: str = "web",
         hourly: bool = False, run_folder: Path | None = None, since: date | None = None) -> dict:
    """Have the declared route read one capability and return the envelope."""
    contract = resolved.contract
    usage = capability == "market_usage" and bool(contract.adapter(capability))
    access = "command" if usage else declared_access(contract, capability)
    if access == "built_in":
        from .collectors import search_status
        if not files:
            return search_status.pull(resolved, since)
        if len(files) > 1:
            raise BadInput(f"{capability} takes one --file")
        return search_status.from_file(Path(files[0]), since)
    if access in ("browser", "mcp", "export"):
        kind = "an edge_config" if capability == "edge_config" else \
            "a market data" if capability.startswith("market_") else "a browser-read"
        raise AgentRead(f"{capability} has access {access}: the agent reads it following "
                        f"{recipe_for(contract, capability) or CONNECTED} and returns {kind} "
                        f"record with: data ingest {capability} --file record.json")
    if access in ("command", "stats"):
        from .collectors import adapters
        run = adapters.run_command if access == "command" else adapters.run_stats
        return run(resolved, capability, start=start, end=end)
    if access == "csv":
        from .collectors import excluded_map, exports
        paths = [Path(f) for f in files or []]
        if not paths and run_folder is not None:
            paths = exports.find(contract, run_folder, capability)
        if not paths:
            raise Unavailable(f"no export file for {capability}: put {capability}*.csv or .zip in "
                              "the run folder or pass --file")
        env = exports.build(capability, exports.read_tables(paths), excluded_map(contract))
        if capability == "outcomes":
            from .collectors import adapters
            primary = (contract.funnel or {}).get("primary")
            env["window"] = {"from": start.isoformat(), "to": end.isoformat()}
            env["rows"] = [r for r in env["rows"] if start.isoformat() <= r["period"] <= end.isoformat()]
            env["summary"] = adapters.summarize(capability, env["rows"], start, end, primary)
        return env
    if access == "api":
        if capability == "bing_performance":
            from .collectors import bing
            return bing.pull(resolved, start=start, end=end)
        from .collectors import gsc
        if capability in gsc.CAPABILITIES:
            return gsc.pull(resolved, capability, start=start, end=end, run_date=run_date,
                            today=today, urls_file=urls_file, search_type=search_type,
                            hourly=hourly)
        raise Unavailable(f"the engine has no API client for {capability}")
    raise Unavailable(f"no script reads {capability} with access {access}")
