"""Validate crontab schedules and report jobs that fire in the same minute."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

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


def load_file(path):
    """Return (jobs, errors) for a crontab file."""
    text = Path(path).read_text(encoding="utf-8")
    jobs, errors = [], []
    for number, line in enumerate(text.splitlines(), start=1):
        try:
            job = parse_line(line, number)
        except CronlintError as exc:
            errors.append({"line": number, "reason": str(exc), "text": line.strip()})
            continue
        if job is not None:
            jobs.append(job)
    return jobs, errors


def find_overlaps(jobs, start, window):
    """Report every pair of jobs that share a firing minute in the window."""
    commands = {job.line_no: job.command for job in jobs}
    hits = {}
    for offset in range(window):
        moment = start + timedelta(minutes=offset)
        active = [job for job in jobs if job.fires_at(moment)]
        for index, first in enumerate(active):
            for second in active[index + 1:]:
                key = (first.line_no, second.line_no)
                hits.setdefault(key, moment)
    return [
        {
            "lines": [key[0], key[1]],
            "commands": [commands[key[0]], commands[key[1]]],
            "first_hit": moment.isoformat(timespec="minutes"),
        }
        for key, moment in sorted(hits.items())
    ]


def build_parser():
    parser = argparse.ArgumentParser(
        prog="cronlint",
        description="Validate crontab fields and flag schedules that collide.",
    )
    parser.add_argument("crontab", type=Path, help="path to the crontab file")
    parser.add_argument(
        "--window",
        type=int,
        default=60,
        help="minutes to scan for collisions (default: 60)",
    )
    parser.add_argument("--start", help="ISO timestamp for the first scanned minute")
    parser.add_argument("--json", action="store_true", help="emit a JSON report")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.window < 1:
        print("window must be at least 1 minute", file=sys.stderr)
        return 2
    if args.start:
        start = datetime.fromisoformat(args.start)
    else:
        start = datetime.now().replace(second=0, microsecond=0)
    jobs, errors = load_file(args.crontab)
    overlaps = find_overlaps(jobs, start, args.window)
    if args.json:
        report = {
            "window": args.window,
            "jobs": len(jobs),
            "errors": errors,
            "overlaps": overlaps,
        }
        print(json.dumps(report, indent=2))
    else:
        for item in errors:
            print("line %d: %s" % (item["line"], item["reason"]))
        for item in overlaps:
            print(
                "overlap: lines %d and %d at %s"
                % (item["lines"][0], item["lines"][1], item["first_hit"])
            )
        print(
            "%d jobs, %d errors, %d overlaps in %d minutes"
            % (len(jobs), len(errors), len(overlaps), args.window)
        )
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
