import unittest

from cronlint import CronlintError, parse_field


class StepFieldTest(unittest.TestCase):
    def test_step_with_range(self):
        self.assertEqual(parse_field("10-20/5", 0, 59), {10, 15, 20})

    def test_step_past_end_of_range(self):
        self.assertEqual(parse_field("5/30", 0, 59), {5, 35})

    def test_zero_step_rejected(self):
        with self.assertRaises(CronlintError):
            parse_field("*/0", 0, 59)

    def test_empty_segment_rejected(self):
        with self.assertRaises(CronlintError):
            parse_field("1,,5", 0, 59)
