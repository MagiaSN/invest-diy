"""A survey's company ranking and a reported lower bound must not become point estimates."""
import unittest
from unittest.mock import patch

from investdiy.cn_track_battery_schedule.__main__ import catl_rows, citi_a_rows, followup_fields, market_rows
from investdiy.cn_track_battery_schedule.actuals import (
    cabia_sales_rows,
    cnesa_install_rows,
    cnevpost_sales_rows,
    cnevpost_table_rows,
    cv_install_rows,
)
from investdiy.cn_track_battery_schedule.sources import CATL_FOLLOWUPS, CITI_A_REPORT, Report


class ScheduleTests(unittest.TestCase):
    def test_january_revision_belongs_to_previous_year(self):
        report = Report("2026-01", "2025-12-25", "td", "https://example.com/release")
        text = ("预计1月中国锂电全市场（储能+动力+消费）总排产约80GWh。"
                "锂电池A排产量45GWh。12月中国锂电全市场实际总排产从上月报告的78GWh下修至72GWh附近。")
        current, producer, revision = market_rows(report, text)
        self.assertEqual((producer["month"], producer["attribution"], producer["gwh"]), ("2026-01", "survey_a", "45"))
        self.assertEqual((current["month"], current["gwh"]), ("2026-01", "80"))
        self.assertEqual((revision["month"], revision["gwh"], revision["previous_plan_gwh"],
                          revision["qualifier"]), ("2025-12", "72", "78", "revised_approx"))

    def test_named_company_bounds_and_anonymous_figures(self):
        report = Report("2026-05", "2026-05-27", "caiwen", "https://example.com/company")
        row, = catl_rows(report, "宁德时代（300750.SZ）发布新品。5月排产首次突破80GWh")
        self.assertEqual((row["gwh"], row["qualifier"]), ("80", "above"))
        with self.assertRaises(ValueError):
            catl_rows(report, "5月锂电池A排产量80GWh。宁德时代发布新品。")

    def test_multiple_months_in_a_single_company_report(self):
        body = ("CATL一家，下半年预期上升。逐月排产如下：8月110GWh（7月才95GWh），"
                "9月120GWh，10月和11月双双站上130GWh。")
        expected = ["95", "110", "120", "130", "130"]
        for month, value in zip(range(7, 12), expected):
            with self.subTest(month=month):
                report = Report(f"2026-{month:02d}", "2026-08-18", "citi_ze", "https://example.com/report")
                row, = catl_rows(report, body)
                self.assertEqual((row["month"], row["gwh"]), (report.month, value))

    def test_market_total_requires_consumer_batteries_and_china_scope(self):
        report = Report("2025-03", "2025-03-01", "td", "https://example.com/report")
        other = "2025年3月中国电池厂动力+储能产量88GWh。2025年3月全球市场动力+储能+消费类电池排产量130GWh。"
        with self.assertRaises(ValueError):
            market_rows(report, other)
        row, = market_rows(report, other + "2025年3月中国市场动力+储能+消费类电池排产量99GWh。")
        self.assertEqual(row["gwh"], "99")

    def test_named_revision_and_chemistry_totals(self):
        report = Report("2026-11", "2026-11-22", "autosupplier", "https://example.com/company")
        body = "宁德时代将2026年11月产量计划由月初的80GWh（20GWh三元+60GWh磷酸铁锂）下调至77GWh（20GWh三元+57GWh磷酸铁锂）"
        row, = catl_rows(report, body)
        self.assertEqual((row["gwh"], row["prior_lfp_gwh"], row["lfp_gwh"], row["ncm_gwh"]), ("77", "60", "57", "20"))
        with self.assertRaises(ValueError):
            catl_rows(report, body.replace("57GWh", "58GWh"))

    def test_followup_requires_named_forecast(self):
        report = CATL_FOLLOWUPS[1]
        sector = "已下调2026年10月电池产量管道预测，前五大电池厂商环比仅升1%。"
        with self.assertRaises(ValueError):
            followup_fields(report, sector)
        fields = followup_fields(report, sector + "该行下调宁德时代(03750)、中创新航及EVE的产量管道预测。")
        self.assertEqual(fields["followup_kind"], "cut")
        self.assertNotIn("gwh", fields)

    def test_survey_a_is_bound_to_the_target_month_in_a_compilation(self):
        report = Report("2025-07", "2025-10-22", "tiger", "https://example.com/review")
        june = "2025年6月中国市场动力+储能+消费类电池排产量60GWh，锂电池A排产量22GWh。"
        july = "2025年7月中国市场动力+储能+消费类电池排产量80GWh。"
        august = "2025年8月中国电池厂动力+储能产量90GWh；锂电池A排产量31GWh。"
        self.assertEqual(len(market_rows(report, june + july + august)), 1)
        _, row = market_rows(report, june + july + "锂电池A排产量27GWh。" + august)
        self.assertEqual((row["series"], row["month"], row["attribution"], row["gwh"]),
                         ("catl", "2025-07", "survey_a", "27"))

    def test_citi_company_a_has_its_own_attribution_and_chemistry(self):
        body = "排产表里老大（图注匿名化处理为A公司）8月排产从70GWh升到80GWh"
        parts = [{"month": "2026-08", "lfp_gwh": "60", "ncm_gwh": "20"}]
        with patch("investdiy.common.csvio.read_rows", return_value=parts):
            july, august = citi_a_rows(CITI_A_REPORT, body)
            self.assertEqual((july["month"], july["gwh"], july["attribution"]), ("2026-07", "70", "citi_a"))
            self.assertEqual((august["month"], august["lfp_gwh"], august["ncm_gwh"]), ("2026-08", "60", "20"))
            with self.assertRaises(ValueError):
                citi_a_rows(CITI_A_REPORT, body.replace("80GWh", "81GWh"))


class ActualsTests(unittest.TestCase):
    def test_cnevpost_tables_parse_installations_exports_and_chemistry(self):
        html = """
        <script type="application/ld+json">{"name":"China Monthly Power Battery Installations Data"}</script>
        <table><tr><th>Month</th><th>2024</th><th>2025</th><th>2026</th></tr>
               <tr><td>January</td><td>32.3</td><td>38.8</td><td>42.0</td></tr></table>
        <script type="application/ld+json">{"name":"China Monthly Power Battery Installations: Ternary vs LFP (2020-2026)"}</script>
        <table><tr><th>Month</th><th>Ternary (GWh)</th><th>LFP (GWh)</th></tr>
               <tr><td>Jan 2025</td><td>8.5</td><td>30.2</td></tr>
               <tr><td>Jan 2026</td><td>9.4</td><td>32.7</td></tr></table>
        <script type="application/ld+json">{"name":"China Monthly Power Battery and Energy Storage Battery Exports Data"}</script>
        <table><tr><th>Month</th><th>2024</th><th>2025</th><th>2026</th></tr>
               <tr><td>January</td><td>10.0</td><td>17.5</td><td>24.1</td></tr></table>
        <script type="application/ld+json">{"name":"China Monthly Power Battery Exports Data"}</script>
        <table><tr><th>Month</th><th>2024</th><th>2025</th><th>2026</th></tr>
               <tr><td>January</td><td>7.0</td><td>11.1</td><td>17.7</td></tr></table>
        <script type="application/ld+json">{"name":"China Monthly Power Battery Exports: Ternary vs LFP (2023-2026)"}</script>
        <table><tr><th>Month</th><th>Ternary (GWh)</th><th>LFP (GWh)</th></tr>
               <tr><td>Jan 2026</td><td>7.0</td><td>10.7</td></tr></table>
        <script type="application/ld+json">{"name":"China Monthly Energy Storage Battery Exports Data"}</script>
        <table><tr><th>Month</th><th>2024</th><th>2025</th><th>2026</th></tr>
               <tr><td>January</td><td>3.0</td><td>6.4</td><td>6.4</td></tr></table>
        """
        rows = cnevpost_table_rows(html, "2026-11-19", "https://example.com/cabia")
        by_key = {(r["series"], r["month"]): r for r in rows}
        self.assertNotIn(("power_install", "2024-01"), by_key)
        self.assertEqual((by_key["power_install", "2026-01"]["gwh"],
                          by_key["power_install", "2026-01"]["lfp_gwh"],
                          by_key["power_install", "2026-01"]["ncm_gwh"]), ("42.0", "32.7", "9.4"))
        self.assertEqual((by_key["power_export", "2026-01"]["gwh"],
                          by_key["power_export", "2026-01"]["lfp_gwh"],
                          by_key["power_export", "2026-01"]["ncm_gwh"]), ("17.7", "10.7", "7.0"))
        self.assertEqual(by_key["storage_export", "2026-01"]["gwh"], "6.4")
        with self.assertRaises(ValueError):
            cnevpost_table_rows(html.replace("<td>6.4</td></tr></table>", "<td>9.9</td></tr></table>"),
                                "2026-11-19", "https://example.com/cabia")

    def test_cnevpost_sales_prose_parses_and_checks_sum(self):
        html = """
        <p>Combined sales of the 2 battery categories reached 223.1 GWh in August.</p>
        <p>EV battery sales totaled 146.8 GWh, up 48.5%. Energy storage battery sales jumped 114.3% year-on-year to 76.3 GWh.</p>
        <p>Cumulative sales in the first 8 months reached 1,459.0 GWh. Power battery sales were 937.2 GWh.</p>
        """
        power, storage = cnevpost_sales_rows("2026-08", html, "2026-09-16", "https://example.com/aug")
        self.assertEqual((power["series"], power["gwh"]), ("power_sales", "146.8"))
        self.assertEqual((storage["series"], storage["gwh"]), ("storage_sales", "76.3"))
        with self.assertRaises(ValueError):
            cnevpost_sales_rows("2026-08", html.replace("76.3", "80.0"), "2026-09-16", "https://example.com/aug")

    def test_cabia_chinese_sales_supports_other_and_storage_wording(self):
        report_2025 = Report("2025-06", "2025-07-10", "cabia", "https://example.com/202506")
        body_2025 = ("销量方面：6月，我国动力和其他电池销量为131.4GWh，环比增长6.3%。"
                     "其中，动力电池销量为94.1GWh，占总销量71.6%；其他电池销量为37.4GWh，占总销量28.4%。")
        p25, s25 = cabia_sales_rows(report_2025, body_2025)
        self.assertEqual((p25["gwh"], s25["gwh"]), ("94.1", "37.4"))

        report_2026 = Report("2026-02", "2026-03-12", "cabia", "https://example.com/202602")
        body_2026 = ("2月我国动力和储能电池销量为113.2GWh。其中，动力电池销量为74.5GWh；"
                     "储能电池销量为38.6GWh。1-2月，我国动力和储能电池累计销量为262.0GWh。")
        p26, s26 = cabia_sales_rows(report_2026, body_2026)
        self.assertEqual((p26["gwh"], s26["gwh"]), ("74.5", "38.6"))
        with self.assertRaises(ValueError):
            cabia_sales_rows(report_2026, body_2026.replace("38.6", "40.0"))

    def test_cnesa_storage_install_parses_and_validates_duration(self):
        report = Report("2026-07", "2026-08-14", "cnesa", "https://www.cnesa.org/test")
        body = "根据CNESA不完全统计，2026年7月，国内新增投运新型储能（本月统计中不含熔融盐储热）项目装机规模共计4.90GW/15.77GWh。"
        row, = cnesa_install_rows(report, body)
        self.assertEqual((row["series"], row["month"], row["gw"], row["gwh"]),
                         ("storage_install", "2026-07", "4.90", "15.77"))
        with self.assertRaises(ValueError):
            cnesa_install_rows(report, body.replace("4.90GW/15.77GWh", "15.77GW/4.90GWh"))

    def test_cv_install_distinguishes_exact_and_approximate_values(self):
        exact_report = Report("2026-07", "2026-08-22", "cabia_cv", "https://example.com/cv7")
        exact_row, = cv_install_rows(exact_report, "2026年7月，国内商用车动力电池装车量达20.24GWh，同比增长100%。")
        self.assertEqual((exact_row["gwh"], exact_row["qualifier"]), ("20.24", "reported"))

        approx_report = Report("2026-10", "2026-11-24", "cabia_cv", "https://example.com/cv10")
        approx_row, = cv_install_rows(approx_report, "2026年10月，国内新能源商用车动力电池装车量近25GWh，1～10月累计装车量约171GWh。")
        self.assertEqual((approx_row["gwh"], approx_row["qualifier"]), ("25", "approx"))
        with self.assertRaises(ValueError):
            cv_install_rows(approx_report, "2026年1-10月国内新能源商用车动力电池装车量约171GWh。")
