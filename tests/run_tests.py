#!/usr/bin/env python3
"""ReportFit Lite test suite — standard library only.

    python3 tests/run_tests.py            # all tests
    python3 tests/run_tests.py -v         # verbose

Covers number/date parsing, header mapping (5 platform layouts, Korean + English),
encoding/delimiter handling, messy data, aggregation, the HTML report, CLI exit
codes and the two bundled samples (totals are re-summed independently from the
raw CSV with plain `csv` parsing and compared against the generated HTML).
"""

from __future__ import annotations

import csv
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import reportfit_lite as rl  # noqa: E402

SAMPLE_GOOGLE = os.path.join(ROOT, "samples", "sample-google-ads.csv")
SAMPLE_NAVER = os.path.join(ROOT, "samples", "sample-naver-searchad.csv")
SCRIPT = os.path.join(ROOT, "reportfit_lite.py")


def run_cli(args, cwd=None):
    proc = subprocess.run([sys.executable, SCRIPT] + list(args), cwd=cwd,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return proc.returncode, proc.stdout, proc.stderr


class TestParseNumber(unittest.TestCase):
    def test_plain_and_grouped(self):
        self.assertEqual(rl.parse_number("1234"), 1234.0)
        self.assertEqual(rl.parse_number("1,234"), 1234.0)
        self.assertEqual(rl.parse_number("12,345,678.5"), 12345678.5)

    def test_currency_symbols(self):
        self.assertEqual(rl.parse_number("₩12,000"), 12000.0)
        self.assertEqual(rl.parse_number("3,500원"), 3500.0)
        self.assertEqual(rl.parse_number("$1,234.56"), 1234.56)
        self.assertEqual(rl.parse_number("12 KRW"), 12.0)

    def test_korean_multipliers(self):
        self.assertEqual(rl.parse_number("1.5만"), 15000.0)
        self.assertEqual(rl.parse_number("2억"), 200000000.0)
        self.assertEqual(rl.parse_number("3천"), 3000.0)

    def test_negatives_and_blanks(self):
        self.assertEqual(rl.parse_number("(1,200)"), -1200.0)
        self.assertEqual(rl.parse_number("-500"), -500.0)
        for blank in ("-", "—", "N/A", "n/a", "null", "."):
            self.assertEqual(rl.parse_number(blank), 0.0)
        self.assertIsNone(rl.parse_number(""))  # blank cell: zeroed without a warning
        self.assertIsNone(rl.parse_number("←잘못된값"))
        self.assertIsNone(rl.parse_number("12abc"))
        self.assertIsNone(rl.parse_number(None))

    def test_european_decimal(self):
        self.assertEqual(rl.parse_number("1.234,56"), 1234.56)
        self.assertEqual(rl.parse_number("1,234.56"), 1234.56)


class TestParseDate(unittest.TestCase):
    def test_formats(self):
        for text in ("2026-12-01", "2026.12.01", "2026/12/1", "2026년 12월 1일",
                     "20261201", "2026-12-01 00:00:00", "2026-12-01T09:30:00Z",
                     "2026-12-01 (Tue)"):
            self.assertEqual(rl.parse_date(text), "2026-12-01", text)

    def test_excel_serial(self):
        serial = (dt.date(2026, 12, 1) - dt.date(1899, 12, 30)).days
        self.assertEqual(rl.parse_date(str(serial)), "2026-12-01")
        expected = (dt.date(1899, 12, 30) + dt.timedelta(days=46300)).isoformat()
        self.assertEqual(rl.parse_date("46300.5"), expected)

    def test_invalid(self):
        for text in ("", "not-a-date", "2026-13-01", "2026-02-30", "03/04/2026", None):
            self.assertIsNone(rl.parse_date(text), text)


class TestHeaderMapping(unittest.TestCase):
    def check(self, header, expected):
        mapping = rl.map_header(header)
        for key, idx in expected.items():
            self.assertEqual(mapping["fields"].get(key), idx,
                             "%s should map to column %d (%s); got %s" % (
                                 key, idx, header[idx], mapping["fields"]))

    def test_google_en(self):
        self.check(["Date", "Campaign", "Impressions", "Clicks", "CTR", "Cost",
                    "Conversions", "Conv. value"],
                   {"date": 0, "campaign": 1, "impressions": 2, "clicks": 3,
                    "cost": 5, "conversions": 6, "revenue": 7})

    def test_naver_ko(self):
        self.check(["일자", "캠페인명", "광고그룹명", "소재명", "노출수", "클릭수", "클릭률",
                    "평균클릭비용", "비용", "전환수", "전환율", "전환매출액"],
                   {"date": 0, "campaign": 1, "impressions": 4, "clicks": 5,
                    "cost": 8, "conversions": 9, "revenue": 11})

    def test_meta_kakao_coupang(self):
        self.check(["보고서 날짜", "캠페인 이름", "노출", "클릭(전체)", "CTR", "지출 금액",
                    "구매", "구매 전환값"],
                   {"date": 0, "campaign": 1, "impressions": 2, "clicks": 3,
                    "cost": 5, "conversions": 6, "revenue": 7})
        self.check(["일자", "캠페인", "광고그룹", "소재", "노출수", "클릭수", "비용", "전환수", "매출"],
                   {"date": 0, "campaign": 1, "impressions": 4, "clicks": 5,
                    "cost": 6, "conversions": 7, "revenue": 8})
        self.check(["날짜", "캠페인명", "광고소재", "노출수", "클릭수", "비용", "매출액"],
                   {"date": 0, "campaign": 1, "impressions": 3, "clicks": 4,
                    "cost": 5, "revenue": 6})

    def test_generic_headers(self):
        self.check(["Day", "Spend", "Revenue", "Orders", "Views"],
                   {"date": 0, "cost": 1, "revenue": 2, "conversions": 3, "impressions": 4})

    def test_rate_columns_never_become_totals(self):
        mapping = rl.map_header(["일자", "평균클릭비용", "비용", "클릭률", "CTR"])
        self.assertEqual(mapping["fields"]["cost"], 2)
        rate_names = [name for _, name, reason in mapping["ignored"] if reason == "rate"]
        self.assertIn("평균클릭비용", rate_names)
        self.assertIn("클릭률", rate_names)
        self.assertIn("CTR", rate_names)

    def test_revenue_synonym_beats_conversions(self):
        mapping = rl.map_header(["일자", "구매금액", "구매"])
        self.assertEqual(mapping["fields"]["revenue"], 1)
        self.assertEqual(mapping["fields"]["conversions"], 2)

    def test_units_in_brackets(self):
        mapping = rl.map_header(["Date", "Cost (KRW)", "Conv. value (KRW)"])
        self.assertEqual(mapping["fields"]["cost"], 1)
        self.assertEqual(mapping["fields"]["revenue"], 2)


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="reportfit-lite-test-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text, encoding="utf-8"):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding=encoding, newline="") as fh:
            fh.write(text)
        return path


class TestFileReading(TempDirCase):
    def test_cp949_with_title_lines(self):
        rows = "네이버 검색광고 보고서\r\n기간: 2026-12-01 ~ 2026-12-02\r\n\r\n" \
               "일자,캠페인명,노출수,클릭수,비용,전환수,전환매출액\r\n" \
               "2026-12-01,파워링크_브랜드,\"10,000\",200,\"150,000\",5,\"300,000\"\r\n" \
               "2026-12-02,파워링크_브랜드,\"12,000\",240,\"180,000\",6,\"360,000\"\r\n"
        path = self.write("naver.csv", rows, encoding="cp949")
        result = rl.analyze(path)
        self.assertEqual(result["encoding"], "cp949")
        self.assertEqual(result["header_line"], 4)
        self.assertEqual(result["title_lines_skipped"], 3)
        self.assertEqual(result["rows_accepted"], 2)
        self.assertEqual(result["totals"]["cost"], 330000.0)
        self.assertEqual(result["totals"]["revenue"], 660000.0)
        self.assertEqual(result["currency"], "KRW")

    def test_tab_delimited_with_bom(self):
        rows = "Date\tCampaign\tCost\tRevenue\n" \
               "2026-12-01\tAlpha\t1000\t2500\n" \
               "2026-12-02\tAlpha\t2000\t4000\n"
        path = self.write("tab.tsv", rows, encoding="utf-8-sig")
        result = rl.analyze(path)
        self.assertEqual(result["delimiter"], "\t")
        self.assertEqual(result["rows_accepted"], 2)
        self.assertEqual(result["totals"]["cost"], 3000.0)
        self.assertEqual(result["derived"]["roas"], 6500.0 / 3000.0 * 100.0)

    def test_semicolon_delimited(self):
        rows = "Date;Campaign;Spend;Revenue\n2026-12-01;Alpha;1,5;3\n"
        path = self.write("semi.csv", rows.replace("1,5", "1500"), encoding="utf-8")
        result = rl.analyze(path)
        self.assertEqual(result["delimiter"], ";")
        self.assertEqual(result["totals"]["cost"], 1500.0)

    def test_usd_symbol_detected(self):
        rows = "Date,Campaign,Spend,Revenue\n2026-12-01,Alpha,\"$1,200.50\",\"$3,000.00\"\n"
        path = self.write("usd.csv", rows)
        result = rl.analyze(path)
        self.assertEqual(result["currency"], "USD")
        self.assertEqual(result["totals"]["cost"], 1200.5)

    def test_currency_flag_overrides(self):
        rows = "Date,Campaign,Spend,Revenue\n2026-12-01,Alpha,1200,3000\n"
        path = self.write("plain.csv", rows)
        self.assertEqual(rl.analyze(path, currency="auto")["currency"], "KRW")
        self.assertEqual(rl.analyze(path, currency="USD")["currency"], "USD")

    def test_short_rows_are_padded(self):
        rows = "Date,Campaign,Spend,Revenue\n2026-12-01,Alpha,1000\n"
        path = self.write("short.csv", rows)
        result = rl.analyze(path)
        self.assertEqual(result["rows_accepted"], 1)
        self.assertEqual(result["totals"]["revenue"], 0.0)


class TestAnalyze(TempDirCase):
    def test_messy_rows_are_counted_not_hidden(self):
        rows = (
            "Date,Campaign,Impressions,Clicks,Cost,Conversions,Conv. value\n"
            "2026-12-01,Alpha,1000,50,1200,2,4000\n"
            "2026-12-02,Alpha,1000,←bad,800,0,0\n"
            "not-a-date,Alpha,1000,10,500,0,0\n"
            "2026-12-04,Beta,-5,0,0,0,0\n"
        )
        path = self.write("messy.csv", rows)
        result = rl.analyze(path)
        self.assertEqual(result["rows_total"], 4)
        self.assertEqual(result["rows_accepted"], 3)
        self.assertEqual(result["rows_skipped"], 1)
        self.assertEqual(result["bad_cells"], 1)
        self.assertEqual(result["negative_values"], 1)
        self.assertEqual(result["totals"]["cost"], 2000.0)
        self.assertEqual(result["period"]["start"], "2026-12-01")
        self.assertEqual(result["period"]["end"], "2026-12-04")
        self.assertEqual(result["period"]["days"], 4)
        self.assertEqual(result["period"]["active_days"], 3)
        self.assertEqual(result["period"]["missing_days"], 1)
        self.assertEqual(len(result["skipped_examples"]), 1)
        self.assertEqual(len(result["bad_examples"]), 1)

    def test_campaign_shares_sum_to_100(self):
        result = rl.analyze(SAMPLE_GOOGLE)
        total_share = sum(c["share"] for c in result["campaigns"])
        self.assertAlmostEqual(total_share, 100.0, places=6)
        costs = [c["cost"] for c in result["campaigns"]]
        self.assertEqual(costs, sorted(costs, reverse=True))

    def test_missing_revenue_means_no_roas(self):
        rows = "Date,Campaign,Cost,Conversions\n2026-12-01,Alpha,1000,4\n"
        path = self.write("no-rev.csv", rows)
        result = rl.analyze(path)
        self.assertFalse(result["has_revenue"])
        self.assertIsNone(result["derived"]["roas"])
        self.assertIsNone(result["derived"]["aov"])
        html = rl.render_html(result, "en")
        self.assertIn("No revenue column was mapped", html)
        self.assertIn("—", html)

    def test_tracking_gap_is_flagged(self):
        rows = "Date,Campaign,Cost,Conversions,Revenue\n2026-12-01,Alpha,1000,4,0\n"
        path = self.write("gap.csv", rows)
        result = rl.analyze(path)
        html = rl.render_html(result, "en")
        self.assertIn("check conversion-value tracking", html)
        self.assertIn("check conversion-value tracking", " ".join(rl.build_insights(result, "en")))

    def test_missing_campaign_column_groups_all_rows(self):
        rows = "Date,Cost,Revenue\n2026-12-01,1000,2000\n2026-12-02,500,900\n"
        path = self.write("nocamp.csv", rows)
        result = rl.analyze(path)
        self.assertEqual(result["group_kind"], "none")
        self.assertEqual(len(result["campaigns"]), 1)
        html = rl.render_html(result, "en")
        self.assertIn("All rows", html)
        self.assertIn("No campaign column was mapped", html)

    def test_channel_column_is_used_when_no_campaign(self):
        rows = "Date,Channel,Cost\n2026-12-01,Naver,100\n2026-12-01,Google,200\n"
        path = self.write("channel.csv", rows)
        result = rl.analyze(path)
        self.assertEqual(result["group_kind"], "channel")
        self.assertEqual([c["name"] for c in result["campaigns"]], ["Google", "Naver"])

    def test_weekly_chart_buckets_over_31_days(self):
        lines = ["Date,Campaign,Cost,Revenue"]
        start = dt.date(2026, 1, 5)  # Monday
        for i in range(40):
            day = start + dt.timedelta(days=i)
            lines.append("%s,Alpha,1000,2000" % day.isoformat())
        path = self.write("long.csv", "\n".join(lines) + "\n")
        result = rl.analyze(path)
        self.assertEqual(result["chart"]["granularity"], "weekly")
        self.assertEqual(len(result["chart"]["buckets"]), 6)
        self.assertEqual(result["chart"]["buckets"][0]["date"], "2026-01-05")
        self.assertEqual(result["chart"]["buckets"][0]["cost"], 7000.0)

    def test_daily_chart_for_short_range(self):
        result = rl.analyze(SAMPLE_NAVER)
        self.assertEqual(result["chart"]["granularity"], "daily")
        self.assertEqual(len(result["chart"]["buckets"]), 14)


class TestCliAndHtml(TempDirCase):
    def test_google_sample_cli_and_independent_totals(self):
        out = os.path.join(self.tmp, "google.html")
        code, stdout, stderr = run_cli([SAMPLE_GOOGLE, "-o", out])
        self.assertEqual(code, 0, stderr)
        self.assertTrue(os.path.isfile(out))
        self.assertIn("ReportFit Lite", stdout)

        # Re-sum the raw CSV here, without reportfit_lite, then compare with the HTML.
        with open(SAMPLE_GOOGLE, newline="", encoding="utf-8") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["Date", "Campaign", "Impressions", "Clicks", "Cost",
                                   "Conversions", "Conv. value"])
        imp = sum(int(r[2]) for r in rows[1:])
        clk = sum(int(r[3]) for r in rows[1:])
        cost = sum(int(r[4]) for r in rows[1:])
        conv = sum(int(r[5]) for r in rows[1:])
        rev = sum(int(r[6]) for r in rows[1:])
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        expected = [
            rl.format_money(cost, "KRW"),
            rl.format_money(rev, "KRW"),
            "{:,}".format(imp),
            "{:,}".format(clk),
            "{:,}".format(conv),
            "%.2f%%" % (rev / cost * 100),
            "%.2f%%" % (clk / imp * 100),
            rl.format_money(cost / clk, "KRW"),
            "%.2f%%" % (conv / clk * 100),
            rl.format_money(cost / conv, "KRW"),
        ]
        for text in expected:
            self.assertIn(text, html, "missing %s in generated HTML" % text)

    def test_naver_sample_ko_cli(self):
        out = os.path.join(self.tmp, "naver.html")
        code, stdout, stderr = run_cli([SAMPLE_NAVER, "-o", out, "--lang", "ko"])
        self.assertEqual(code, 0, stderr)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        for word in ("광고비", "매출", "데이터 요약", "캠페인별 성과", "숫자 산출 근거", "무료 에디션"):
            self.assertIn(word, html)
        self.assertIn("ReportFit Pro", html)
        self.assertIn(rl.PRO_URL, html)
        self.assertIn("파워링크_일반키워드", html)

    def test_html_is_self_contained(self):
        out = os.path.join(self.tmp, "self.html")
        code, _, stderr = run_cli([SAMPLE_GOOGLE, "-o", out])
        self.assertEqual(code, 0, stderr)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        self.assertTrue(html.lstrip().lower().startswith("<!doctype html>"))
        self.assertNotIn("<script", html.lower())
        self.assertNotIn("<link", html.lower())
        self.assertNotIn("<img", html.lower())
        self.assertNotIn("@import", html)
        self.assertNotIn("url(", html)
        self.assertNotRegex(html, r'src="https?://')
        self.assertIn("@page{size:A4", html)
        self.assertIn("<svg", html)
        self.assertEqual(len(re.findall(r"<section", html)), 4)

    def test_html_escapes_names_and_title(self):
        rows = ("Date,Campaign,Cost,Revenue\n"
                "2026-12-01,<script>alert(1)</script>,1000,2000\n")
        path = self.write("xss.csv", rows)
        out = os.path.join(self.tmp, "xss.html")
        code, _, stderr = run_cli([path, "-o", out, "--title", "<b>My & Report</b>"])
        self.assertEqual(code, 0, stderr)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("<script>alert", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertIn("&lt;b&gt;My &amp; Report&lt;/b&gt;", html)

    def test_output_defaults_to_csv_stem_in_cwd(self):
        local = os.path.join(self.tmp, "my-export.csv")
        shutil.copy(SAMPLE_GOOGLE, local)
        code, stdout, stderr = run_cli(["my-export.csv"], cwd=self.tmp)
        self.assertEqual(code, 0, stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "my-export-report.html")))

    def test_output_is_deterministic(self):
        a = os.path.join(self.tmp, "a.html")
        b = os.path.join(self.tmp, "b.html")
        self.assertEqual(run_cli([SAMPLE_GOOGLE, "-o", a])[0], 0)
        self.assertEqual(run_cli([SAMPLE_GOOGLE, "-o", b])[0], 0)
        with open(a, "rb") as fa, open(b, "rb") as fb:
            self.assertEqual(fa.read(), fb.read())

    def test_currency_and_title_options(self):
        out = os.path.join(self.tmp, "usd.html")
        code, _, stderr = run_cli([SAMPLE_GOOGLE, "-o", out, "--currency", "USD",
                                   "--title", "Weekly review"])
        self.assertEqual(code, 0, stderr)
        with open(out, encoding="utf-8") as fh:
            html = fh.read()
        self.assertIn("<h1>Weekly review</h1>", html)
        self.assertIn("$", html)
        self.assertNotIn("₩", html)

    def test_errors_exit_2(self):
        code, stdout, stderr = run_cli([os.path.join(self.tmp, "missing.csv")])
        self.assertEqual(code, 2)
        self.assertIn("file not found", stderr)

        bad = self.write("nocost.csv", "Date,Campaign,Clicks\n2026-12-01,Alpha,5\n")
        code, _, stderr = run_cli([bad])
        self.assertEqual(code, 2)
        self.assertIn("required column not found", stderr)
        self.assertIn("Spend", stderr)

        empty = self.write("empty.csv", "   \n")
        code, _, stderr = run_cli([empty])
        self.assertEqual(code, 2)

        nodates = self.write("nodates.csv", "Date,Cost\nwhenever,100\n")
        code, _, stderr = run_cli([nodates])
        self.assertEqual(code, 2)
        self.assertIn("no data rows", stderr)

    def test_version_flag(self):
        code, stdout, _ = run_cli(["--version"])
        self.assertEqual(code, 0)
        self.assertIn(rl.__version__, stdout)

    def test_bundled_demo_reports_match_a_fresh_run(self):
        # demo/ is generated by this same script; if it is present it must match a fresh run.
        checks = [
            (SAMPLE_GOOGLE, os.path.join(ROOT, "demo", "sample-google-ads-report.html"), "en"),
            (SAMPLE_NAVER, os.path.join(ROOT, "demo", "sample-naver-searchad-report.html"), "ko"),
        ]
        for sample, demo, lang in checks:
            if not os.path.isfile(demo):
                continue
            fresh = os.path.join(self.tmp, "fresh-%s.html" % lang)
            args = [sample, "-o", fresh] if lang == "en" else [sample, "-o", fresh, "--lang", "ko"]
            self.assertEqual(run_cli(args)[0], 0)
            with open(fresh, "rb") as fa, open(demo, "rb") as fb:
                self.assertEqual(fa.read(), fb.read(), "demo report is stale: %s" % demo)


class TestInsightsAndNotes(TempDirCase):
    def test_insights_carry_numbers(self):
        result = rl.analyze(SAMPLE_GOOGLE)
        insights = rl.build_insights(result, "en")
        self.assertTrue(insights)
        text = " ".join(insights)
        top = result["campaigns"][0]
        self.assertIn(top["name"], text)
        self.assertIn("%.2f%%" % top["share"], text)
        derived = result["derived"]
        self.assertIn(rl.format_pct(derived["roas"]), text)
        html = rl.render_html(result, "en")
        for line in insights:
            self.assertIn(line.replace("&", "&amp;").replace("<", "&lt;"), html)

    def test_weak_campaign_under_100_roas_marked(self):
        result = rl.analyze(SAMPLE_GOOGLE)
        display = [c for c in result["campaigns"] if c["name"] == "Display_Prospecting"][0]
        self.assertLess(display["roas"], 100.0)
        html = rl.render_html(result, "en")
        self.assertIn('class="roas-low"', html)

    def test_notes_list_mapped_columns(self):
        result = rl.analyze(SAMPLE_NAVER)
        html = rl.render_html(result, "ko")
        self.assertIn("비용", html)
        self.assertIn("전환매출액", html)
        self.assertIn("(일치)", html)


def main():
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2 if "-v" in sys.argv else 1)
    outcome = runner.run(suite)
    total = outcome.testsRun
    failed = len(outcome.failures) + len(outcome.errors)
    print("ReportFit Lite tests: %d run, %d failed" % (total, failed))
    return 0 if outcome.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
