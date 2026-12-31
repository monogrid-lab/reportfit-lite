# ReportFit Lite

**Turn ONE ad-platform CSV export into a clean, printable summary report — free, offline, in one command.**

ReportFit Lite is a single Python file for marketers who need a quick, readable summary of one ad export. Point it at the CSV you already downloaded from Naver, Meta, Google Ads, Kakao or Coupang (or any CSV with a date column and a spend column). It maps the headers, sums what it can, and writes one self-contained HTML report: KPI cards, three or four findings that print the numbers behind them, a daily spend & revenue chart, a campaign breakdown and a data-notes section that says exactly what was read and what was skipped.

No account. No API key. No upload. Python standard library only.

**Links**

- Free web tool (runs in your browser, no install): https://monogrid-lab.github.io/tools/reportfit/
- ReportFit Pro — $19: https://monogridstudiohq.gumroad.com/l/reportfit-pro
- ReportFit Lite on Gumroad — $0+: https://monogridstudiohq.gumroad.com/l/reportfit-lite

```
python3 reportfit_lite.py samples/sample-google-ads.csv
```

---

## 1. Quick start (1 minute)

Requires **Python 3.8+**. Nothing to install.

```bash
# see it work on the bundled sample (Google Ads layout, 4 campaigns, 28 days)
python3 reportfit_lite.py samples/sample-google-ads.csv

# Korean Naver 검색광고 sample, Korean report
python3 reportfit_lite.py samples/sample-naver-searchad.csv --lang ko

# your own export
python3 reportfit_lite.py my-export.csv --out report.html
```

The report is written to `<csv name>-report.html` in the current folder by default. Open it in any browser; Print → Save as PDF gives you an A4 PDF.

Two reports generated from the bundled samples are included in `demo/` (`sample-google-ads-report.html` and `sample-naver-searchad-report.html`), so you can look at the output before running anything.

---

## 2. Options

| Option | Default | What it does |
|---|---|---|
| `csv` | (required) | One CSV/TSV export to summarise |
| `-o`, `--out` | `<name>-report.html` | Where to write the HTML report |
| `--title` | inferred from the file name | Report headline, e.g. `"Weekly review"` |
| `--lang` | `en` | Report language: `en` or `ko` |
| `--currency` | `auto` | Currency for amounts. `auto` reads ₩ / $ / € / £ / 원 / KRW from the cells, else KRW. Or pass `KRW`, `USD`, `EUR`, `GBP`, `JPY` |
| `--version` | | Print the version |

---

## 3. What the report contains

- **Four KPI cards** — Spend, Revenue, ROAS, Conversions, each with a one-line context note (days & campaigns, AOV, "revenue ÷ spend", CVR).
- **Six secondary metrics** — Impressions, Clicks, CTR, CPC, CVR, CPA.
- **What the data says** — up to four plain sentences that print the numbers behind them: the largest spend campaign and its ROAS, the strongest and weakest campaigns at scale, the best revenue day, and a warning when conversions are recorded with zero revenue.
- **Spend & revenue chart** — inline SVG bars, one pair per day (or per week, Monday start, when there are more than 31 active days). Hover a bar for its exact values.
- **Campaign breakdown** — Spend, Share, Impressions, Clicks, CTR, CPC, Conversions, CVR, CPA, Revenue, ROAS and a total row. ROAS below 100% is highlighted.
- **How the numbers were produced** — the header line it found, which column fed each field, columns ignored as rates/averages, rows accepted/skipped, unreadable cells, negative values and missing days.

The report is **one HTML file**: stylesheet inline, no JavaScript, no image files, no external requests. A4 print styles are built in (`@page size A4`, 12 mm margins, cards and table rows never split across pages).

---

## 4. Input it understands

Five platform layouts work out of the box — the headers these exports actually print, in Korean or English:

| Platform | Example header |
|---|---|
| Naver 검색광고 | `일자, 캠페인명, 노출수, 클릭수, 비용, 전환수, 전환매출액` |
| Meta Ads | `보고서 날짜, 캠페인 이름, 노출, 클릭(전체), 지출 금액, 구매, 구매 전환값` |
| Google Ads | `Date, Campaign, Impressions, Clicks, Cost, Conversions, Conv. value` |
| Kakao 모먼트 | `일자, 캠페인, 노출수, 클릭수, 비용, 전환수, 매출` |
| Coupang Ads | `날짜, 캠페인명, 노출수, 클릭수, 비용, 매출액` |
| Anything else | your own headers — date + spend are required, the rest are matched from the dictionary below |

| Field | Required | Recognises (examples) |
|---|---|---|
| Date | **yes** | 날짜, 일자, Date, Day, Reporting starts, report date |
| Spend | **yes** | 비용, 광고비, 지출 금액, Cost, Spend, Amount spent, Ad cost |
| Campaign | no | 캠페인명, 캠페인 이름, Campaign, Campaign name |
| Impressions | no | 노출수, 노출, Impressions, Impr. |
| Clicks | no | 클릭수, 클릭, Clicks, Link clicks |
| Conversions | no | 전환수, 구매, Conversions, Purchases, Orders |
| Revenue | no | 전환매출액, 구매 전환값, Conv. value, Revenue, Sales |
| Channel | no | 매체, 채널, Channel, Platform (used for grouping when there is no campaign column) |

Handled automatically:

- **Encodings** — UTF-8 (with or without BOM), CP949 / EUC-KR, UTF-16
- **Separators** — comma, tab, semicolon, pipe
- **Title lines** before the header (the first 15 lines are scanned for the header row)
- Quoted commas, ragged rows (short rows are padded)
- **Dates** — `2026-12-01`, `2026.12.01`, `2026/12/1`, `2026년 12월 1일`, `20261201`, ISO datetimes, Excel serial numbers
- **Numbers** — `1,234` · `₩12,000` · `3,500원` · `(1,200)` · `1.5만` · `2억` · `-` / `N/A` (= 0)
- **Rate columns** such as CTR, CPC, 평균클릭비용, 클릭률, 전환율 are recognised and never summed into totals

---

## 5. Metric definitions

| Metric | Formula | When the denominator is 0 |
|---|---|---|
| CTR | clicks ÷ impressions × 100 | prints `—` |
| CPC | spend ÷ clicks | prints `—` |
| CVR | conversions ÷ clicks × 100 | prints `—` |
| CPA | spend ÷ conversions | prints `—` |
| ROAS | revenue ÷ spend × 100 | prints `—` |
| AOV | revenue ÷ conversions | prints `—` |

Nothing is imputed, smoothed or estimated. Rows whose date cannot be read are skipped and counted; unreadable number cells become 0 and are counted in the data notes.

---

## 6. What ReportFit Lite does not do

Read this before you rely on it:

- **One CSV per run** — it does not merge Naver, Meta, Google, Kakao and Coupang exports into one dataset.
- **One summary report** — no channel comparison or creative/funnel report, no PDF command (print the HTML from your browser), no white-label brand file.
- **No prior-period comparison** — there is no "vs previous period" column.
- **No duplicate or double-count checks** — only unreadable dates/numbers, negatives and missing days are counted.
- No xlsx — save the sheet as CSV first.

When one CSV is not enough: **ReportFit Pro ($19)** merges all five platforms into one verified dataset, runs 20 data checks, and writes three client-ready A4 reports (executive summary, channel comparison, creative & funnel) as HTML + PDF, white-labelled with your logo.

👉 **https://monogridstudiohq.gumroad.com/l/reportfit-pro**

---

## 7. What's in this repository

```
reportfit_lite.py          the whole program — one file, standard library only
samples/
├─ sample-google-ads.csv       synthetic Google Ads export (4 campaigns × 28 days)
└─ sample-naver-searchad.csv   synthetic Naver 검색광고 export (3 campaigns × 14 days)
demo/
├─ sample-google-ads-report.html     generated from the Google sample (English)
└─ sample-naver-searchad-report.html generated from the Naver sample (한국어)
tests/run_tests.py         42 tests, standard library only
README.md · README.ko.md · LICENSE · NOTICE.md · CHANGELOG.md
```

---

## 8. Tests

```bash
python3 tests/run_tests.py        # 42 tests: parsing, mapping, encodings, aggregation, HTML, CLI
```

The suite uses only the standard library and makes no network request. It re-sums the bundled samples with plain `csv` parsing and compares the results against the generated HTML.

---

## 9. Licence

MIT — see `LICENSE`. Free for personal, commercial and unlimited client work; modify it freely. Generated reports are yours. Free-edition notes (name use, sample data, offline behaviour) are in `NOTICE.md`.

The report footer carries a short attribution line and a link to ReportFit Pro. It is an ordinary HTML link, not a technical restriction — please leave it in when you share reports publicly.

---

ReportFit Lite 1.0.0 — free edition by **MonoGrid Studio**.
Sample data is synthetic. Not affiliated with Naver, Meta, Google, Kakao or Coupang.
