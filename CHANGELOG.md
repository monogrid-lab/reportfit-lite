# Changelog — ReportFit Lite

## 1.0.0 — 2026-12-18

First release of the free edition.

- `reportfit_lite.py`: one CSV export in, one self-contained HTML summary report out
  (English / 한국어), plus a console summary. Python 3.8+, standard library only.
- Header dictionary for Naver 검색광고, Meta Ads, Google Ads, Kakao 모먼트, Coupang Ads
  and generic date/spend headers (Korean + English), with rate columns excluded from
  automatic mapping.
- Automatic encoding (UTF-8, CP949/EUC-KR, UTF-16), delimiter, title-line, date and
  number handling (₩, 원, $, 1.5만, 2억, parentheses negative, Excel serial dates).
- Report: 4 KPI cards, 6 secondary metrics, up to 4 evidence-carrying insights,
  inline SVG daily/weekly spend & revenue chart, campaign breakdown table with total
  row, data-notes section with the columns read and rows skipped.
- Data checks: unreadable dates (skipped & counted), unreadable numbers (zeroed &
  counted), negative values, missing days, conversions-with-zero-revenue warning.
- Bundled synthetic samples: Google Ads (4 campaigns × 28 days) and Naver 검색광고
  (3 campaigns × 14 days), plus pre-generated demo reports.
- 42-test standard-library suite (`tests/run_tests.py`).
