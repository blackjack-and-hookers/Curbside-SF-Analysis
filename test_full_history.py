"""Audit ranking scope using a mix of dated and undated violations."""

import gzip
import json
import tempfile
import unittest
from pathlib import Path

import duckdb

from full_history import rank


class RankTests(unittest.TestCase):
    def test_all_types_and_exact_code_agree_with_source(self):
        with duckdb.connect() as db, tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            db.sql("""CREATE TABLE records(issue DATE, local_hour INTEGER, id INTEGER, address VARCHAR, block VARCHAR);
                INSERT INTO records VALUES
                    ('2026-11-20', 10, 1, '100 MAIN ST', '100 block MAIN ST'),
                    ('2026-11-20', 10, 2, '110 MAIN ST', '100 block MAIN ST'),
                    ('2026-11-20', 11, 1, '100 MAIN ST', '100 block MAIN ST'),
                    ('2026-11-21', 10, 2, '200 MAIN ST', '200 block MAIN ST'),
                    (NULL, NULL, 1, '100 MAIN ST', '100 block MAIN ST'),
                    ('2026-11-21', 10, 2, NULL, NULL)""")
            for grain, year in [("all", None), ("hour", None), ("date", 2026)]:
                rank(db, folder, grain, year)

            def result(file):
                return json.loads(gzip.decompress((folder / file).read_bytes()))

            self.assertIn(["all", -1, "100 block MAIN ST", 4], result("top-block-all.json.gz"))
            self.assertIn(["all", 1, "100 MAIN ST", 3], result("top-address-all.json.gz"))
            self.assertIn(["10", -1, "100 block MAIN ST", 2], result("top-block-hour.json.gz"))
            self.assertIn(["2026-11-20", 2, "110 MAIN ST", 1], result("top-address-date-2026.json.gz"))
