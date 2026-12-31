"""On which days a five-field cron expression fires. Standard library only.

``parse`` answers None for anything it does not fully understand: the caller
reports that as not read, never as fine.
"""

from __future__ import annotations

from dataclasses import dataclass

WEEKDAYS = ("sun", "mon", "tue", "wed", "thu", "fri", "sat")   # cron numbers, 0 is Sunday
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


@dataclass(frozen=True)
class Days:
    monthdays: frozenset[int]
    months: frozenset[int]
    weekdays: frozenset[int]        # 0 = Sunday .. 6 = Saturday
    union: bool                     # both day fields restricted: either one fires

    @property
    def every_day(self) -> bool:
        dom, dow = len(self.monthdays) == 31, len(self.weekdays) == 7
        return len(self.months) == 12 and ((dom or dow) if self.union else (dom and dow))


def _field(text: str, low: int, high: int, names: dict[str, int]) -> set[int] | None:
    def number(word: str) -> int | None:
        value = names.get(word.lower(), int(word) if word.isascii() and word.isdigit() else None)
        return value if value is not None and low <= value <= high else None

    found: set[int] = set()
    for part in text.split(","):
        span, slash, step = part.partition("/")
        if slash and not (step.isascii() and step.isdigit() and int(step) > 0):
            return None
        if span == "*":
            first, last = low, high
        else:
            start, dash, end = span.partition("-")
            first = number(start)
            last = number(end) if dash else (high if slash else first)
            if first is None or last is None or last < first:
                return None
        found.update(range(first, last + 1, int(step) if slash else 1))
    return found


def parse(text: str) -> Days | None:
    fields = str(text).split()
    if len(fields) != 5:
        return None
    weekday_names = {name: number for number, name in enumerate(WEEKDAYS)}
    month_names = {name: number for number, name in enumerate(MONTHS, 1)}
    minute, hour = _field(fields[0], 0, 59, {}), _field(fields[1], 0, 23, {})
    monthdays = _field(fields[2], 1, 31, {})
    months = _field(fields[3], 1, 12, month_names)
    weekdays = _field(fields[4], 0, 7, weekday_names)
    if None in (minute, hour, monthdays, months, weekdays):
        return None
    union = not fields[2].startswith("*") and not fields[4].startswith("*")
    return Days(frozenset(monthdays), frozenset(months),
                frozenset(d % 7 for d in weekdays), union)
