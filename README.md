# cronlint-cli

A small crontab linter. It expands every schedule, checks field ranges, and
reports jobs that land in the same minute inside a scan window.

## Quick start

    python -m cronlint crontab.txt --window 60

Given this crontab:

    0 9 * * 1-5 /usr/local/bin/report
    0 9 * * * /usr/local/bin/report --full
    30 2 * * * /usr/local/bin/vacuum
    */15 * * * * /usr/local/bin/poll

the run prints:

    overlap: lines 1 and 2 at 2025-03-11T09:00
    4 jobs, 0 errors, 1 overlaps in 60 minutes

## What it checks

- field ranges: minute 0-59, hour 0-23, day 1-31, month 1-12, weekday 0-7
- lists, ranges, steps and month/weekday names (`mon-fri`, `*/15`)
- lines that are too short, have an empty command, or use a reversed range
- collisions: any two jobs that fire in the same minute of the scan window

Weekday 7 is folded into 0, so `0 3 * * 7` and `0 3 * * 0` are the same
schedule. Comments and blank lines are skipped without a warning.

## Flags

| flag | default | meaning |
| --- | --- | --- |
| `crontab` | required | path to the crontab file |
| `--window` | `60` | minutes to scan, starting at `--start` |
| `--start` | now | ISO timestamp for the first scanned minute |
| `--json` | off | emit the full report as JSON |

## Exit codes

- `0` clean parse, with or without overlaps
- `1` at least one field or line failed to parse
- `2` bad arguments, such as a window below one minute

## JSON report

`--json` writes the job count, one entry per parse error, and one entry per
colliding pair with its first matching minute:

    {
      "window": 60,
      "jobs": 4,
      "errors": [],
      "overlaps": [{"lines": [1, 2], "commands": ["..."], "first_hit": "..."}]
    }

## How it works

Each field expands into a set of integers. A job fires when the month, day,
hour, minute and weekday of a candidate timestamp all appear in those sets.
The scanner walks the window one minute at a time and records each pair once,
at the first minute both jobs fire.

## Tests

    python -m unittest discover -s tests -t .

## Limits

Day-of-month and weekday are treated as independent filters, not the POSIX
OR rule. Schedules are evaluated in local time; no timezone conversion.
