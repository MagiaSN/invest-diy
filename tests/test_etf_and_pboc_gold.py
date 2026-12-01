"""Regression tests for ETF exchange-completeness capping and PBoC gold IMF/SAFE comparison."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from investdiy.ashare_track_national_team_etf.analyze import latest_complete_day
from investdiy.cn_track_pboc_gold import analyze as pboc_analyze
from investdiy.common.csvio import write_rows


class EtfCompletenessTests(unittest.TestCase):
    def test_caps_at_earlier_exchange_when_one_exchange_lags(self):
        pool = {"510300": {}, "159919": {}}
        shares_sse_lag = {
            "510300": {"2026-11-27": 100.0},
            "159919": {"2026-11-27": 50.0, "2026-11-30": 51.0},
        }
        self.assertEqual(latest_complete_day(pool, shares_sse_lag), "2026-11-27")

        shares_szse_lag = {
            "510300": {"2026-11-26": 100.0, "2026-11-27": 102.0},
            "159919": {"2026-11-26": 50.0},
        }
        self.assertEqual(latest_complete_day(pool, shares_szse_lag), "2026-11-26")

        shares_both = {
            "510300": {"2026-11-27": 100.0, "2026-11-30": 102.0},
            "159919": {"2026-11-27": 50.0, "2026-11-30": 51.0},
        }
        self.assertEqual(latest_complete_day(pool, shares_both), "2026-11-30")


class PbocGoldCompareTests(unittest.TestCase):
    def test_compare_ignores_blank_fields_without_crashing(self):
        fields = ["month", "gold_10k_oz", "gold_usd_yi", "fx_usd_yi", "total_usd_yi"]
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            write_rows(data_dir / "imf.csv", [
                {"month": "2026-09", "gold_10k_oz": 7400.0, "gold_usd_yi": 2000.0, "fx_usd_yi": 32000.0, "total_usd_yi": 34000.0},
                {"month": "2026-10", "gold_10k_oz": 7410.0, "gold_usd_yi": "", "fx_usd_yi": "", "total_usd_yi": ""},
            ], fields)
            write_rows(data_dir / "safe.csv", [
                {"month": "2026-09", "gold_10k_oz": 7400.0, "gold_usd_yi": 2000.2, "fx_usd_yi": 32000.0, "total_usd_yi": 34000.0},
                {"month": "2026-10", "gold_10k_oz": 7410.0, "gold_usd_yi": 2100.0, "fx_usd_yi": 32100.0, "total_usd_yi": 34200.0},
            ], fields)
            with patch.object(pboc_analyze, "DATA", data_dir):
                rows, compare = pboc_analyze.load()
        self.assertEqual([r["month"] for r in rows], ["2026-09", "2026-10"])
        self.assertEqual(len(compare), 2)
        self.assertEqual(compare[1]["month"], "2026-10")
        self.assertEqual(compare[1]["imf_gold_10k_oz"], 7410.0)
        self.assertEqual(compare[1]["imf_gold_usd_yi"], "")
        self.assertEqual(compare[1]["match"], 1)


if __name__ == "__main__":
    unittest.main()
