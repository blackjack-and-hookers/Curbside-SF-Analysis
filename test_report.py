import unittest
from datetime import date, timedelta

from build import reconcile
from source import period


class RollingPeriodTests(unittest.TestCase):
    def test_leap_year_and_sunday_hour(self):
        prior, start, end = period(date(2025, 3, 2))
        self.assertEqual(prior, date(2023, 3, 1))
        days = [prior + timedelta(days=i) for i in range((end - prior).days)]
        rows = {
            "all_days": [{"day": str(d), "n": 4} for d in days],
            "meter_days": [{"day": "2025-02-23", "n": 3}],
            "hours": [{"dow": "0", "hour": "5", "n": 3}],
            "places": [{"n": 3}], "types": [{"description": "MTR", "n": 3}],
        }
        months, grid, areas, _ = reconcile(prior, start, end, rows)
        self.assertEqual(len(months), 24)
        self.assertEqual(len(grid), 168)
        self.assertEqual(grid[6 * 24 + 5]["meter_citations"], 3)
        self.assertEqual(areas[0]["area"], "")
        self.assertEqual(sum(r["calendar_occurrences"] for r in grid[::24]), 365)
        rows["types"][0]["n"] = 2
        with self.assertRaisesRegex(ValueError, "breakdowns"):
            reconcile(prior, start, end, rows)
        rows["all_days"].pop()
        with self.assertRaisesRegex(ValueError, "Missing"):
            reconcile(prior, start, end, rows)


if __name__ == "__main__":
    unittest.main()
