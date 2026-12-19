#!/usr/bin/env python3
"""ReportFit Lite — turn ONE ad-platform CSV export into a clean summary report.

Free edition. Python 3.8+, standard library only.

    python3 reportfit_lite.py samples/sample-google-ads.csv
    python3 reportfit_lite.py my-export.csv --out report.html --lang ko

Reads one CSV/TSV (Naver, Meta, Google, Kakao, Coupang, or your own headers),
checks what it can, aggregates by campaign and day, and writes a single
self-contained HTML report (no scripts, no external files) plus a console summary.

No account. No API key. No upload. Nothing leaves this machine.

ReportFit Lite 1.0.0 — MonoGrid Studio — MIT licence.
Full version: https://monogridstudiohq.gumroad.com/l/reportfit-pro
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import html as _html
import io
import math
import os
import re
import sys

__version__ = "1.0.0"

PRO_URL = "https://monogridstudiohq.gumroad.com/l/reportfit-pro"
BRAND_URL_TEXT = "monogridstudiohq.gumroad.com/l/reportfit-pro"

# --------------------------------------------------------------------------- fields

FIELDS = [
    {
        "key": "date",
        "label_en": "Date",
        "label_ko": "날짜",
        "required": True,
        "synonyms": [
            "날짜", "일자", "일시", "일", "기간", "보고서 날짜", "보고서날짜", "집계일",
            "집계일자", "날자", "시작일", "광고일자", "노출일자", "일별",
            "date", "day", "daily", "report date", "reportdate", "date range",
            "reporting starts", "reporting start", "reportingstart", "reporting begins",
            "date start", "start date",
        ],
    },
    {
        "key": "channel",
        "label_en": "Channel",
        "label_ko": "매체",
        "required": False,
        "synonyms": [
            "매체", "매체명", "채널", "채널명", "광고매체", "플랫폼", "매체구분", "매체구분명",
            "channel", "source", "platform", "network", "publisher", "media",
        ],
    },
    {
        "key": "campaign",
        "label_en": "Campaign",
        "label_ko": "캠페인",
        "required": False,
        "synonyms": [
            "캠페인", "캠페인명", "캠페인이름", "광고캠페인", "캠페인nm", "캠페인 이름",
            "campaign", "campaign name", "campaignname", "campaigns",
        ],
    },
    {
        "key": "impressions",
        "label_en": "Impressions",
        "label_ko": "노출",
        "required": False,
        "synonyms": [
            "노출", "노출수", "노출횟수", "노출건수", "노출량",
            "impressions", "impression", "impr", "imps", "views", "served",
        ],
    },
    {
        "key": "clicks",
        "label_en": "Clicks",
        "label_ko": "클릭",
        "required": False,
        "synonyms": [
            "클릭", "클릭수", "클릭횟수", "유효클릭", "유효클릭수",
            "clicks", "click", "link clicks",
        ],
    },
    {
        "key": "cost",
        "label_en": "Spend",
        "label_ko": "광고비",
        "required": True,
        "synonyms": [
            "비용", "광고비", "광고비용", "지출", "지출액", "지출금액", "소진", "소진액",
            "집행액", "집행금액", "총비용", "비용합계", "광고비합계",
            "cost", "spend", "spent", "amount", "adcost", "ad cost", "total cost",
        ],
    },
    {
        "key": "conversions",
        "label_en": "Conversions",
        "label_ko": "전환",
        "required": False,
        "synonyms": [
            "전환", "전환수", "전환건수", "전환완료", "구매", "구매수", "구매건수",
            "구매전환", "신청", "신청수", "결제수", "주문수",
            "conversions", "conversion", "conv", "orders", "purchases", "results",
        ],
    },
    {
        "key": "revenue",
        "label_en": "Revenue",
        "label_ko": "매출",
        "required": False,
        "synonyms": [
            "매출", "매출액", "전환매출", "전환매출액", "광고매출", "구매금액", "주문금액",
            "결제금액", "구매전환값", "전환가치",
            "revenue", "sales", "conv value", "conv. value", "conversion value",
            "conversionvalue", "value", "gmv", "purchase value",
        ],
    },
]

FIELD_BY_KEY = dict((f["key"], f) for f in FIELDS)
NUMERIC_KEYS = ("impressions", "clicks", "cost", "conversions", "revenue")

# Headers that look like our metrics but are ratios, averages or ranks. Mapping
# them would corrupt totals (e.g. 평균클릭비용 is not spend), so they are skipped.
_SKIP_MARKERS = (
    "ctr", "cvr", "roas", "cpc", "cpm", "cpa", "rate", "ratio", "average", "avg",
    "율", "률", "순위", "빈도", "도달", "frequency", "reach", "quality", "score",
    "예상", "할인", "세션", "session", "landing", "impression share", "노출점유",
    "평균", "단가",
)

CHANNEL_TOKENS = [
    ("Naver", ["naver", "네이버", "gfa", "파워링크", "파워클릭", "검색광고", "navergfa"]),
    ("Meta", ["meta", "메타", "facebook", "페이스북", "instagram", "인스타", "insta", "fb"]),
    ("Google", ["google", "구글", "adwords", "gdn", "youtube", "유튜브", "pmax", "googleads"]),
    ("Kakao", ["kakao", "카카오", "모먼트", "moment", "kakaomoment"]),
    ("Coupang", ["coupang", "쿠팡", "coupangads"]),
]

CHANNEL_LABELS = {
    "en": {
        "Naver": "Naver Search Ads", "Meta": "Meta Ads", "Google": "Google Ads",
        "Kakao": "Kakao Moment", "Coupang": "Coupang Ads",
    },
    "ko": {
        "Naver": "네이버 검색광고", "Meta": "메타 광고", "Google": "구글 광고",
        "Kakao": "카카오 모먼트", "Coupang": "쿠팡 광고",
    },
}

# --------------------------------------------------------------------------- text

LABELS = {
    "en": {
        "doc_title_suffix": "performance summary",
        "default_title": "Ad performance summary",
        "by": "BY MONOGRID STUDIO",
        "badge": "FREE EDITION",
        "period": "Period",
        "source": "Source",
        "unit_days": "days",
        "unit_day": "day",
        "unit_rows": "rows",
        "unit_campaigns": "campaigns",
        "kpi_spend": "Spend",
        "kpi_revenue": "Revenue",
        "kpi_roas": "ROAS",
        "kpi_conversions": "Conversions",
        "kpi_impressions": "Impressions",
        "kpi_clicks": "Clicks",
        "kpi_ctr": "CTR",
        "kpi_cpc": "CPC",
        "kpi_cvr": "CVR",
        "kpi_cpa": "CPA",
        "kpi_aov": "AOV",
        "kpi_spend_note": "%d days · %d campaigns",
        "kpi_revenue_note": "AOV %s",
        "kpi_roas_note": "revenue ÷ spend",
        "kpi_conversions_note": "CVR %s",
        "insights_heading": "WHAT THE DATA SAYS",
        "trend_daily": "SPEND & REVENUE · DAILY",
        "trend_weekly": "SPEND & REVENUE · WEEKLY",
        "legend_spend": "Spend",
        "legend_revenue": "Revenue",
        "chart_empty": "No dated rows to chart.",
        "table_heading": "CAMPAIGN BREAKDOWN",
        "col_campaign": "Campaign",
        "col_spend": "Spend",
        "col_share": "Share",
        "col_impressions": "Impr.",
        "col_clicks": "Clicks",
        "col_ctr": "CTR",
        "col_cpc": "CPC",
        "col_conversions": "Conv.",
        "col_cvr": "CVR",
        "col_cpa": "CPA",
        "col_revenue": "Revenue",
        "col_roas": "ROAS",
        "total_row": "Total",
        "group_all": "All rows",
        "notes_heading": "HOW THE NUMBERS WERE PRODUCED",
        "note_header_line": "Header found on line %d (%d line(s) above it were skipped).",
        "note_header_first": "Header found on line 1.",
        "note_mapped": "Columns read",
        "note_mapped_method_exact": "exact",
        "note_mapped_method_contains": "contains",
        "note_rate_ignored": "Rate / average columns ignored (never summed): %s",
        "note_rows": "%s of %s data rows accepted · %s skipped (unreadable date) · %s unreadable number cell(s) treated as 0.",
        "note_rows_examples": "Examples: %s",
        "note_negative": "%d negative value(s) were kept as they appear in the file.",
        "note_period": "%d calendar days (%s → %s) · %d days with data · %d days without rows.",
        "note_tracking_gap": "Conversions are recorded but revenue is 0 on every row — check conversion-value tracking before reading ROAS.",
        "note_no_revenue": "No revenue column was mapped — ROAS and AOV cannot be calculated.",
        "note_no_conversions": "No conversions column was mapped — CVR and CPA cannot be calculated.",
        "note_no_campaign": "No campaign column was mapped — all rows are summarised together.",
        "note_scope": "ReportFit Lite reads one CSV per run and runs basic checks. Duplicate-row detection, double-count warnings and prior-period comparison are part of ReportFit Pro.",
        "upsell_title": "Need every platform in one report?",
        "upsell_body": "ReportFit Pro ($19) merges Naver, Meta, Google, Kakao and Coupang exports into one verified dataset, runs 20 data checks, and writes three client-ready A4 reports (HTML + PDF) — white-labelled with your logo.",
        "upsell_cta": "ReportFit Pro — $19",
        "footer_meta": "ReportFit Lite 1.0.0 · free edition · offline · no account · no upload",
        "print_hint": "Tip: open this file in a browser and use Print → Save as PDF for an A4 PDF.",
        "console_title": "ReportFit Lite %s — one CSV summary",
        "console_file": "File",
        "console_rows": "Rows",
        "console_period": "Period",
        "console_report": "Report",
        "console_next": "Next",
        "console_next_text": "Need all five platforms in one report, three client-ready reports and PDF? ReportFit Pro ($19): %s",
        "console_rows_value": "%s read · %s accepted · %s skipped · %s bad cells",
        "console_period_value": "%s → %s (%s days with data of %s)",
        "insight_spend_top": "%s took %s of spend (%s)%s.",
        "insight_spend_top_roas": " and returned %s ROAS",
        "insight_best_scale": "Strongest performer at scale: %s — %s ROAS on %s of spend.",
        "insight_weak_scale": "Weakest performer at scale: %s — %s ROAS on %s of spend (account: %s).",
        "insight_best_day": "Best revenue day: %s — %s revenue on %s spend (ROAS %s).",
        "insight_peak_cost_day": "Peak spend day: %s — %s.",
        "insight_tracking_gap": "Conversions were recorded but revenue is 0 on every row — check conversion-value tracking before reading ROAS.",
        "insight_no_revenue": "No revenue column was found, so ROAS and AOV cannot be calculated.",
        "insight_zero_cost": "Total spend is 0 — ROAS, CPC and CPA cannot be calculated.",
        "errors_prefix": "error:",
        "money_symbols": {"KRW": "₩", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥"},
    },
    "ko": {
        "doc_title_suffix": "성과 요약",
        "default_title": "광고 성과 요약",
        "by": "BY MONOGRID STUDIO",
        "badge": "무료 에디션",
        "period": "기간",
        "source": "원본 파일",
        "unit_days": "일",
        "unit_day": "일",
        "unit_rows": "행",
        "unit_campaigns": "개 캠페인",
        "kpi_spend": "광고비",
        "kpi_revenue": "매출",
        "kpi_roas": "ROAS",
        "kpi_conversions": "전환",
        "kpi_impressions": "노출",
        "kpi_clicks": "클릭",
        "kpi_ctr": "CTR",
        "kpi_cpc": "CPC",
        "kpi_cvr": "CVR",
        "kpi_cpa": "CPA",
        "kpi_aov": "객단가",
        "kpi_spend_note": "%d일 · 캠페인 %d개",
        "kpi_revenue_note": "객단가 %s",
        "kpi_roas_note": "매출 ÷ 광고비",
        "kpi_conversions_note": "전환율 %s",
        "insights_heading": "데이터 요약",
        "trend_daily": "광고비·매출 추이 · 일별",
        "trend_weekly": "광고비·매출 추이 · 주별",
        "legend_spend": "광고비",
        "legend_revenue": "매출",
        "chart_empty": "표시할 일별 데이터가 없습니다.",
        "table_heading": "캠페인별 성과",
        "col_campaign": "캠페인",
        "col_spend": "광고비",
        "col_share": "비중",
        "col_impressions": "노출",
        "col_clicks": "클릭",
        "col_ctr": "CTR",
        "col_cpc": "CPC",
        "col_conversions": "전환",
        "col_cvr": "CVR",
        "col_cpa": "CPA",
        "col_revenue": "매출",
        "col_roas": "ROAS",
        "total_row": "합계",
        "group_all": "전체 행",
        "notes_heading": "숫자 산출 근거",
        "note_header_line": "헤더는 %d번째 줄에서 찾았습니다(위 %d줄은 건너뜀).",
        "note_header_first": "헤더는 1번째 줄에서 찾았습니다.",
        "note_mapped": "읽은 열",
        "note_mapped_method_exact": "일치",
        "note_mapped_method_contains": "포함",
        "note_rate_ignored": "비율·평균 열은 합산에서 제외했습니다: %s",
        "note_rows": "데이터 %s행 중 %s행 사용 · 날짜를 읽지 못해 건너뛴 행 %s · 숫자로 읽지 못해 0으로 처리한 셀 %s.",
        "note_rows_examples": "예: %s",
        "note_negative": "음수 %d건은 파일에 있는 그대로 반영했습니다.",
        "note_period": "%d일(%s → %s) · 데이터가 있는 날 %d일 · 비어 있는 날 %d일.",
        "note_tracking_gap": "전환은 있는데 모든 행의 매출이 0입니다. ROAS를 읽기 전에 전환가치 추적을 확인하세요.",
        "note_no_revenue": "매출 열을 찾지 못해 ROAS와 객단가는 계산하지 못했습니다.",
        "note_no_conversions": "전환 열을 찾지 못해 CVR과 CPA는 계산하지 못했습니다.",
        "note_no_campaign": "캠페인 열을 찾지 못해 전체 행을 하나로 요약했습니다.",
        "note_scope": "ReportFit Lite는 한 번에 CSV 1개를 읽고 기본 점검만 합니다. 중복 행 탐지, 이중 집계 경고, 이전 기간 비교는 ReportFit Pro에 포함됩니다.",
        "upsell_title": "모든 매체를 한 리포트로 보고 싶다면",
        "upsell_body": "ReportFit Pro($19)는 네이버·메타·구글·카카오·쿠팡 CSV를 하나의 검증된 데이터셋으로 합치고, 데이터 점검 20종과 고객용 A4 리포트 3종(HTML·PDF)을 로고·브랜드로 화이트라벨해 만듭니다.",
        "upsell_cta": "ReportFit Pro — $19",
        "footer_meta": "ReportFit Lite 1.0.0 · 무료 에디션 · 오프라인 · 계정 불필요 · 업로드 없음",
        "print_hint": "팁: 브라우저에서 이 파일을 열고 인쇄 → PDF로 저장하면 A4 PDF가 됩니다.",
        "console_title": "ReportFit Lite %s — CSV 1개 요약",
        "console_file": "파일",
        "console_rows": "행",
        "console_period": "기간",
        "console_report": "리포트",
        "console_next": "다음",
        "console_next_text": "5개 매체 통합, 고객용 리포트 3종, PDF가 필요하면 ReportFit Pro($19): %s",
        "console_rows_value": "%s행 읽음 · %s행 사용 · %s행 건너뜀 · 잘못된 셀 %s",
        "console_period_value": "%s → %s (데이터 %s일 / 전체 %s일)",
        "insight_spend_top": "%s 캠페인이 광고비의 %s(%s)를 썼고 ROAS는 %s입니다.",
        "insight_spend_top_roas": "%s",
        "insight_best_scale": "규모 대비 가장 효율적인 캠페인: %s — ROAS %s, 광고비 %s.",
        "insight_weak_scale": "규모 대비 가장 약한 캠페인: %s — ROAS %s, 광고비 %s (계정 전체 %s).",
        "insight_best_day": "매출이 가장 높은 날: %s — 매출 %s, 광고비 %s, ROAS %s.",
        "insight_peak_cost_day": "광고비가 가장 높은 날: %s — %s.",
        "insight_tracking_gap": "전환은 기록됐지만 모든 행의 매출이 0입니다. ROAS를 읽기 전에 전환가치 추적을 확인하세요.",
        "insight_no_revenue": "매출 열이 없어 ROAS와 객단가를 계산할 수 없습니다.",
        "insight_zero_cost": "총 광고비가 0이라 ROAS·CPC·CPA를 계산할 수 없습니다.",
        "errors_prefix": "오류:",
        "money_symbols": {"KRW": "₩", "USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "CNY": "¥"},
    },
}


class InputError(Exception):
    """A problem with the input file that stops the run (exit code 2)."""


# --------------------------------------------------------------------------- parsing

_UNIT_SUFFIX = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_CLEAN_CHARS = re.compile(r"[「」『』\"'`]")
_SEPARATORS = re.compile(r"[\s_\-./·:]+")


def normalize_header(value):
    text = "" if value is None else str(value)
    text = text.replace("\ufeff", "").lower()
    text = _UNIT_SUFFIX.sub("", text)
    text = _CLEAN_CHARS.sub("", text)
    text = _SEPARATORS.sub("", text)
    return text.strip()


def is_rate_header(value):
    norm = normalize_header(value)
    if not norm:
        return False
    for marker in _SKIP_MARKERS:
        if marker in norm:
            return True
    return False


def map_header(header):
    """Header row -> {fields, match, synonym, ignored} without duplicate column use."""
    normalized = [normalize_header(h) for h in header]
    fields = {}
    match = {}
    synonym_of = {}
    taken = set()
    ignored = []

    blocked = set()
    for idx, norm in enumerate(normalized):
        if norm and is_rate_header(header[idx]):
            blocked.add(idx)
            ignored.append((idx, header[idx], "rate"))

    # Pass 1 — exact match
    for field in FIELDS:
        for syn in field["synonyms"]:
            norm_syn = normalize_header(syn)
            if not norm_syn:
                continue
            for idx, norm in enumerate(normalized):
                if idx in taken or idx in blocked or not norm:
                    continue
                if norm == norm_syn:
                    fields[field["key"]] = idx
                    match[field["key"]] = "exact"
                    synonym_of[field["key"]] = syn
                    taken.add(idx)
                    break
            if field["key"] in fields:
                break

    # Pass 2 — contains, longest synonym first so 구매금액 (revenue) beats 구매 (conversions)
    for field in FIELDS:
        if field["key"] in fields:
            continue
        synonyms = sorted(
            set(normalize_header(s) for s in field["synonyms"] if len(normalize_header(s)) >= 2),
            key=len, reverse=True,
        )
        for syn in synonyms:
            hit = None
            for idx, norm in enumerate(normalized):
                if idx in taken or idx in blocked or not norm:
                    continue
                if syn in norm:
                    hit = idx
                    break
            if hit is not None:
                fields[field["key"]] = hit
                match[field["key"]] = "contains"
                synonym_of[field["key"]] = syn
                taken.add(hit)
                break

    for idx, name in enumerate(header):
        if idx not in taken and idx not in blocked:
            ignored.append((idx, name, "unmapped"))
    return {"fields": fields, "match": match, "synonym": synonym_of, "ignored": ignored}


def _days_in_month(year, month):
    if month == 2 and ((year % 4 == 0 and year % 100 != 0) or year % 400 == 0):
        return 29
    return (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def _build_date(year, month, day):
    if not (1990 <= year <= 2100):
        return None
    if not (1 <= month <= 12):
        return None
    if not (1 <= day <= _days_in_month(year, month)):
        return None
    return "%04d-%02d-%02d" % (year, month, day)


_TIME_TAIL = re.compile(r"\s*[Tt]?\s*\d{1,2}:\d{2}(:\d{2})?(\.\d+)?\s*(Z|[+-]\d{2}:?\d{2})?\s*$")
_PAREN = re.compile(r"^\((.*)\)$")
_ISO_LIKE = re.compile(
    r"^(\d{4})\s*[.\-/\u3131-\uD7A3]+\s*(\d{1,2})\s*[.\-/\u3131-\uD7A3]+\s*(\d{1,2})"
    r"\s*(?:일|日|day|d)?$")
_COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})$")
_EXCEL_EPOCH = _dt.date(1899, 12, 30)


def parse_date(value):
    """YYYY-MM-DD, 2026.12.01, 2026/12/1, 2026년 12월 1일, 20261201, ISO datetime, Excel serial."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if re.match(r"^\d{5}(\.\d+)?$", text):
        serial = float(text)
        if 20000 <= serial <= 80000:
            day = _EXCEL_EPOCH + _dt.timedelta(days=int(serial))
            return _build_date(day.year, day.month, day.day)
    text = _TIME_TAIL.sub("", text)
    text = text.replace("\u00a0", " ").strip()
    text = re.sub(r"\(.*?\)", "", text).strip().strip(".")
    match = _ISO_LIKE.match(text)
    if match:
        return _build_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    match = _COMPACT.match(text)
    if match:
        return _build_date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    return None


def parse_number(value):
    """Number from export cells: 1,234 · ₩12,000 · 3,500원 · (1,200) · 1.5만 · 2억 · - · N/A."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    if text in ("-", "—", "–", "N/A", "n/a", "NA", "null", "None", "."):
        return 0.0

    negative = False
    match = _PAREN.match(text)
    if match:
        negative = True
        text = match.group(1)

    multiplier = 1.0
    if re.search(r"억\s*$", text):
        multiplier = 100000000.0
        text = re.sub(r"억\s*$", "", text)
    elif re.search(r"만\s*$", text):
        multiplier = 10000.0
        text = re.sub(r"만\s*$", "", text)
    elif re.search(r"천\s*$", text):
        multiplier = 1000.0
        text = re.sub(r"천\s*$", "", text)

    for token in ("₩", "$", "€", "£", "원", "KRW", "krw", "USD", "usd", "%", "\u00a0", " "):
        text = text.replace(token, "")

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    else:
        text = text.replace(",", "")

    if not re.match(r"^[+-]?\d+(\.\d+)?$", text):
        return None
    try:
        number = float(text) * multiplier
    except ValueError:
        return None
    if negative:
        number = -abs(number)
    return number


# --------------------------------------------------------------------------- reading

_ENCODING_ORDER = ("utf-8-sig", "utf-8", "cp949", "euc-kr", "utf-16", "latin-1")
_MAX_HEADER_SCAN = 15


def decode_bytes(raw):
    for enc in _ENCODING_ORDER:
        try:
            return raw.decode(enc), enc
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", "replace"), "utf-8(replace)"


def sniff_delimiter(text):
    sample = "\n".join(text.splitlines()[:_MAX_HEADER_SCAN])
    counts = {",": sample.count(","), "\t": sample.count("\t"), ";": sample.count(";"), "|": sample.count("|")}
    best = max(counts, key=lambda k: counts[k])
    return best if counts[best] > 0 else ","


def clean_header_cells(cells):
    out = []
    for cell in cells:
        text = str(cell).replace("\ufeff", "").strip().replace("\n", " ")
        text = re.sub(r"\s{2,}", " ", text)
        out.append(text)
    return out


def find_header(rows):
    """Return (0-based index, cleaned header, mapping) for the best candidate header row."""
    fallback = None
    for idx, row in enumerate(rows[:_MAX_HEADER_SCAN]):
        cells = clean_header_cells(row)
        if len([c for c in cells if c]) < 2:
            continue
        mapping = map_header(cells)
        fields = mapping["fields"]
        if "date" in fields and "cost" in fields:
            return idx, cells, mapping
        if fallback is None and len(fields) >= 1:
            fallback = (idx, cells, mapping)
    if fallback is not None:
        return fallback
    for idx, row in enumerate(rows[:_MAX_HEADER_SCAN]):
        cells = clean_header_cells(row)
        if any(cells):
            return idx, cells, map_header(cells)
    return 0, [], map_header([])


def read_table(path):
    if not os.path.isfile(path):
        raise InputError("file not found: %s" % path)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as exc:
        raise InputError("cannot read %s (%s)" % (path, exc))
    if not raw.strip():
        raise InputError("file is empty: %s" % path)
    text, encoding = decode_bytes(raw)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    delimiter = sniff_delimiter(text)
    try:
        reader = csv.reader(io.StringIO(text), delimiter=delimiter, skipinitialspace=True)
        raw_rows = [row for row in reader]
    except csv.Error as exc:
        raise InputError("could not parse CSV: %s" % exc)
    if not raw_rows:
        raise InputError("no rows found in %s" % path)

    header_idx, header, mapping = find_header(raw_rows)
    width = len(header)
    if width == 0:
        raise InputError("no header row found in %s" % path)

    rows = []
    for offset, row in enumerate(raw_rows[header_idx + 1:]):
        if not any(str(c).strip() for c in row):
            continue
        cells = [str(c).strip() for c in row]
        if len(cells) < width:
            cells = cells + [""] * (width - len(cells))
        rows.append({"cells": cells[:width], "line": header_idx + 2 + offset})  # 1-based file line

    return {
        "name": os.path.basename(path),
        "path": path,
        "header": header,
        "rows": rows,
        "encoding": encoding,
        "delimiter": delimiter,
        "header_line": header_idx + 1,
        "title_lines_skipped": header_idx,
        "mapping": mapping,
    }


# --------------------------------------------------------------------------- analysis

def guess_channel(file_name):
    stem = re.sub(r"\.[A-Za-z0-9]+$", "", os.path.basename(file_name or ""))
    stem = re.sub(r"\d{4}[-_.]?\d{2}[-_.]?\d{2}.*$", "", stem)
    lower = re.sub(r"\s+", "", stem.lower())
    for channel, tokens in CHANNEL_TOKENS:
        for token in tokens:
            if len(token) >= 2 and token in lower:
                return channel
    return ""


def detect_currency(cells):
    joined = " ".join(str(c) for c in cells)
    upper = joined.upper()
    if "₩" in joined or "원" in joined or "KRW" in upper:
        return "KRW"
    if "$" in joined or "USD" in upper:
        return "USD"
    if "€" in joined or "EUR" in upper:
        return "EUR"
    if "£" in joined or "GBP" in upper:
        return "GBP"
    if "¥" in joined or "円" in joined or "JPY" in upper:
        return "JPY"
    return ""


def derive(row):
    impressions = row.get("impressions", 0.0)
    clicks = row.get("clicks", 0.0)
    cost = row.get("cost", 0.0)
    conversions = row.get("conversions", 0.0)
    revenue = row.get("revenue", 0.0)
    return {
        "ctr": (clicks / impressions * 100.0) if impressions > 0 else None,
        "cpc": (cost / clicks) if clicks > 0 else None,
        "cvr": (conversions / clicks * 100.0) if clicks > 0 else None,
        "cpa": (cost / conversions) if conversions > 0 else None,
        "roas": (revenue / cost * 100.0) if cost > 0 else None,
        "aov": (revenue / conversions) if conversions > 0 else None,
    }


def analyze(path, currency="auto"):
    table = read_table(path)
    header = table["header"]
    mapping = table["mapping"]
    fields = mapping["fields"]

    missing = [key for key in ("date", "cost") if key not in fields]
    if missing:
        names = ", ".join(FIELD_BY_KEY[k]["label_en"] for k in missing)
        raise InputError(
            "required column not found: %s. Found columns: %s" % (
                names, ", ".join("%r" % h for h in header[:12]) or "(none)")
        )

    date_idx = fields["date"]
    cost_idx = fields["cost"]
    rev_idx = fields.get("revenue")
    detected = detect_currency(
        [row["cells"][cost_idx] for row in table["rows"][:200]]
        + ([row["cells"][rev_idx] for row in table["rows"][:200]] if rev_idx is not None else [])
    )
    if str(currency).lower() == "auto":
        currency_code = detected or "KRW"
    else:
        currency_code = str(currency).upper()

    # Grouping key: campaign column, else channel column, else a single group.
    group_idx = None
    group_kind = "none"
    if fields.get("campaign") is not None:
        group_idx = fields["campaign"]
        group_kind = "campaign"
    elif fields.get("channel") is not None:
        group_idx = fields["channel"]
        group_kind = "channel"

    totals = dict((k, 0.0) for k in NUMERIC_KEYS)
    campaigns = {}
    daily = {}
    accepted = 0
    skipped = 0
    skipped_examples = []
    bad_cells = 0
    bad_examples = []
    negatives = 0

    for row in table["rows"]:
        cells = row["cells"]
        line = row["line"]
        iso = parse_date(cells[date_idx]) if date_idx < len(cells) else None
        if iso is None:
            skipped += 1
            if len(skipped_examples) < 3:
                raw = cells[date_idx] if date_idx < len(cells) else ""
                skipped_examples.append("line %d: %r" % (line, str(raw)[:24]))
            continue

        accepted += 1
        values = {}
        for key in NUMERIC_KEYS:
            idx = fields.get(key)
            if idx is None:
                values[key] = 0.0
                continue
            raw = cells[idx] if idx < len(cells) else ""
            number = parse_number(raw)
            if number is None:
                values[key] = 0.0
                if str(raw).strip():
                    bad_cells += 1
                    if len(bad_examples) < 3:
                        bad_examples.append("line %d %s=%r" % (line, header[idx], str(raw)[:20]))
            else:
                values[key] = number
                if number < 0:
                    negatives += 1

        if group_idx is not None and group_idx < len(cells):
            group_name = cells[group_idx].strip() or "(unnamed)"
        else:
            group_name = ""

        bucket = campaigns.setdefault(group_name, dict((k, 0.0) for k in NUMERIC_KEYS))
        day = daily.setdefault(iso, dict((k, 0.0) for k in NUMERIC_KEYS))
        for key in NUMERIC_KEYS:
            totals[key] += values[key]
            bucket[key] += values[key]
            day[key] += values[key]

    if accepted == 0:
        raise InputError("no data rows with a readable date were found in %s" % table["name"])

    has_revenue = fields.get("revenue") is not None
    has_conversions = fields.get("conversions") is not None

    campaign_rows = []
    for name, metrics in campaigns.items():
        entry = {"name": name}
        entry.update(metrics)
        entry.update(derive(metrics))
        if not has_revenue:
            entry["roas"] = None
            entry["aov"] = None
        if not has_conversions:
            entry["cvr"] = None
            entry["cpa"] = None
        entry["share"] = (metrics["cost"] / totals["cost"] * 100.0) if totals["cost"] > 0 else None
        campaign_rows.append(entry)
    campaign_rows.sort(key=lambda c: (-c["cost"], -c["revenue"], c["name"]))

    dates = sorted(daily)
    start, end = dates[0], dates[-1]
    start_d = _dt.date(int(start[:4]), int(start[5:7]), int(start[8:10]))
    end_d = _dt.date(int(end[:4]), int(end[5:7]), int(end[8:10]))
    span_days = (end_d - start_d).days + 1

    derived = derive(totals)
    if not has_revenue:
        derived["roas"] = None
        derived["aov"] = None
    if not has_conversions:
        derived["cvr"] = None
        derived["cpa"] = None

    # Chart buckets: daily up to 31 days of data, weekly after that.
    daily_rows = []
    for iso in dates:
        entry = {"date": iso}
        entry.update(daily[iso])
        daily_rows.append(entry)
    if len(daily_rows) <= 31:
        granularity = "daily"
        buckets = [{"key": d["date"], "date": d["date"], "cost": d["cost"], "revenue": d["revenue"]}
                   for d in daily_rows]
    else:
        granularity = "weekly"
        weeks = {}
        for d in daily_rows:
            day = _dt.date(int(d["date"][:4]), int(d["date"][5:7]), int(d["date"][8:10]))
            monday = (day - _dt.timedelta(days=day.weekday())).isoformat()
            bucket = weeks.setdefault(monday, {"key": monday, "date": monday, "cost": 0.0, "revenue": 0.0})
            bucket["cost"] += d["cost"]
            bucket["revenue"] += d["revenue"]
        buckets = [weeks[k] for k in sorted(weeks)]

    ignored = mapping["ignored"]
    rate_ignored = [name for _, name, reason in ignored if reason == "rate"]
    unmapped = [name for _, name, reason in ignored if reason == "unmapped"]

    mapped = []
    for key in ("date", "channel", "campaign", "impressions", "clicks", "cost", "conversions", "revenue"):
        if key in fields:
            idx = fields[key]
            mapped.append({
                "key": key,
                "column": header[idx],
                "method": mapping["match"].get(key, "exact"),
            })

    return {
        "version": __version__,
        "file": table["name"],
        "encoding": table["encoding"],
        "delimiter": table["delimiter"],
        "header": header,
        "header_line": table["header_line"],
        "title_lines_skipped": table["title_lines_skipped"],
        "mapped": mapped,
        "unmapped": unmapped,
        "rate_ignored": rate_ignored,
        "group_kind": group_kind,
        "has_revenue": has_revenue,
        "has_conversions": has_conversions,
        "currency": currency_code,
        "rows_total": len(table["rows"]),
        "rows_accepted": accepted,
        "rows_skipped": skipped,
        "skipped_examples": skipped_examples,
        "bad_cells": bad_cells,
        "bad_examples": bad_examples,
        "negative_values": negatives,
        "period": {
            "start": start,
            "end": end,
            "days": span_days,
            "active_days": len(dates),
            "missing_days": span_days - len(dates),
        },
        "totals": totals,
        "derived": derived,
        "campaigns": campaign_rows,
        "daily": daily_rows,
        "chart": {"granularity": granularity, "buckets": buckets},
        "channel": guess_channel(table["name"]),
    }


# --------------------------------------------------------------------------- formatting

def money_symbol(currency):
    return LABELS["en"]["money_symbols"].get(str(currency).upper(), str(currency).upper() + " ")


def format_money(value, currency):
    if value is None:
        return "—"
    cur = str(currency).upper()
    decimals = 0 if cur in ("KRW", "JPY") else 2
    sign = "-" if value < 0 else ""
    body = "{:,.{d}f}".format(abs(float(value)), d=decimals)
    return "%s%s%s" % (sign, money_symbol(cur), body)


def format_number(value):
    if value is None:
        return "—"
    if abs(value - round(value)) < 1e-9:
        return "{:,.0f}".format(value)
    return "{:,.2f}".format(value)


def format_int(value):
    if value is None:
        return "—"
    return "{:,.0f}".format(value)


def format_pct(value):
    if value is None:
        return "—"
    return "{:.2f}%".format(value)


def _short_number(value, digits=2):
    text = ("{:,.%df}" % digits).format(value)
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def format_compact_money(value, currency, lang):
    """Axis labels: ₩1,234만 / ₩1.25억 (ko) or ₩1.25M / ₩1.2B (en)."""
    if value == 0:
        return money_symbol(currency) + "0"
    symbol = money_symbol(currency)
    cur = str(currency).upper()
    if lang == "ko" and cur == "KRW":
        if abs(value) >= 1e8:
            return "%s%s억" % (symbol, _short_number(value / 1e8, 2))
        if abs(value) >= 1e4:
            man = value / 1e4
            if abs(man - round(man)) < 0.05:
                return "%s%s만" % (symbol, "{:,.0f}".format(man))
            return "%s%s만" % (symbol, _short_number(man, 1))
        return "%s%s" % (symbol, "{:,.0f}".format(value))
    if abs(value) >= 1e9:
        return "%s%sB" % (symbol, _short_number(value / 1e9, 2))
    if abs(value) >= 1e6:
        return "%s%sM" % (symbol, _short_number(value / 1e6, 2))
    if abs(value) >= 1e3:
        return "%s%sK" % (symbol, _short_number(value / 1e3, 2))
    return "%s%s" % (symbol, "{:,.0f}".format(value))


def format_short_date(iso):
    return "%s/%s" % (iso[5:7], iso[8:10])


def format_long_date(iso):
    """2026-12-01 -> Dec 1, 2026 (en) / 2026년 12월 1일 (ko)."""
    year, month, day = int(iso[:4]), int(iso[5:7]), int(iso[8:10])
    return year, month, day


def format_date(iso, lang):
    year, month, day = format_long_date(iso)
    if lang == "ko":
        return "%d년 %d월 %d일" % (year, month, day)
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return "%s %d, %d" % (months[month - 1], day, year)


def default_title(result, lang):
    channel = result.get("channel") or ""
    if channel and channel in CHANNEL_LABELS[lang]:
        if lang == "ko":
            return "%s 성과 요약" % CHANNEL_LABELS["ko"][channel]
        return "%s performance summary" % CHANNEL_LABELS["en"][channel]
    return LABELS[lang]["default_title"]


def build_insights(result, lang):
    """Three or four evidence-carrying lines; every number comes from the result."""
    L = LABELS[lang]
    cur = result["currency"]
    money = lambda v: format_money(v, cur)
    pct = format_pct
    insights = []
    totals = result["totals"]
    derived = result["derived"]
    campaigns = result["campaigns"]
    has_revenue = result["has_revenue"]
    has_conversions = result["has_conversions"]

    if totals["cost"] <= 0:
        insights.append(L["insight_zero_cost"])
        return insights

    with_cost = [c for c in campaigns if c["cost"] > 0]
    if with_cost:
        top = max(with_cost, key=lambda c: (c["cost"], c["name"]))
        if len(campaigns) > 1 and top["share"] is not None:
            if has_revenue and top["roas"] is not None:
                if lang == "ko":
                    insights.append(L["insight_spend_top"] % (
                        top["name"], pct(top["share"]), money(top["cost"]), pct(top["roas"])))
                else:
                    insights.append(L["insight_spend_top"] % (
                        top["name"], pct(top["share"]), money(top["cost"]),
                        L["insight_spend_top_roas"] % pct(top["roas"])))
            else:
                if lang == "ko":
                    insights.append("%s 캠페인이 광고비의 %s(%s)를 썼습니다." % (
                        top["name"], pct(top["share"]), money(top["cost"])))
                else:
                    insights.append("%s took %s of spend (%s)." % (
                        top["name"], pct(top["share"]), money(top["cost"])))

        if has_revenue:
            at_scale = [c for c in with_cost if (c["share"] or 0) >= 10.0]
            pool = at_scale if len(at_scale) >= 2 else with_cost
            ranked = [c for c in pool if c["roas"] is not None]
            if ranked:
                best = max(ranked, key=lambda c: (c["roas"], -c["cost"], c["name"]))
                if len(campaigns) > 1:
                    insights.append(L["insight_best_scale"] % (
                        best["name"], pct(best["roas"]), money(best["cost"])))
                if len(ranked) >= 2 and derived["roas"] is not None:
                    weakest = min(ranked, key=lambda c: (c["roas"], c["cost"], c["name"]))
                    if weakest["name"] != best["name"] and weakest["roas"] < derived["roas"]:
                        insights.append(L["insight_weak_scale"] % (
                            weakest["name"], pct(weakest["roas"]), money(weakest["cost"]),
                            pct(derived["roas"])))

    if has_conversions and totals["conversions"] > 0 and has_revenue and totals["revenue"] == 0:
        insights.append(L["insight_tracking_gap"])
    elif not has_revenue and lang == "en":
        insights.append(L["insight_no_revenue"])
    elif not has_revenue and lang == "ko" and len(insights) < 1:
        insights.append(L["insight_no_revenue"])

    daily = [d for d in result["daily"] if d["cost"] > 0]
    if daily and len(insights) < 4:
        if has_revenue and totals["revenue"] > 0:
            best_day = max(daily, key=lambda d: (d["revenue"], d["date"]))
            day_derived = derive(best_day)
            insights.append(L["insight_best_day"] % (
                format_date(best_day["date"], lang), money(best_day["revenue"]),
                money(best_day["cost"]), pct(day_derived["roas"])))
        else:
            peak = max(daily, key=lambda d: (d["cost"], d["date"]))
            insights.append(L["insight_peak_cost_day"] % (
                format_date(peak["date"], lang), money(peak["cost"])))

    return insights[:4]


# --------------------------------------------------------------------------- html

_CSS = """
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:#f2f4fa;color:#111622;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Helvetica,Arial,'Liberation Sans','DejaVu Sans','Noto Sans KR','Noto Sans CJK KR','Malgun Gothic',sans-serif;font-size:14px;line-height:1.45;-webkit-font-smoothing:antialiased}
.page{max-width:1040px;margin:24px auto;background:#fff;border-radius:14px;box-shadow:0 18px 50px rgba(16,24,48,.10);overflow:hidden}
.topbar{height:6px;background:linear-gradient(90deg,#2f5bea 0%,#6d8cff 55%,#aebef8 100%)}
.inner{padding:34px 44px 38px}
.brand{display:flex;align-items:center;justify-content:space-between;gap:16px}
.brandleft{display:flex;align-items:center;gap:12px}
.mark{width:34px;height:34px;border-radius:9px;background:#2f5bea;color:#fff;font-weight:800;font-size:13px;display:flex;align-items:center;justify-content:center;letter-spacing:.02em}
.brandname{font-weight:800;font-size:15px;letter-spacing:-.01em}
.brandsub{font-size:10.5px;letter-spacing:.14em;color:#7b8497;font-weight:700;margin-top:1px}
.badge{font-size:10.5px;letter-spacing:.12em;font-weight:800;color:#2f5bea;background:#eef2ff;border:1px solid #dbe3ff;border-radius:999px;padding:6px 12px;white-space:nowrap}
h1{font-size:29px;line-height:1.15;letter-spacing:-.02em;margin:22px 0 8px;font-weight:800}
.meta{display:flex;flex-wrap:wrap;gap:6px 22px;color:#5a6478;font-size:13px;margin-bottom:24px}
.meta b{color:#111622;font-weight:700}
.meta span{white-space:nowrap}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}
.kpi{border:1px solid #e3e7f0;border-radius:11px;padding:14px 16px 13px;background:#fff}
.kpi .label{font-size:10.5px;letter-spacing:.13em;color:#7b8497;font-weight:800;text-transform:uppercase}
.kpi .value{font-size:26px;font-weight:800;letter-spacing:-.02em;margin-top:5px;font-variant-numeric:tabular-nums;white-space:nowrap}
.kpi .note{font-size:11.5px;color:#7b8497;margin-top:3px}
.kpi.accent{background:#f5f7ff;border-color:#dbe3ff}
.kpi.accent .value{color:#2f5bea}
.strip{display:grid;grid-template-columns:repeat(6,1fr);border:1px solid #e3e7f0;border-radius:11px;margin-top:12px;overflow:hidden}
.strip .cell{padding:10px 14px;border-left:1px solid #eef1f7}
.strip .cell:first-child{border-left:0}
.strip .label{font-size:10px;letter-spacing:.11em;color:#7b8497;font-weight:800;text-transform:uppercase}
.strip .value{font-size:15px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums;white-space:nowrap}
section{margin-top:28px}
.sec-head{display:flex;align-items:baseline;justify-content:space-between;gap:16px;border-bottom:1px solid #e3e7f0;padding-bottom:8px;margin-bottom:14px}
.sec-head h2{font-size:11.5px;letter-spacing:.15em;color:#2f5bea;font-weight:800;margin:0;text-transform:uppercase}
.legend{display:flex;gap:14px;font-size:12px;color:#5a6478}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.insights{display:grid;gap:8px;margin:0;padding:0;list-style:none}
.insights li{border-left:3px solid #2f5bea;background:#f7f9ff;padding:10px 14px;border-radius:0 8px 8px 0;font-size:13.5px;color:#1c2438}
.insights li b{font-weight:700}
.chart{width:100%;border:1px solid #e3e7f0;border-radius:11px;padding:12px 12px 6px;background:#fff}
.chart svg{width:100%;height:auto;display:block}
.tablewrap{overflow-x:auto;border:1px solid #e3e7f0;border-radius:11px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{background:#f6f8fc;color:#66708a;font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;font-weight:800;text-align:right;padding:9px 10px;border-bottom:1px solid #e3e7f0;white-space:nowrap}
th:first-child,td:first-child{text-align:left}
td{padding:9px 10px;border-bottom:1px solid #eef1f7;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
td.name{white-space:normal;min-width:170px;font-weight:600;color:#1c2438}
td.share{min-width:66px}
tfoot td{background:#f6f8fc;font-weight:800;border-top:1px solid #dfe4ef;border-bottom:0}
.num-muted{color:#7b8497}
.roas-low{color:#b3261e;font-weight:700}
.notes{margin:0;padding:0;list-style:none;font-size:12.5px;color:#4a5468;display:grid;gap:7px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.chip{display:inline-block;background:#f2f4fa;border:1px solid #e3e7f0;border-radius:6px;padding:3px 8px;font-size:11.5px;color:#3d4658;white-space:nowrap}
.chip b{font-weight:700;color:#1c2438}
.chip.muted{color:#7b8497}
.upsell{margin-top:30px;border:1px solid #dbe3ff;background:linear-gradient(135deg,#f5f7ff 0%,#eef2ff 100%);border-radius:12px;padding:20px 22px;display:flex;gap:22px;align-items:center;justify-content:space-between}
.upsell h3{margin:0 0 5px;font-size:16.5px;letter-spacing:-.01em;font-weight:800}
.upsell p{margin:0;font-size:13px;color:#4a5468;max-width:610px;line-height:1.5}
.upsell a{display:inline-block;background:#2f5bea;color:#fff;text-decoration:none;font-weight:800;font-size:13.5px;padding:11px 18px;border-radius:9px;white-space:nowrap;box-shadow:0 8px 20px rgba(47,91,234,.28)}
.upsell .url{display:block;text-align:center;font-size:10.5px;color:#6b7488;margin-top:7px;letter-spacing:.02em}
.footer{margin-top:20px;display:flex;justify-content:space-between;gap:16px;flex-wrap:wrap;color:#8a93a6;font-size:11.5px}
@page{size:A4;margin:12mm}
@media (max-width:760px){
  .inner{padding:24px 20px 28px}
  .kpis{grid-template-columns:repeat(2,1fr)}
  .strip{grid-template-columns:repeat(3,1fr)}
  .strip .cell:nth-child(4){border-left:0}
  .strip .cell:nth-child(n+4){border-top:1px solid #eef1f7}
  .upsell{flex-direction:column;align-items:flex-start}
}
@media print{
  body{background:#fff}
  .page{max-width:none;margin:0;border-radius:0;box-shadow:none;overflow:visible}
  .inner{padding:0}
  .kpis{grid-template-columns:repeat(2,1fr);gap:10px}
  .strip{grid-template-columns:repeat(3,1fr)}
  .strip .cell:nth-child(4){border-left:0}
  .strip .cell:nth-child(n+4){border-top:1px solid #eef1f7}
  .upsell{flex-direction:column;align-items:flex-start}
  .sec-head{break-after:avoid;page-break-after:avoid}
  .kpi,.strip,.chart,.upsell,.insights li{break-inside:avoid;page-break-inside:avoid}
  tr{break-inside:avoid;page-break-inside:avoid}
  th{position:static;padding:5px 4px;font-size:7.5px;letter-spacing:.03em}
  td{padding:5px 4px;font-size:9px}
  td.name{min-width:0;white-space:normal;word-break:normal;overflow-wrap:anywhere}
  td.share{min-width:0}
  .tablewrap{overflow:visible}
  table{font-size:9px}
  .upsell a{box-shadow:none}
  section{margin-top:20px}
}
"""


def _esc(text):
    return _html.escape(str(text), quote=True)


def render_chart(result, lang):
    L = LABELS[lang]
    cur = result["currency"]
    buckets = result["chart"]["buckets"]
    has_revenue = result["has_revenue"]
    width, height = 960.0, 280.0
    left, right, top, bottom = 70.0, 16.0, 16.0, 30.0
    plot_w = width - left - right
    plot_h = height - top - bottom
    n = len(buckets)
    if n == 0:
        return '<div class="chart"><p class="num-muted">%s</p></div>' % _esc(L["chart_empty"])

    peak_values = [b["cost"] for b in buckets]
    if has_revenue:
        peak_values += [b["revenue"] for b in buckets]
    raw_max = max(peak_values) if peak_values else 0.0
    if raw_max <= 0:
        raw_max = 1.0
    exp = math.floor(math.log10(raw_max))
    frac = raw_max / (10 ** exp)
    if frac <= 1.0:
        nice_step = 1.0
    elif frac <= 2.0:
        nice_step = 2.0
    elif frac <= 2.5:
        nice_step = 2.5
    elif frac <= 5.0:
        nice_step = 5.0
    else:
        nice_step = 10.0
    nice_max = nice_step * (10 ** exp)

    slot = plot_w / n
    group_w = min(slot * 0.62, 46.0)
    gap = max(1.0, group_w * 0.08)
    series_count = 2 if has_revenue else 1
    bar_w = (group_w - gap * (series_count - 1)) / series_count

    parts = []
    parts.append('<svg viewBox="0 0 %.0f %.0f" role="img" aria-label="%s">' % (
        width, height, _esc(L["trend_daily"] if result["chart"]["granularity"] == "daily" else L["trend_weekly"])))

    # grid + y labels
    for i in range(5):
        frac_y = i / 4.0
        y = top + plot_h - frac_y * plot_h
        value = nice_max * frac_y
        parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#e6e9f2" stroke-width="1"/>' % (
            left, y, left + plot_w, y))
        parts.append('<text x="%.1f" y="%.1f" text-anchor="end" font-size="11" fill="#7b8497">%s</text>' % (
            left - 8, y + 4, _esc(format_compact_money(value, cur, lang))))

    # bars
    label_step = max(1, int(math.ceil(n / 8.0)))
    show_last = n - 1
    for i, bucket in enumerate(buckets):
        x0 = left + slot * i + (slot - group_w) / 2.0
        cost_h = (bucket["cost"] / nice_max) * plot_h if bucket["cost"] > 0 else 0.0
        rev_h = (bucket["revenue"] / nice_max) * plot_h if (has_revenue and bucket["revenue"] > 0) else 0.0
        if cost_h > 0:
            tip = "%s · %s %s" % (bucket["key"], L["legend_spend"], format_money(bucket["cost"], cur))
            if has_revenue:
                tip += " · %s %s" % (L["legend_revenue"], format_money(bucket["revenue"], cur))
            parts.append(
                '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="2" fill="#2f5bea"><title>%s</title></rect>' % (
                    x0, top + plot_h - cost_h, bar_w, cost_h, _esc(tip)))
        if has_revenue and rev_h > 0:
            x1 = x0 + bar_w + gap
            tip = "%s · %s %s" % (bucket["key"], L["legend_revenue"], format_money(bucket["revenue"], cur))
            parts.append(
                '<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="2" fill="#0e9f6e"><title>%s</title></rect>' % (
                    x1, top + plot_h - rev_h, bar_w, rev_h, _esc(tip)))
        if i % label_step == 0 or i == show_last:
            cx = left + slot * i + slot / 2.0
            parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" fill="#7b8497">%s</text>' % (
                cx, height - 9, _esc(format_short_date(bucket["date"]))))

    parts.append('</svg>')
    return '<div class="chart">%s</div>' % "".join(parts)


def render_html(result, lang="en", title=None):
    L = LABELS[lang]
    cur = result["currency"]
    title = title or default_title(result, lang)
    totals = result["totals"]
    derived = result["derived"]
    period = result["period"]
    money = lambda v: format_money(v, cur)

    # --- headline KPI cards
    spend_note = L["kpi_spend_note"] % (period["days"], len(result["campaigns"]))
    rev_note = L["kpi_revenue_note"] % format_money(derived["aov"], cur)
    kpi_cards = [
        (L["kpi_spend"], money(totals["cost"]), spend_note, False),
        (L["kpi_revenue"], money(totals["revenue"]), rev_note, False),
        (L["kpi_roas"], format_pct(derived["roas"]), L["kpi_roas_note"], True),
        (L["kpi_conversions"], format_number(totals["conversions"]),
         L["kpi_conversions_note"] % format_pct(derived["cvr"]), False),
    ]
    kpi_html = "".join(
        '<div class="kpi%s"><div class="label">%s</div><div class="value">%s</div><div class="note">%s</div></div>' % (
            " accent" if accent else "", _esc(label), _esc(value), _esc(note))
        for label, value, note, accent in kpi_cards)

    strip_cells = [
        (L["kpi_impressions"], format_int(totals["impressions"])),
        (L["kpi_clicks"], format_int(totals["clicks"])),
        (L["kpi_ctr"], format_pct(derived["ctr"])),
        (L["kpi_cpc"], format_money(derived["cpc"], cur)),
        (L["kpi_cvr"], format_pct(derived["cvr"])),
        (L["kpi_cpa"], format_money(derived["cpa"], cur)),
    ]
    strip_html = "".join(
        '<div class="cell"><div class="label">%s</div><div class="value">%s</div></div>' % (
            _esc(label), _esc(value)) for label, value in strip_cells)

    insights_html = "".join("<li>%s</li>" % _esc(line) for line in build_insights(result, lang))

    # --- campaign table
    def metric_cell(value, text=None, cls=""):
        cls_attr = ' class="%s"' % cls if cls else ""
        return "<td%s>%s</td>" % (cls_attr, _esc(text if text is not None else value))

    body_rows = []
    for c in result["campaigns"]:
        name = c["name"] if result["group_kind"] != "none" and c["name"] else L["group_all"]
        share_pct = c["share"] if c["share"] is not None else 0.0
        share_style = ' style="background:linear-gradient(90deg,#dbe3ff %.1f%%,transparent %.1f%%)"' % (
            min(max(share_pct, 0.0), 100.0), min(max(share_pct, 0.0), 100.0))
        roas_cls = "roas-low" if (c["roas"] is not None and c["roas"] < 100.0 and result["has_revenue"]) else ""
        cells = [
            '<td class="name">%s</td>' % _esc(name),
            metric_cell(None, money(c["cost"])),
            '<td class="share"%s>%s</td>' % (share_style, _esc(format_pct(c["share"]))),
            metric_cell(None, format_int(c["impressions"])),
            metric_cell(None, format_int(c["clicks"])),
            metric_cell(None, format_pct(c["ctr"])),
            metric_cell(None, format_money(c["cpc"], cur)),
            metric_cell(None, format_number(c["conversions"])),
            metric_cell(None, format_pct(c["cvr"])),
            metric_cell(None, format_money(c["cpa"], cur)),
            metric_cell(None, money(c["revenue"])),
            metric_cell(None, format_pct(c["roas"]), roas_cls),
        ]
        body_rows.append("<tr>%s</tr>" % "".join(cells))

    total_roas_cls = "roas-low" if (derived["roas"] is not None and derived["roas"] < 100.0 and result["has_revenue"]) else ""
    foot_cells = [
        '<td class="name">%s</td>' % _esc(L["total_row"]),
        "<td>%s</td>" % _esc(money(totals["cost"])),
        "<td>%s</td>" % (_esc(format_pct(100.0)) if totals["cost"] > 0 else "—"),
        "<td>%s</td>" % _esc(format_int(totals["impressions"])),
        "<td>%s</td>" % _esc(format_int(totals["clicks"])),
        "<td>%s</td>" % _esc(format_pct(derived["ctr"])),
        "<td>%s</td>" % _esc(format_money(derived["cpc"], cur)),
        "<td>%s</td>" % _esc(format_number(totals["conversions"])),
        "<td>%s</td>" % _esc(format_pct(derived["cvr"])),
        "<td>%s</td>" % _esc(format_money(derived["cpa"], cur)),
        "<td>%s</td>" % _esc(money(totals["revenue"])),
        '<td class="%s">%s</td>' % (total_roas_cls, _esc(format_pct(derived["roas"]))),
    ]

    table_html = (
        '<div class="tablewrap"><table><thead><tr>'
        '<th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th>'
        '<th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th><th>%s</th>'
        '</tr></thead><tbody>%s</tbody><tfoot><tr>%s</tr></tfoot></table></div>'
    ) % (
        _esc(L["col_campaign"]), _esc(L["col_spend"]), _esc(L["col_share"]),
        _esc(L["col_impressions"]), _esc(L["col_clicks"]), _esc(L["col_ctr"]),
        _esc(L["col_cpc"]), _esc(L["col_conversions"]), _esc(L["col_cvr"]),
        _esc(L["col_cpa"]), _esc(L["col_revenue"]), _esc(L["col_roas"]),
        "".join(body_rows), "".join(foot_cells))

    # --- data notes
    notes = []
    field_label = lambda key: FIELD_BY_KEY[key]["label_ko" if lang == "ko" else "label_en"]
    if result["header_line"] and result["header_line"] > 1:
        notes.append(L["note_header_line"] % (result["header_line"], result["title_lines_skipped"]))
    else:
        notes.append(L["note_header_first"])
    if result["group_kind"] == "none":
        notes.append(L["note_no_campaign"])

    rows_note = L["note_rows"] % (
        format_int(result["rows_total"]), format_int(result["rows_accepted"]),
        format_int(result["rows_skipped"]), format_int(result["bad_cells"]))
    examples = []
    if result["skipped_examples"]:
        examples.extend(result["skipped_examples"])
    if result["bad_examples"]:
        examples.extend(result["bad_examples"])
    if examples:
        rows_note += " " + L["note_rows_examples"] % "; ".join(examples)
    notes.append(rows_note)
    if result["negative_values"]:
        notes.append(L["note_negative"] % result["negative_values"])
    p = result["period"]
    notes.append(L["note_period"] % (p["days"], p["start"], p["end"], p["active_days"], p["missing_days"]))
    if result["has_conversions"] and totals["conversions"] > 0 and result["has_revenue"] and totals["revenue"] == 0:
        notes.append(L["note_tracking_gap"])
    if not result["has_revenue"]:
        notes.append(L["note_no_revenue"])
    if not result["has_conversions"]:
        notes.append(L["note_no_conversions"])
    if result["rate_ignored"]:
        notes.append(L["note_rate_ignored"] % ", ".join(result["rate_ignored"]))

    method_label = {
        "exact": L["note_mapped_method_exact"],
        "contains": L["note_mapped_method_contains"],
    }
    mapped_chips = "".join(
        '<span class="chip"><b>%s</b> ← %s <span class="num-muted">(%s)</span></span>' % (
            _esc(field_label(m["key"])), _esc(m["column"]),
            _esc(method_label.get(m["method"], m["method"])))
        for m in result["mapped"])
    unmapped_chips = ""
    if result["unmapped"]:
        unmapped_chips = '<div class="chips">%s</div>' % "".join(
            '<span class="chip muted">%s</span>' % _esc(name) for name in result["unmapped"][:12])

    notes_list = "".join("<li>%s</li>" % _esc(line) for line in notes)
    notes_html = (
        '<ul class="notes">%s</ul>'
        '<div class="chips">%s</div>%s'
    ) % (notes_list, mapped_chips, unmapped_chips)

    period_text = "%s → %s · %d %s" % (
        period["start"], period["end"], period["days"], L["unit_days"])
    meta_html = (
        '<div class="meta">'
        '<span>%s <b>%s</b></span>'
        '<span>%s <b>%s</b></span>'
        '<span>%s <b>%s</b></span>'
        '</div>'
    ) % (
        _esc(L["period"]), _esc(period_text),
        _esc(L["source"]), _esc(result["file"]),
        _esc(L["unit_rows"]), _esc(format_int(result["rows_accepted"])))

    legend_items = '<span><i style="background:#2f5bea"></i>%s</span>' % _esc(L["legend_spend"])
    if result["has_revenue"]:
        legend_items += '<span><i style="background:#0e9f6e"></i>%s</span>' % _esc(L["legend_revenue"])
    trend_heading = L["trend_daily"] if result["chart"]["granularity"] == "daily" else L["trend_weekly"]
    chart_html = render_chart(result, lang)

    upsell_html = (
        '<div class="upsell">'
        '<div><h3>%s</h3><p>%s</p></div>'
        '<div><a href="%s" target="_blank" rel="noopener">%s</a>'
        '<span class="url">%s</span></div>'
        '</div>'
    ) % (_esc(L["upsell_title"]), _esc(L["upsell_body"]), _esc(PRO_URL),
         _esc(L["upsell_cta"]), _esc(BRAND_URL_TEXT))

    doc = """<!doctype html>
<html lang="%(lang)s">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<style>%(css)s</style>
</head>
<body>
<div class="page">
<div class="topbar"></div>
<div class="inner">
  <div class="brand">
    <div class="brandleft">
      <div class="mark">RF</div>
      <div><div class="brandname">ReportFit Lite</div><div class="brandsub">%(by)s</div></div>
    </div>
    <div class="badge">%(badge)s</div>
  </div>
  <h1>%(title)s</h1>
  %(meta)s
  <div class="kpis">%(kpis)s</div>
  <div class="strip">%(strip)s</div>

  <section id="insights">
    <div class="sec-head"><h2>%(insights_heading)s</h2></div>
    <ul class="insights">%(insights)s</ul>
  </section>

  <section id="trend">
    <div class="sec-head"><h2>%(trend_heading)s</h2><div class="legend">%(legend)s</div></div>
    %(chart)s
  </section>

  <section id="campaigns">
    <div class="sec-head"><h2>%(table_heading)s</h2></div>
    %(table)s
  </section>

  <section id="notes">
    <div class="sec-head"><h2>%(notes_heading)s</h2></div>
    %(notes)s
  </section>

  %(upsell)s

  <div class="footer">
    <span>%(footer_meta)s</span>
    <span>%(print_hint)s</span>
  </div>
</div>
</div>
</body>
</html>
""" % {
        "lang": "ko" if lang == "ko" else "en",
        "title": _esc(title),
        "css": _CSS,
        "by": _esc(L["by"]),
        "badge": _esc(L["badge"]),
        "meta": meta_html,
        "kpis": kpi_html,
        "strip": strip_html,
        "insights_heading": _esc(L["insights_heading"]),
        "insights": insights_html,
        "trend_heading": _esc(trend_heading),
        "legend": legend_items,
        "chart": chart_html,
        "table_heading": _esc(L["table_heading"]),
        "table": table_html,
        "notes_heading": _esc(L["notes_heading"]),
        "notes": notes_html,
        "upsell": upsell_html,
        "footer_meta": _esc(L["footer_meta"]),
        "print_hint": _esc(L["print_hint"]),
    }
    return doc


def render_text(result, lang="en", title=None, out_path=None):
    L = LABELS[lang]
    cur = result["currency"]
    totals = result["totals"]
    derived = result["derived"]
    period = result["period"]
    lines = []
    lines.append(L["console_title"] % result["version"])
    lines.append("  %-10s %s" % (L["console_file"], result["file"]))
    lines.append("  %-10s %s" % (L["console_rows"], L["console_rows_value"] % (
        format_int(result["rows_total"]), format_int(result["rows_accepted"]),
        format_int(result["rows_skipped"]), format_int(result["bad_cells"]))))
    lines.append("  %-10s %s" % (L["console_period"], L["console_period_value"] % (
        period["start"], period["end"], period["active_days"], period["days"])))
    lines.append("  %-10s %s" % (L["kpi_spend"], format_money(totals["cost"], cur)))
    lines.append("  %-10s %s" % (L["kpi_revenue"], format_money(totals["revenue"], cur)))
    lines.append("  %-10s %s" % (L["kpi_roas"], format_pct(derived["roas"])))
    lines.append("  %-10s %s" % (L["kpi_conversions"], format_number(totals["conversions"])))
    lines.append("  %-10s %s" % (L["kpi_impressions"], format_int(totals["impressions"])))
    lines.append("  %-10s %s" % (L["kpi_clicks"], format_int(totals["clicks"])))
    lines.append("  %-10s %s" % (L["kpi_ctr"], format_pct(derived["ctr"])))
    lines.append("  %-10s %s" % (L["kpi_cpc"], format_money(derived["cpc"], cur)))
    lines.append("  %-10s %s" % (L["kpi_cvr"], format_pct(derived["cvr"])))
    lines.append("  %-10s %s" % (L["kpi_cpa"], format_money(derived["cpa"], cur)))
    if out_path:
        lines.append("  %-10s %s" % (L["console_report"], out_path))
    lines.append("  %-10s %s" % (L["console_next"], L["console_next_text"] % PRO_URL))
    return "\n".join(lines)


# --------------------------------------------------------------------------- cli

def build_parser():
    parser = argparse.ArgumentParser(
        prog="reportfit_lite.py",
        description="ReportFit Lite — turn ONE ad-platform CSV export into a clean, "
                    "self-contained HTML summary report. Free edition, standard library only.")
    parser.add_argument("csv", help="path to one CSV/TSV export (Naver, Meta, Google, Kakao, Coupang, or your own headers)")
    parser.add_argument("-o", "--out", default=None,
                        help="output HTML path (default: <csv name>-report.html in the current folder)")
    parser.add_argument("--title", default=None, help="report title (default: inferred from the file name)")
    parser.add_argument("--lang", choices=("en", "ko"), default="en", help="report language (default: en)")
    parser.add_argument("--currency", default="auto",
                        help="currency code for amounts, e.g. KRW, USD (default: auto — read from ₩/$/€/£ symbols, else KRW)")
    parser.add_argument("--version", action="version", version="ReportFit Lite %s" % __version__)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    out_path = args.out
    if not out_path:
        stem = os.path.splitext(os.path.basename(args.csv))[0]
        out_path = stem + "-report.html"
    try:
        result = analyze(args.csv, currency=args.currency)
    except InputError as exc:
        sys.stderr.write("%s %s\n" % (LABELS[args.lang]["errors_prefix"], exc))
        return 2
    title = args.title or default_title(result, args.lang)
    document = render_html(result, lang=args.lang, title=title)
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(document)
    print(render_text(result, lang=args.lang, title=title, out_path=os.path.abspath(out_path)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
