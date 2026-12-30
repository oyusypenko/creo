"""The only place in the engine that makes HTTP requests.

Rules enforced on every request and on every redirect hop:

1. Only ``http`` and ``https``.
2. The project's no-fetch list wins over everything (subdomains included).
3. The host must be allowed, or the URL's origin must equal ``local_url``.
4. The name is resolved once; the request is refused when ANY resolved address
   is not a public unicast address. The one exception is ``local_url``, and only
   when everything it resolves to is loopback.
5. The connection goes to the address that was checked. The original host name
   is used for the Host header, TLS server name and certificate check.
6. Size (raw and decoded) and total time are capped.
7. Secrets never appear in exception text or ``repr``.

Environment proxy settings are deliberately ignored: a proxy would resolve the
name again and defeat rule 5.
"""

from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
import threading
import time
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit, urlunsplit

from .credentials import redact

_PORTS = {"http": 80, "https": 443}
_REDIRECTS = (301, 302, 303, 307, 308)
_CHUNK = 65536
_METADATA = frozenset(
    ipaddress.ip_address(a)
    for a in ("169.254.169.254", "fd00:ec2::254", "100.100.100.200", "168.63.129.16")
)
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_SENSITIVE_HEADERS = ("authorization", "cookie", "key", "token", "secret")


class FetchRefused(Exception):
    """A request the policy does not allow. ``code`` names the rule."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(redact(message))
        self.code = code


class FetchError(Exception):
    """A permitted request failed (DNS, connection, TLS or protocol)."""

    def __init__(self, message: str) -> None:
        super().__init__(redact(message))


def _host_name(entry: str) -> str:
    """Normalise a host name, ``host:port`` or URL to a comparable host name."""
    entry = entry.strip().lower()
    wildcard = entry.startswith("*.")
    if wildcard:
        entry = entry[2:]
    if entry.count(":") > 1 and "//" not in entry and not entry.startswith("["):
        host = entry  # bare IPv6 address
    else:
        try:
            host = urlsplit(entry if "//" in entry else f"//{entry}").hostname or ""
        except ValueError:
            host = ""
    host = host.rstrip(".")
    if host and not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            host = ""
    return f"*.{host}" if wildcard and host else host


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        if scheme not in _PORTS or not parts.hostname:
            return None
        port = _PORTS[scheme] if parts.port is None else parts.port
    except ValueError:
        return None
    return scheme, _host_name(parts.netloc.rpartition("@")[2]), port


def _read_no_fetch(path: Path) -> list[str]:
    """One domain per line, ``#`` comments. An unreadable list refuses everything."""
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        raise FetchRefused(
            "no_fetch_list", f"the declared no-fetch list cannot be read: {path}"
        ) from None
    entries = (line.split("#", 1)[0].strip() for line in text.splitlines())
    return [entry for entry in entries if entry]


@dataclass
class FetchPolicy:
    """What may be requested. There is deliberately no "allow private" switch."""

    allowed_hosts: frozenset[str]
    local_url: str | None = None
    no_fetch: frozenset[str] = frozenset()
    max_bytes: int = 5_000_000
    timeout: float = 20.0
    max_redirects: int = 5
    user_agent: str = "creo-seo/2.0 (+site audit)"

    def __post_init__(self) -> None:
        self.allowed_hosts = frozenset(filter(None, map(_host_name, self.allowed_hosts)))
        self.no_fetch = frozenset(
            _host_name(e).removeprefix("*.").lstrip(".") for e in self.no_fetch
        ) - {""}

    @classmethod
    def from_contract(cls, contract, extra_hosts: Iterable[str] = ()) -> "FetchPolicy":
        """Contract hosts, the local-run URL of ``repo``, ``policy.no_fetch_file`` and extras."""
        no_fetch_file = contract.policy("no_fetch_file")
        no_fetch = _read_no_fetch(Path(contract.root) / no_fetch_file) if no_fetch_file else []
        repo = contract.repo or {}
        # The contract file declares it under [repo.commands].
        local_url = repo.get("local_url") or repo.get("commands", {}).get("local_url")
        return cls(
            allowed_hosts=frozenset([*contract.hosts, *extra_hosts]),
            local_url=local_url,
            no_fetch=frozenset(no_fetch),
        )

    def is_blocked(self, host: str) -> bool:
        return any(host == d or host.endswith(f".{d}") for d in self.no_fetch)

    def is_allowed(self, host: str) -> bool:
        if host in self.allowed_hosts:
            return True
        return any(
            e.startswith("*.") and host.endswith(e[1:]) for e in self.allowed_hosts
        )

    def is_local(self, url: str) -> bool:
        origin = _origin(url)
        return origin is not None and self.local_url is not None and origin == _origin(self.local_url)


@dataclass
class Response:
    """A final response. ``chain`` lists each redirect hop as (url, status)."""

    url: str
    final_url: str
    status: int
    headers: dict[str, str]
    body: bytes = field(repr=False)
    chain: list[tuple[str, int]]
    elapsed: float

    def __repr__(self) -> str:
        return (
            f"Response(status={self.status}, final_url={redact(self.final_url)!r}, "
            f"bytes={len(self.body)}, redirects={len(self.chain)})"
        )

    def text(self) -> str:
        """The body decoded with the declared charset, else UTF-8."""
        _, _, charset = self.headers.get("content-type", "").lower().partition("charset=")
        charset = charset.split(";")[0].strip().strip("\"'") or "utf-8"
        try:
            return self.body.decode(charset, errors="replace")
        except (LookupError, ValueError):
            return self.body.decode("utf-8", errors="replace")


@dataclass
class _Target:
    """A URL that passed the checks, with the addresses it may be sent to."""

    url: str
    scheme: str
    host: str
    port: int
    path: str
    addresses: list[tuple]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if ip in _METADATA:
        return False
    if ip.version == 6:
        embedded = ip.ipv4_mapped or ip.sixtofour
        if ip in _NAT64:
            embedded = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
        if embedded is not None and not _is_public(str(embedded)):
            return False
    return ip.is_global and not (
        ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local
    )


def _is_loopback(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback


def _check(url: str, policy: FetchPolicy) -> _Target:
    """Apply rules 1-4 to one URL and return where it may be sent."""
    url = url.strip()
    shown = redact(url)
    try:
        parts = urlsplit(url)
        scheme = parts.scheme.lower()
        parts.port  # raises ValueError on a bad port
    except ValueError:
        raise FetchRefused("host_not_allowed", f"invalid URL: {shown}") from None
    if scheme not in _PORTS:
        raise FetchRefused("scheme", f"only http and https are allowed: {shown}")
    origin = _origin(url)
    if origin is None or not origin[1] or "\\" in parts.netloc:
        raise FetchRefused("host_not_allowed", f"URL has no usable host: {shown}")
    _, host, port = origin
    if policy.is_blocked(host):
        raise FetchRefused("no_fetch_list", f"{host} is on the project's no-fetch list")
    local = policy.is_local(url)
    if not local and not policy.is_allowed(host):
        raise FetchRefused("host_not_allowed", f"{host} is not an allowed host")
    addresses = _resolve(host, port)
    check = _is_loopback if local else _is_public
    for *_, sockaddr in addresses:
        if not check(sockaddr[0]):
            raise FetchRefused(
                "private_address", f"{host} resolves to the non-public address {sockaddr[0]}"
            )
    path = quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~[]|")
    if parts.query:
        path += "?" + quote(parts.query, safe="/%:@!$&'()*+,;=-._~[]|?{}")
    netloc = parts.netloc.rpartition("@")[2]  # user info is never sent or kept
    clean = urlunsplit((scheme, netloc, parts.path, parts.query, ""))
    return _Target(clean, scheme, host, port, path, addresses)


def _resolve(host: str, port: int) -> list[tuple]:
    try:
        found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError) as exc:
        raise FetchError(f"cannot resolve {host}: {type(exc).__name__}") from None
    if not found:
        raise FetchError(f"cannot resolve {host}: no address")
    return found


class _Connection(http.client.HTTPConnection):
    """Connects to already-checked addresses; never looks the name up again."""

    def __init__(self, target: _Target, deadline: float) -> None:
        super().__init__(target.host, target.port)
        self.default_port = _PORTS[target.scheme]  # controls the Host header
        self._target = target
        self._deadline = deadline
        self.raw_socket: socket.socket | None = None

    def connect(self) -> None:
        last: OSError = OSError("no address")
        for family, kind, proto, _, sockaddr in self._target.addresses:
            sock = socket.socket(family, kind, proto)
            try:
                sock.settimeout(_remaining(self._deadline))
                sock.connect(sockaddr)
                if self._target.scheme == "https":
                    context = ssl.create_default_context()
                    sock = context.wrap_socket(sock, server_hostname=self._target.host)
            except OSError as exc:
                sock.close()
                last = exc
                continue
            self.sock = self.raw_socket = sock
            return
        raise last


def _remaining(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError("deadline passed")
    return left


def _abort(connection: _Connection) -> None:
    """Deadline watchdog: unblocks a read that a slow server keeps alive."""
    if connection.raw_socket is not None:
        try:
            socket.socket.shutdown(connection.raw_socket, socket.SHUT_RDWR)
        except OSError:
            pass


def _decoder(encoding: str, head: bytes):
    if encoding in ("gzip", "x-gzip"):
        return zlib.decompressobj(16 + zlib.MAX_WBITS)
    zlib_wrapped = len(head) > 1 and head[0] == 0x78 and int.from_bytes(head[:2], "big") % 31 == 0
    return zlib.decompressobj(zlib.MAX_WBITS if zlib_wrapped else -zlib.MAX_WBITS)


def _decode(body: bytes, encoding: str, limit: int) -> bytes:
    """Undo gzip or deflate without ever producing more than ``limit`` bytes."""
    if encoding not in ("gzip", "x-gzip", "deflate") or not body:
        return body
    out = bytearray()
    while body:
        decoder = _decoder(encoding, body)
        try:
            out += decoder.decompress(body, limit + 1 - len(out))
        except zlib.error:
            raise FetchError(f"the {encoding} body is corrupt") from None
        if len(out) > limit:
            raise FetchRefused("too_large", f"decoded body is larger than {limit} bytes")
        if not decoder.eof:
            raise FetchError(f"the {encoding} body is truncated")
        body = decoder.unused_data if encoding != "deflate" else b""
    return bytes(out)


def _read(response: http.client.HTTPResponse, policy: FetchPolicy, deadline: float) -> bytes:
    declared = response.length
    if declared is not None and declared > policy.max_bytes:
        raise FetchRefused("too_large", f"body is larger than {policy.max_bytes} bytes")
    body = bytearray()
    while chunk := response.read1(_CHUNK):
        body += chunk
        if len(body) > policy.max_bytes:
            raise FetchRefused("too_large", f"body is larger than {policy.max_bytes} bytes")
        _remaining(deadline)
    _remaining(deadline)
    if response.length:
        raise FetchError("the connection closed before the whole body arrived")
    return bytes(body)


def _headers_of(response: http.client.HTTPResponse) -> dict[str, str]:
    headers: dict[str, str] = {}
    for name, value in response.getheaders():
        key = name.lower()
        headers[key] = f"{headers[key]}, {value}" if key in headers else value
    return headers


def _send(
    target: _Target,
    method: str,
    headers: dict,
    data: bytes | None,
    follow: bool,
    policy: FetchPolicy,
    deadline: float,
) -> tuple[int, dict[str, str], bytes]:
    """One request and response. The body of a redirect to be followed is not read."""
    connection = _Connection(target, deadline)
    watchdog = response = None
    shown = redact(target.url)
    try:
        watchdog = threading.Timer(_remaining(deadline), _abort, (connection,))
        watchdog.daemon = True
        watchdog.start()
        connection.request(method, target.path, body=data, headers=headers)
        response = connection.getresponse()
        _remaining(deadline)  # headers cut off by the watchdog are not an answer
        found = _headers_of(response)
        body = b""
        redirect = follow and response.status in _REDIRECTS and bool(found.get("location"))
        if method != "HEAD" and not redirect:
            raw = _read(response, policy, deadline)
            encoding = found.get("content-encoding", "").strip().lower()
            body = _decode(raw, encoding, policy.max_bytes)
        return response.status, found, body
    except (FetchRefused, FetchError):
        raise
    except (OSError, http.client.HTTPException, ValueError) as exc:
        if isinstance(exc, TimeoutError) or time.monotonic() >= deadline:
            raise FetchRefused("timeout", f"no complete answer in {policy.timeout}s: {shown}") from None
        # The exception text can echo the URL or a header value: keep the type only.
        raise FetchError(f"request failed ({type(exc).__name__}): {shown}") from None
    finally:
        if watchdog is not None:
            watchdog.cancel()
        if response is not None:
            response.close()
        connection.close()


def _without_sensitive(headers: dict) -> dict:
    return {
        k: v for k, v in headers.items()
        if not any(word in k.lower() for word in _SENSITIVE_HEADERS)
    }


def fetch(
    url: str,
    policy: FetchPolicy,
    *,
    method: str = "GET",
    headers: dict | None = None,
    user_agent: str | None = None,
    follow: bool = True,
    data: bytes | None = None,
    content_type: str | None = None,
) -> Response:
    """Request ``url`` under ``policy``; redirects are followed by hand and re-checked.

    Credential-like headers are dropped when a redirect changes the origin, and
    a caller cannot override the Host header. ``policy.timeout`` covers the whole
    call, all hops together. A request with a body (``data``) is never sent
    again: a redirect answer to it is returned as it is.
    """
    started = time.monotonic()
    deadline = started + policy.timeout
    method = method.upper()
    send = {"User-Agent": user_agent or policy.user_agent, "Accept": "*/*",
            "Accept-Encoding": "gzip"}
    extra = dict(headers or {})
    if content_type is not None:
        extra = {k: v for k, v in extra.items() if k.lower() != "content-type"}
        extra["Content-Type"] = content_type
    follow = follow and data is None
    for name, value in extra.items():
        if name.lower() != "host":
            for existing in [k for k in send if k.lower() == name.lower()]:
                del send[existing]
            send[name] = value
    chain: list[tuple[str, int]] = []
    target = _check(url, policy)
    while True:
        status, found, body = _send(target, method, send, data, follow, policy, deadline)
        if not (follow and status in _REDIRECTS and found.get("location")):
            return Response(url, target.url, status, found, body, chain,
                            time.monotonic() - started)
        chain.append((target.url, status))
        if len(chain) > policy.max_redirects:
            raise FetchRefused(
                "too_many_redirects", f"more than {policy.max_redirects} redirects from {redact(url)}"
            )
        try:
            location = urljoin(target.url, found["location"])
        except ValueError:
            raise FetchRefused("host_not_allowed", "redirect to an invalid URL") from None
        following = _check(location, policy)
        if _origin(following.url) != _origin(target.url):
            send = _without_sensitive(send)
        if status == 303 and method != "HEAD" or status in (301, 302) and method == "POST":
            method = "GET"
        target = following
