"""One credential resolver for every engine script, and secret redaction.

Rules enforced here:

* A value comes from the process environment first, then from one user-level
  file of ``NAME=value`` lines. The file is the one named by
  ``CREO_SEO_CREDENTIALS_FILE``, otherwise ``credentials.env`` in
  :func:`engine_home` when that file exists.
* The engine never reads a ``.env`` file inside a project repository.
* Secret values never appear in messages: pass every message through
  :func:`redact`.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.parse import quote, quote_plus

FILE_ENV = "CREO_SEO_CREDENTIALS_FILE"
HOME_ENV = "CREO_SEO_HOME"
REDACTED = "[redacted]"
_MIN_SECRET = 4

_SECRET_NAME = re.compile(
    r"KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|SERVICE_ACCOUNT", re.IGNORECASE
)
# Names that hold a location or an identifier, not a secret.
_PLAIN_SUFFIXES = ("_URL", "_FILE", "_PATH", "_DIR", "_SITE", "_HOST", "_DOMAIN")

_QUERY_SECRET = re.compile(
    r"(?i)\b((?:api[-_]?key|key|access[-_]?token|refresh[-_]?token|token|"
    r"client[-_]?secret|secret|password|sig|signature)=)(?!\[redacted\])"
    r"[^&#\s'\"<>]+"
)
_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://)[^/\s?#'\"]*@")

# Secret values handed out by get(), so redact() knows them later.
_issued: set[str] = set()


class CredentialError(Exception):
    """A required credential is missing or its file is not acceptable."""

    exit_code = 3


def engine_home() -> Path:
    """The engine's user-level folder: ``CREO_SEO_HOME``, else ``~/.config/creo-seo``."""
    explicit = os.environ.get(HOME_ENV)
    return Path(explicit).expanduser() if explicit else Path.home() / ".config" / "creo-seo"


def default_path() -> Path:
    """The user-level credentials file used when the variable is not set."""
    return engine_home() / "credentials.env"


def credentials_file() -> Path | None:
    """The credentials file in effect, or None when there is none."""
    explicit = os.environ.get(FILE_ENV)
    path = Path(explicit).expanduser() if explicit else default_path()
    return path if path.is_file() else None


def _inside_repository(path: Path) -> bool:
    return any(
        (parent / marker).exists()
        for parent in path.resolve().parents
        for marker in (".git", ".creo")
    )


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def _read_file() -> dict[str, str]:
    path = credentials_file()
    if path is None:
        return {}
    if path.name == ".env" and _inside_repository(path):
        raise CredentialError(
            f"refusing to read {path}: the engine never reads a .env inside a project repository"
        )
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise CredentialError(
            f"cannot read the credentials file {path}: {type(exc).__name__}"
        ) from None
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        values[name.strip().removeprefix("export ").strip()] = _unquote(value.strip())
    return values


def _is_secret_name(name: str) -> bool:
    return not name.upper().endswith(_PLAIN_SUFFIXES)


def get(env_name: str, *, legacy: tuple[str, ...] = ()) -> str | None:
    """Return the value of ``env_name`` (or a legacy name), or None.

    Every name is tried in the environment before the file is consulted.
    An empty value counts as not set.
    """
    names = (env_name, *legacy)
    for source in (lambda: os.environ, _read_file):
        values = source()
        for name in names:
            value = values.get(name)
            if value:
                if _is_secret_name(name):
                    _issued.add(value)
                return value
    return None


def require(env_name: str, *, legacy: tuple[str, ...] = ()) -> str:
    """Like :func:`get`, but raise :class:`CredentialError` (exit code 3) when unset."""
    value = get(env_name, legacy=legacy)
    if value is None:
        also = f" (or {', '.join(legacy)})" if legacy else ""
        raise CredentialError(
            f"credential {env_name}{also} is not set: export it, or add "
            f"{env_name}=... to the file named by {FILE_ENV}"
        )
    return value


def _known_secrets() -> set[str]:
    secrets = set(_issued)
    secrets.update(
        value
        for name, value in os.environ.items()
        if name != FILE_ENV and _SECRET_NAME.search(name) and _is_secret_name(name)
    )
    try:
        secrets.update(v for k, v in _read_file().items() if _is_secret_name(k))
    except CredentialError:
        pass  # redaction must never fail; the reading path reports the problem
    for value in list(secrets):
        secrets.update(_embedded_secrets(value))
    return {s for s in secrets if len(s) >= _MIN_SECRET}


def _embedded_secrets(value: str) -> list[str]:
    """The private key inside an inline service-account JSON document."""
    if not value.startswith("{"):
        return []
    try:
        key = json.loads(value).get("private_key")
    except (ValueError, AttributeError):
        return []
    return [key, key.replace("\n", "\\n")] if isinstance(key, str) else []


def redact(text: str) -> str:
    """Remove known secret values, URL user info and secret query values."""
    text = str(text)
    forms: set[str] = set()
    for secret in _known_secrets():
        forms.update((secret, quote(secret, safe=""), quote_plus(secret)))
    for form in sorted(forms, key=len, reverse=True):
        text = text.replace(form, REDACTED)
    text = _USERINFO.sub(rf"\1{REDACTED}@", text)
    return _QUERY_SECRET.sub(rf"\1{REDACTED}", text)
