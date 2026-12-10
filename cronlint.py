"""Validate crontab schedules and report jobs that fire in the same minute."""

from __future__ import annotations

from dataclasses import dataclass

MONTH_NAMES = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
DOW_NAMES = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
FIELDS = (
    ("minute", 0, 59, None),
    ("hour", 0, 23, None),
    ("day of month", 1, 31, None),
    ("month", 1, 12, MONTH_NAMES),
    ("day of week", 0, 7, DOW_NAMES),
)


class CronlintError(ValueError):
    """Raised when a field or line cannot be parsed."""


def resolve_value(token, low, high, names):
    text = token.strip().lower()
    if names and text in names:
        return names[text]
    if not text.isdigit():
        raise CronlintError("unrecognised value %r" % token)
    value = int(text)
    if not low <= value <= high:
        raise CronlintError("value %d outside %d..%d" % (value, low, high))
    return value


def parse_field(token, low, high, names=None):
    """Expand one cron field into the set of integers it matches."""
    if not token:
        raise CronlintError("empty field")
    values = set()
    for part in token.split(","):
        if not part:
            raise CronlintError("empty segment in %r" % token)
        body, slash, step_text = part.partition("/")
        step = 1
        if slash:
            if not step_text.isdigit() or int(step_text) < 1:
                raise CronlintError("bad step in %r" % part)
            step = int(step_text)
        if body == "*":
            start, end = low, high
        elif "-" in body:
            left, _, right = body.partition("-")
            start = resolve_value(left, low, high, names)
            end = resolve_value(right, low, high, names)
            if start > end:
                raise CronlintError("reversed range in %r" % part)
        else:
            start = resolve_value(body, low, high, names)
            end = high if step > 1 else start
        values.update(range(start, end + 1, step))
    return values


@dataclass(frozen=True)
class Job:
    """One crontab entry with its expanded schedule."""

    line_no: int
    raw: str
    minute: frozenset
    hour: frozenset
    dom: frozenset
    month: frozenset
    dow: frozenset
    command: str

    def fires_at(self, moment):
        if moment.month not in self.month:
            return False
        if moment.day not in self.dom:
            return False
        if (moment.weekday() + 1) % 7 not in self.dow:
            return False
        return moment.hour in self.hour and moment.minute in self.minute


def parse_line(text, line_no):
    """Return a Job for a schedule line, or None for blanks and comments."""
    stripped = text.strip()
    if not stripped or stripped.startswith("#"):
        return None
    parts = stripped.split(None, 5)
    if len(parts) < 6:
        raise CronlintError("expected five fields and a command")
    command = parts[5].strip()
    if not command:
        raise CronlintError("empty command")
    expanded = []
    for token, (_, low, high, names) in zip(parts[:5], FIELDS):
        expanded.append(parse_field(token, low, high, names))
    minute, hour, dom, month, dow = expanded
    dow = {0 if value == 7 else value for value in dow}
    return Job(
        line_no,
        stripped,
        frozenset(minute),
        frozenset(hour),
        frozenset(dom),
        frozenset(month),
        frozenset(dow),
        command,
    )
