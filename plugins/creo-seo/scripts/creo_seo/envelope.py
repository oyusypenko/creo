"""The common data envelope, the five value states and the adapter runner.

See PROJECT-CONTRACT.md section 5. Rules enforced here:

* ``status`` is ``ok``, ``partial`` or ``unavailable``; ``unavailable`` needs a
  ``reason``.
* A missing number is never zero: ``value`` is null unless the state is
  ``measured``, ``sampled`` or ``estimated``; ``sampled`` carries ``n``.
* An adapter answers with exactly one JSON document and exit code 0, or exit
  code 3 for "unavailable right now"; anything else is an error.

Not validated here: a zero that came from a ``browser`` or ``csv`` route has to
be recorded as ``not_read`` unless a second reading confirms it. That rule
belongs to the collectors, which know whether a second reading exists.
"""

from __future__ import annotations

import json
import os
import shlex
import signal
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import credentials
from .minischema import Problem, errors, load_schema, validate as validate_schema

VALUE_STATES = ("measured", "sampled", "estimated", "not_read", "unavailable")
_STATES_WITH_VALUE = ("measured", "sampled", "estimated")
STATUSES = ("ok", "partial", "unavailable")
SPEC = 1
_SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schemas"
_EXCERPT = 300


class AdapterError(Exception):
    """An adapter command failed or did not answer with a valid envelope."""


def make(
    port: str,
    rows: list,
    *,
    status: str = "ok",
    reason: str | None = None,
    source: str,
    access: str,
    window: dict | None = None,
    data_through: str | None = None,
    caveats: list[str] | None = None,
    summary: dict[str, dict] | None = None,
) -> dict:
    """Build an envelope stamped with the current UTC time.

    ``summary`` maps run-record column names to value records (:func:`value`).
    """
    env = {
        "port": port,
        "spec": SPEC,
        "status": status,
        "reason": reason,
        "source": source,
        "access": access,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_through": data_through,
        "window": window,
        "caveats": list(caveats or []),
        "rows": rows,
    }
    if summary is not None:
        env["summary"] = summary
    return env


def validate(env: dict) -> list[Problem]:
    """Check the envelope, and each row against its port schema when one exists."""
    problems = list(validate_schema(env, load_schema("envelope")))
    if not isinstance(env, dict):
        return problems
    reason = env.get("reason")
    if env.get("status") == "unavailable" and not (
        isinstance(reason, str) and reason.strip()
    ):
        problems.append(Problem("reason", "status 'unavailable' needs a reason", "error"))
    problems += _validate_summary(env.get("summary"))
    return problems + _validate_rows(env.get("port"), env.get("rows"))


def _validate_summary(summary: object) -> list[Problem]:
    if not isinstance(summary, dict):
        return []
    return [
        Problem(f"summary.{column}.{p.path}", p.message, p.level)
        for column, record in summary.items()
        if isinstance(record, dict)
        for p in check_value(record)
    ]


def _validate_rows(port: object, rows: object) -> list[Problem]:
    if not isinstance(port, str) or not isinstance(rows, list):
        return []
    if not port.isidentifier() or not (_SCHEMA_DIR / "ports" / f"{port}.schema.json").is_file():
        return []
    schema = load_schema(f"ports/{port}")
    problems: list[Problem] = []
    for index, row in enumerate(rows):
        problems.extend(validate_schema(row, schema, f"rows[{index}]"))
    return problems


def value(v, state: str = "measured", *, n: int | None = None, reason: str | None = None) -> dict:
    """One stored number with its state; raises ValueError when it breaks the rules."""
    result: dict = {"value": v, "state": state}
    if n is not None:
        result["n"] = n
    if reason is not None:
        result["reason"] = reason
    broken = errors(check_value(result))
    if broken:
        raise ValueError("; ".join(f"{p.path}: {p.message}" for p in broken))
    return result


def check_value(d: dict) -> list[Problem]:
    """Problems with a value record ``{"value", "state", "n"?, "reason"?}``."""
    state = d.get("state")
    if state not in VALUE_STATES:
        return [Problem("state", f"must be one of {', '.join(VALUE_STATES)}", "error")]
    problems: list[Problem] = []
    if "value" not in d:
        problems.append(Problem("value", "is required (null when there is no number)", "error"))
    elif state not in _STATES_WITH_VALUE and d["value"] is not None:
        problems.append(Problem("value", f"must be null when state is '{state}'", "error"))
    n = d.get("n")
    if state == "sampled" and (not isinstance(n, int) or isinstance(n, bool) or n < 1):
        problems.append(Problem("n", "state 'sampled' needs the sample size n", "error"))
    return problems


def run_adapter(command: str, port: str, args: list[str], cwd: Path, timeout: int = 120) -> dict:
    """Run an adapter command (no shell) and return its envelope.

    Exit 0 needs one valid envelope on stdout; exit 3 yields an ``unavailable``
    envelope with the first stderr line as reason; anything else raises.
    """
    try:
        argv = shlex.split(command) + list(args)
    except ValueError as exc:
        raise AdapterError(f"{port}: cannot parse the adapter command: {exc}") from None
    if not argv:
        raise AdapterError(f"{port}: the adapter command is empty")
    code, out, err = _run(argv, port, cwd, timeout)
    if code == 3:
        first = next((line.strip() for line in err.splitlines() if line.strip()), "")
        return make(
            port,
            [],
            status="unavailable",
            reason=credentials.redact(first) or "adapter exited 3 without a reason",
            source=credentials.redact(command),
            access="command",
        )
    if code != 0:
        raise AdapterError(f"{port}: adapter exited {code}: {_excerpt(err or out)}")
    return _parse(out, port)


def _run(argv: list[str], port: str, cwd: Path, timeout: int) -> tuple[int, str, str]:
    """Run ``argv``; on timeout kill the whole process group."""
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as exc:
        raise AdapterError(
            f"{port}: cannot run {credentials.redact(argv[0])}: {exc.strerror}"
        ) from None
    with process:
        try:
            out, err = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill(process)
            raise AdapterError(f"{port}: adapter did not finish in {timeout} seconds") from None
    return (
        process.returncode,
        out.decode("utf-8", errors="replace"),
        err.decode("utf-8", errors="replace"),
    )


def _kill(process: subprocess.Popen) -> None:
    if hasattr(os, "killpg"):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.kill()


def _excerpt(text: str) -> str:
    return credentials.redact(text.strip())[:_EXCERPT]


def _reject_constant(name: str) -> None:
    raise ValueError(f"{name} is not valid JSON")


def _parse(out: str, port: str) -> dict:
    """Parse stdout as exactly one valid envelope for ``port``."""
    try:
        env = json.loads(out, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise AdapterError(
            f"{port}: stdout is not exactly one JSON document: {_excerpt(out)!r}"
        ) from None
    broken = errors(validate(env))
    if not broken and env["port"] != port:
        broken = [Problem("port", f"answered for port '{env['port']}'", "error")]
    if broken:
        detail = "; ".join(f"{p.path or '(root)'}: {p.message}" for p in broken[:5])
        raise AdapterError(f"{port}: invalid envelope: {credentials.redact(detail)}")
    return env
