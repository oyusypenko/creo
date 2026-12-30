"""robots.txt read by user-agent group (RFC 9309).

Rules enforced:

* rules belong to the user-agent lines before them; consecutive user-agent
  lines share one group; repeated groups for one agent merge
* a group naming an agent REPLACES the ``*`` group for that agent
* the longest matching rule wins, Allow wins a tie, ``*`` and ``$`` work
* no matching group or rule means allowed
"""

from __future__ import annotations

import re
import string
from dataclasses import dataclass, field
from urllib.parse import quote

_UNRESERVED = set(string.ascii_letters + string.digits + "-._~")


def normalize_path(value: str) -> str:
    """Make percent-encoding comparable: encode non-ASCII, decode escaped
    unreserved characters, upper-case the remaining escapes."""
    value = quote(value, safe=string.punctuation)

    def fix(match: re.Match) -> str:
        char = chr(int(match.group(1), 16))
        return char if char in _UNRESERVED else match.group(0).upper()

    return re.sub(r"%([0-9A-Fa-f]{2})", fix, value)


def agent_token(user_agent: str) -> str:
    """Product token of a user-agent name: "Googlebot/2.1" -> "googlebot"."""
    user_agent = user_agent.strip()
    if user_agent.startswith("*"):
        return "*"
    match = re.match(r"[A-Za-z_-]+", user_agent)
    return match.group(0).lower() if match else user_agent.lower()


def _matches(pattern: str, path: str) -> bool:
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = ".*".join(re.escape(part) for part in body.split("*"))
    return re.match(regex + (r"\Z" if anchored else ""), path) is not None


@dataclass
class Group:
    """The merged rules of one user-agent token."""

    agent: str
    rules: list[tuple[bool, str]] = field(default_factory=list)  # (allow, pattern)

    def is_allowed(self, path: str) -> bool:
        path = normalize_path(path or "/")
        best_length, allowed = -1, True
        for allow, pattern in self.rules:
            if not _matches(pattern, path):
                continue
            if len(pattern) > best_length or (len(pattern) == best_length and allow):
                best_length, allowed = len(pattern), allow
        return allowed


@dataclass
class Robots:
    """A parsed robots.txt."""

    groups: dict[str, Group] = field(default_factory=dict)
    sitemaps: list[str] = field(default_factory=list)

    def group_for(self, user_agent: str) -> Group | None:
        """The agent's own group, else the ``*`` group, else None."""
        return self.groups.get(agent_token(user_agent)) or self.groups.get("*")

    def is_allowed(self, user_agent: str, path: str) -> bool:
        group = self.group_for(user_agent)
        return group.is_allowed(path) if group else True

    def lost_rules(self, user_agent: str) -> list[str]:
        """``*`` disallow patterns that the agent's own group leaves open.

        The site root ("/") is left out: opening it for one agent is a choice
        that the root check reports on its own.
        """
        own = self.groups.get(agent_token(user_agent))
        star = self.groups.get("*")
        if own is None or star is None or own is star:
            return []
        lost = []
        for allow, pattern in star.rules:
            if allow or pattern in ("/", "/*"):
                continue
            sample = pattern.rstrip("$").replace("*", "x")
            if not sample.startswith("/"):
                sample = "/" + sample
            if not star.is_allowed(sample) and own.is_allowed(sample) and pattern not in lost:
                lost.append(pattern)
        return lost


def disallow_all() -> Robots:
    """What a robots.txt that cannot be read because of a server error means."""
    return Robots({"*": Group("*", [(False, "/")])})


def parse(text: str) -> Robots:
    robots = Robots()
    agents: list[str] = []
    in_rules = False
    for line in text.lstrip("\ufeff").splitlines():
        line = line.split("#", 1)[0].strip()
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "sitemap":
            if value and value not in robots.sitemaps:
                robots.sitemaps.append(value)
        elif key == "user-agent":
            if in_rules:
                agents, in_rules = [], False
            agents.append(agent_token(value))
            robots.groups.setdefault(agents[-1], Group(agents[-1]))
        elif key in ("allow", "disallow") and agents:
            in_rules = True
            if value:  # an empty value restricts nothing
                for agent in dict.fromkeys(agents):
                    robots.groups[agent].rules.append((key == "allow", normalize_path(value)))
    return robots
