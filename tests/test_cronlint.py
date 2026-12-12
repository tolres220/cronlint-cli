import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from cronlint import (
    CronlintError,
    find_overlaps,
    load_file,
    main,
    parse_field,
    parse_line,
)


class ParseFieldTest(unittest.TestCase):
    def test_star_covers_range(self):
        self.assertEqual(parse_field("*", 0, 59), set(range(60)))

    def test_step_values(self):
        self.assertEqual(parse_field("*/20", 0, 59), {0, 20, 40})

    def test_list_and_range(self):
        self.assertEqual(parse_field("1,5-7", 0, 59), {1, 5, 6, 7})

    def test_names_resolve(self):
        names = {"mon": 1, "fri": 5}
        self.assertEqual(parse_field("mon-fri", 0, 7, names), {1, 2, 3, 4, 5})

    def test_reversed_range_rejected(self):
        with self.assertRaises(CronlintError):
            parse_field("10-5", 0, 59)

    def test_out_of_range_rejected(self):
        with self.assertRaises(CronlintError):
            parse_field("61", 0, 59)


class ParseLineTest(unittest.TestCase):
    def test_comment_returns_none(self):
        self.assertIsNone(parse_line("# backup", 1))

    def test_blank_returns_none(self):
        self.assertIsNone(parse_line("   ", 2))

    def test_short_line_rejected(self):
        with self.assertRaises(CronlintError):
            parse_line("0 3 * * *", 3)

    def test_sunday_seven_normalised(self):
        job = parse_line("0 3 * * 7 /usr/bin/backup", 4)
        self.assertEqual(job.dow, frozenset({0}))

    def test_fires_at_matches_hour_and_minute(self):
        job = parse_line("15 9 * * 2 echo ping", 5)
        self.assertTrue(job.fires_at(datetime(2025, 3, 11, 9, 15)))
        self.assertFalse(job.fires_at(datetime(2025, 3, 11, 9, 16)))


class OverlapTest(unittest.TestCase):
    def test_pairs_reported_once(self):
        jobs = [
            parse_line("0 9 * * * first", 1),
            parse_line("0 9 * * * second", 2),
            parse_line("30 9 * * * third", 3),
        ]
        overlaps = find_overlaps(jobs, datetime(2025, 3, 11, 8, 0), 120)
        self.assertEqual(len(overlaps), 1)
        self.assertEqual(overlaps[0]["lines"], [1, 2])
        self.assertEqual(overlaps[0]["first_hit"], "2025-03-11T09:00")

    def test_no_overlap_outside_window(self):
        jobs = [
            parse_line("0 9 * * * first", 1),
            parse_line("0 9 * * * second", 2),
        ]
        self.assertEqual(find_overlaps(jobs, datetime(2025, 3, 11, 10, 0), 30), [])


class LoadFileTest(unittest.TestCase):
    def test_bad_line_collected(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        handle.write("0 9 * * * ok\n61 9 * * * broken\n")
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        jobs, errors = load_file(handle.name)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(errors[0]["line"], 2)


class CliTest(unittest.TestCase):
    def write_crontab(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
        handle.write(text)
        handle.close()
        self.addCleanup(Path(handle.name).unlink)
        return handle.name

    def test_invalid_field_exits_one(self):
        path = self.write_crontab("61 9 * * * run\n")
        self.assertEqual(main([path, "--window", "30"]), 1)

    def test_json_report_clean_exit(self):
        path = self.write_crontab("0 9 * * * one\n5 9 * * * two\n")
        self.assertEqual(main([path, "--json", "--start", "2025-03-11T09:00"]), 0)

    def test_zero_window_exits_two(self):
        path = self.write_crontab("0 9 * * * one\n")
        self.assertEqual(main([path, "--window", "0"]), 2)
