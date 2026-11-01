#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 윙 광고 보고서(xlsx/csv)를 읽어 키워드별 판정 엑셀을 만든다.

판정 규칙은 D6(스월백 #EcVrUPEfDEA)을 따른다.
- 연관성 없는 키워드, 범위가 넓은 키워드는 ROAS와 무관하게 제외한다.
- 비검색 지면은 매출 중심이라 건드리지 않는다.
- 클릭·광고비가 적으면 판단하지 않고 지켜본다.
- 손익분기 미달 키워드가 메인(광고비 상위 3)이면 바로 끄지 않고 점검한다.

D11 4분면(클릭 ≥ min_clicks, 광고비 ≥ 판매가×watch_spend_ratio 인 키워드):
- related 이고 주문 0 → 상세-키워드 불일치 점검(상세 보강 후 1주 재판정).
  단 광고비 ≥ 손익분기 광고비×2 이면 제외(전환 0, 손익분기×2 소진).
- 주문 수 상위 3위 related 키워드는 ROAS 미달이어도 보호(점검).
- CTR < 전체 평균 CTR×50% → 비고 '썸네일 점검(CTR 낮음)'.
- 실제 CPC > 최대 허용 CPC → 비고 '자동 캠페인: 목표ROAS 상향 / 수동: 입찰 인하·제외'.
"""

import argparse
import csv
import os
import re
import shutil
import sys
import tempfile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

VAT = 1.1
NONSEARCH = "(비검색/키워드없음)"

V_NONSEARCH = "비검색: 유지(매출 중심, 건드리지 않음)"
V_UNRELATED = "제외(연관성 없음)"
V_BROAD = "제외(범위 넓음, ROAS 무관·비검색으로)"
V_DATA = "지켜보기(데이터 부족)"
V_MISMATCH = "상세-키워드 불일치 점검(상세 보강 후 1주 재판정)"
V_ZERO = "제외(전환 0, 손익분기×2 소진)"
V_CHECK = "점검(메인 키워드: 마진·판매가·제한입찰가 확인)"
V_PROTECT = "점검(판매 기여 키워드 보호)"
V_CUT = "입찰 인하/목표ROAS 상향"
V_EXPAND = "수동 확장 후보"
V_KEEP = "유지"
VERDICTS = [V_NONSEARCH, V_UNRELATED, V_BROAD, V_DATA, V_MISMATCH, V_ZERO, V_CHECK, V_PROTECT,
            V_CUT, V_EXPAND, V_KEEP]

NOTE_THUMB = "썸네일 점검(CTR 낮음)"
NOTE_CPC = "자동 캠페인: 목표ROAS 상향 / 수동: 입찰 인하·제외"

REL_RELATED = "related"
REL_BROAD = "broad"
REL_UNRELATED = "unrelated"
REL_SKIP = "미분류"
REL_LABELS = {
    REL_RELATED: "related",
    REL_BROAD: "broad",
    REL_UNRELATED: "unrelated",
    REL_SKIP: "미분류",
}

LABELS = {
    "campaign": "캠페인",
    "adgroup": "광고그룹",
    "product": "상품",
    "keyword": "키워드",
    "impressions": "노출",
    "clicks": "클릭",
    "cost": "광고비",
    "orders": "주문",
    "revenue": "매출",
    "qty": "판매수량",
}

ALIASES = {
    "campaign": ["캠페인명", "캠페인"],
    "adgroup": ["광고그룹"],
    "product": ["광고집행상품명", "상품명", "옵션ID"],
    "keyword": ["키워드", "검색어"],
    "impressions": ["노출수", "노출"],
    "clicks": ["클릭수", "클릭"],
    "cost": ["광고비", "집행광고비"],
    "orders": ["총주문수(14일)", "총주문수(1일)", "주문수", "전환주문수"],
    "revenue": ["총전환매출액(14일)", "총전환매출액(1일)", "전환매출액", "매출"],
    "qty": ["총판매수량(14일)", "총판매수량(1일)", "판매수량"],
}

HEADER_FILL = PatternFill("solid", fgColor="DDEBF7")
FILL_RED = PatternFill("solid", fgColor="FFC7CE")
FILL_ORANGE = PatternFill("solid", fgColor="FFEB9C")
FILL_GREEN = PatternFill("solid", fgColor="C6EFCE")


def norm(value):
    if value is None:
        return ""
    return re.sub(r"\s+", "", str(value)).lower()


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def num(value):
    if value is None:
        return 0.0
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return 0.0
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    for token in (",", "원", "%", "₩", " ", "\u00a0", "\t"):
        text = text.replace(token, "")
    try:
        parsed = float(text)
    except ValueError:
        return 0.0
    return -parsed if negative else parsed


def safe_div(a, b):
    if a is None or b is None or b == 0:
        return None
    try:
        return a / b
    except ZeroDivisionError:
        return None


def parse_terms(text):
    """쉼표 구분 문자열을 공백 제거·소문자화한 단어 목록으로 바꾼다."""
    if not text:
        return []
    terms = []
    for part in re.split(r"[,，]", str(text)):
        token = norm(part)
        if token:
            terms.append(token)
    return terms


def has_common_substring(text, terms, size=2):
    """text와 terms 중 하나라도 size글자 이상 공통 부분 문자열이 있으면 True."""
    if len(text) < size:
        return False
    grams = {text[i:i + size] for i in range(len(text) - size + 1)}
    for term in terms:
        if len(term) < size:
            continue
        for i in range(len(term) - size + 1):
            if term[i:i + size] in grams:
                return True
    return False


def classify_keyword(keyword, product_terms, broad_terms):
    """키워드를 related / broad / unrelated 로 분류한다(D6).

    - related: 키워드가 product-term을 포함하거나, product-term이 키워드를 포함하면서
      키워드 길이가 그 term의 70% 이상.
    - broad: 키워드가 product-term의 부분 문자열이지만 70% 미만(예 '선풍기' ⊂ '손선풍기'),
      broad-terms 단어 포함, 또는 '선물' 포함.
    - unrelated: product-terms 중 어떤 것과도 2글자 이상 공통 부분 문자열이 없음.
    """
    if not product_terms:
        return REL_SKIP
    kw = norm(keyword)
    if not kw:
        return REL_SKIP

    for term in product_terms:
        if term and term in kw:
            return REL_RELATED

    containing = [len(term) for term in product_terms if kw in term]
    if containing:
        # 더 긴 term에 들어갈수록 범위가 넓은 키워드다. 가장 긴 term을 기준으로 본다.
        if len(kw) >= 0.7 * max(containing):
            return REL_RELATED
        return REL_BROAD

    if "선물" in kw:
        return REL_BROAD
    for term in broad_terms:
        if term and term in kw:
            return REL_BROAD

    if not has_common_substring(kw, product_terms, 2):
        return REL_UNRELATED

    # 부분 일치만 있는 경우는 제외 근거가 확실하지 않으므로 related로 남긴다.
    return REL_RELATED


def find_header(rows, limit=15):
    for index, row in enumerate(rows[:limit]):
        cells = [norm(cell) for cell in row]
        if any("노출" in cell for cell in cells) and any("클릭" in cell for cell in cells):
            return index
    return None


def build_mapping(header_row):
    headers = [norm(cell) for cell in header_row]
    mapping = {}
    for key, aliases in ALIASES.items():
        for alias in aliases:
            needle = norm(alias)
            for index, header in enumerate(headers):
                if header and needle in header:
                    mapping[key] = index
                    break
            if key in mapping:
                break
    return mapping


def print_mapping(header_row, mapping):
    print("[열 매핑]")
    for key, label in LABELS.items():
        index = mapping.get(key)
        if index is None:
            print("  %-8s <- (없음)" % label)
        else:
            print("  %-8s <- %s" % (label, clean(header_row[index])))


def read_rows(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        workbook = load_workbook(path, read_only=True, data_only=True)
        chosen = None
        fallback = None
        try:
            for sheet in workbook.worksheets:
                rows = [list(row) for row in sheet.iter_rows(values_only=True)]
                if fallback is None:
                    fallback = rows
                if find_header(rows) is not None:
                    chosen = rows
                    break
        finally:
            workbook.close()
        return chosen if chosen is not None else (fallback or [])
    if ext == ".xls":
        raise SystemExit("구형 .xls 형식은 지원하지 않습니다. xlsx 또는 csv로 저장한 뒤 다시 실행하세요.")
    for encoding in ("utf-8-sig", "cp949", "utf-8"):
        try:
            with open(path, "r", encoding=encoding, newline="") as handle:
                return [row for row in csv.reader(handle)]
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
        return [row for row in csv.reader(handle)]


def aggregate(rows, header_index, mapping):
    def cell(row, key):
        index = mapping.get(key)
        if index is None or index >= len(row):
            return None
        return row[index]

    groups = {}
    last_campaign = ""
    for row in rows[header_index + 1:]:
        campaign = clean(cell(row, "campaign"))
        if mapping.get("campaign") is not None:
            if campaign in ("합계", "총계", "소계", "전체") or campaign.endswith("합계") or campaign.endswith("총계"):
                continue
            if campaign:
                last_campaign = campaign
            else:
                campaign = last_campaign
            if not campaign:
                continue
        else:
            campaign = "(캠페인없음)"

        keyword = clean(cell(row, "keyword"))
        if not keyword:
            keyword = NONSEARCH

        impressions = num(cell(row, "impressions"))
        clicks = num(cell(row, "clicks"))
        cost = num(cell(row, "cost"))
        orders = num(cell(row, "orders"))
        revenue = num(cell(row, "revenue"))
        qty = num(cell(row, "qty"))

        if not any((impressions, clicks, cost, orders, revenue, qty)):
            continue

        key = (campaign, keyword)
        group = groups.get(key)
        if group is None:
            group = {
                "campaign": campaign,
                "adgroup": "",
                "product": "",
                "keyword": keyword,
                "impressions": 0.0,
                "clicks": 0.0,
                "cost": 0.0,
                "orders": 0.0,
                "revenue": 0.0,
                "qty": 0.0,
            }
            groups[key] = group

        group["impressions"] += impressions
        group["clicks"] += clicks
        group["cost"] += cost
        group["orders"] += orders
        group["revenue"] += revenue
        group["qty"] += qty

        adgroup = clean(cell(row, "adgroup"))
        if adgroup and not group["adgroup"]:
            group["adgroup"] = adgroup
        product = clean(cell(row, "product"))
        if product and not group["product"]:
            group["product"] = product

    return list(groups.values())


def compute_metrics(group, params):
    impressions = group["impressions"]
    clicks = group["clicks"]
    cost = group["cost"]
    orders = group["orders"]
    revenue = group["revenue"]

    ctr = safe_div(clicks, impressions)
    cvr = safe_div(orders, clicks)
    real_cpc = safe_div(cost * VAT, clicks)
    real_revenue = revenue * params["coupon_ratio"] * (1 - params["cancel_rate"])
    screen_roas = safe_div(revenue, cost)
    real_roas = safe_div(real_revenue, cost * VAT)
    cost_per_order = safe_div(cost, orders)
    max_cpc = params["breakeven_ad"] * cvr if cvr is not None else None
    breakeven_roas = safe_div(params["price"], params["breakeven_ad"])
    target_roas = safe_div(params["price"], params["target_ad"])

    return {
        "ctr": ctr,
        "cvr": cvr,
        "real_cpc": real_cpc,
        "real_revenue": real_revenue,
        "screen_roas": screen_roas,
        "real_roas": real_roas,
        "cost_per_order": cost_per_order,
        "max_cpc": max_cpc,
        "breakeven_roas": breakeven_roas,
        "target_roas": target_roas,
    }


def judge(group, metrics, params, relevance, is_main_keyword=False, is_top_order=False):
    keyword = group["keyword"]
    if keyword == NONSEARCH:
        return V_NONSEARCH
    if relevance == REL_UNRELATED:
        return V_UNRELATED
    if relevance == REL_BROAD:
        return V_BROAD

    clicks = group["clicks"]
    orders = group["orders"]
    cost = group["cost"]
    price = params["price"]

    watch_cost = price * params["watch_spend_ratio"]
    if clicks < params["min_clicks"] or cost < watch_cost:
        return V_DATA

    if orders == 0:
        if params["breakeven_ad"] > 0 and cost >= params["breakeven_ad"] * 2:
            return V_ZERO
        return V_MISMATCH

    screen_roas = metrics["screen_roas"]
    compare_roas = screen_roas if screen_roas is not None else float("inf")
    breakeven_roas = metrics["breakeven_roas"]

    if breakeven_roas is not None and compare_roas < breakeven_roas:
        if is_main_keyword:
            return V_CHECK
        if is_top_order:
            return V_PROTECT
        return V_CUT

    expand_floor = params["expand_roas"]
    if metrics["target_roas"] is not None:
        expand_floor = max(expand_floor, metrics["target_roas"])
    if compare_roas >= expand_floor and orders >= 2:
        return V_EXPAND

    return V_KEEP


def judge_note(record, params, avg_ctr):
    """판정 옆 비고(D11). 판단 대상(클릭·광고비 기준 통과) related 키워드에만 붙인다."""
    if record["keyword"] == NONSEARCH or record["relevance"] in (REL_UNRELATED, REL_BROAD):
        return ""
    if record["clicks"] < params["min_clicks"] or record["cost"] < params["price"] * params["watch_spend_ratio"]:
        return ""
    notes = []
    if avg_ctr and record["ctr"] is not None and record["ctr"] < avg_ctr * 0.5:
        notes.append(NOTE_THUMB)
    if (record["orders"] > 0 and record["max_cpc"] is not None and record["real_cpc"] is not None
            and record["real_cpc"] > record["max_cpc"]):
        notes.append(NOTE_CPC)
    return " / ".join(notes)


def build_records(groups, params):
    records = []
    for group in groups:
        record = dict(group)
        record.update(compute_metrics(group, params))
        record["relevance"] = classify_keyword(
            group["keyword"], params["product_terms"], params["broad_terms"])
        records.append(record)
    records.sort(key=lambda item: item["cost"], reverse=True)

    related = [record for record in records
               if record["relevance"] == REL_RELATED and record["keyword"] != NONSEARCH]
    main_keywords = {(record["campaign"], record["keyword"]) for record in related[:3]}
    by_orders = sorted((record for record in related if record["orders"] > 0),
                       key=lambda item: item["orders"], reverse=True)
    top_orders = {(record["campaign"], record["keyword"]) for record in by_orders[:3]}

    total_clicks = sum(record["clicks"] for record in records)
    total_impressions = sum(record["impressions"] for record in records)
    avg_ctr = safe_div(total_clicks, total_impressions)
    params["avg_ctr"] = avg_ctr

    for record in records:
        key = (record["campaign"], record["keyword"])
        is_main = key in main_keywords
        record["is_main"] = is_main
        record["is_top_order"] = key in top_orders
        record["verdict"] = judge(record, record, params, record["relevance"], is_main,
                                  record["is_top_order"])
        record["note"] = judge_note(record, params, avg_ctr)
    return records


def campaign_summary(records, params):
    buckets = {}
    for record in records:
        name = record["campaign"]
        bucket = buckets.get(name)
        if bucket is None:
            bucket = {
                "campaign": name,
                "keywords": 0,
                "impressions": 0.0,
                "clicks": 0.0,
                "cost": 0.0,
                "orders": 0.0,
                "revenue": 0.0,
                "qty": 0.0,
            }
            buckets[name] = bucket
        bucket["keywords"] += 1
        for key in ("impressions", "clicks", "cost", "orders", "revenue", "qty"):
            bucket[key] += record[key]

    result = []
    for bucket in buckets.values():
        bucket.update(compute_metrics(bucket, params))
        result.append(bucket)
    result.sort(key=lambda item: item["cost"], reverse=True)
    return result


def totals_of(records, params):
    total = {"impressions": 0.0, "clicks": 0.0, "cost": 0.0,
             "orders": 0.0, "revenue": 0.0, "qty": 0.0}
    for record in records:
        for key in total:
            total[key] += record[key]
    total.update(compute_metrics(total, params))
    return total


def excluded_keywords(records):
    """제외 판정 키워드를 쿠팡에 붙여 넣을 수 있는 쉼표 문자열로 만든다."""
    seen = []
    for record in records:
        if not record["verdict"].startswith("제외"):
            continue
        keyword = record["keyword"]
        if keyword and keyword != NONSEARCH and keyword not in seen:
            seen.append(keyword)
    return ",".join(seen)


def display_width(value):
    if value is None:
        return 0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return 12
    text = str(value)
    return sum(2 if ord(char) > 127 else 1 for char in text)


def write_sheet(worksheet, headers, rows, formats, verdict_col=None):
    worksheet.append(headers)
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for row in rows:
        worksheet.append(list(row))

    worksheet.freeze_panes = "A2"
    last_row = len(rows) + 1

    for column, fmt in enumerate(formats, start=1):
        if not fmt:
            continue
        for row_index in range(2, last_row + 1):
            worksheet.cell(row=row_index, column=column).number_format = fmt

    if verdict_col:
        for row_index in range(2, last_row + 1):
            cell = worksheet.cell(row=row_index, column=verdict_col)
            text = str(cell.value or "")
            if text.startswith("제외"):
                cell.fill = FILL_RED
            elif text.startswith("입찰 인하") or text.startswith("점검") or text.startswith("상세"):
                cell.fill = FILL_ORANGE
            elif text.startswith("수동 확장"):
                cell.fill = FILL_GREEN

    for column in range(1, len(headers) + 1):
        width = display_width(headers[column - 1])
        for row in rows:
            width = max(width, display_width(row[column - 1]))
        worksheet.column_dimensions[get_column_letter(column)].width = min(max(width + 2, 10), 50)


def write_summary_sheet(worksheet, rows):
    worksheet.append(["항목", "값"])
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for label, value, fmt in rows:
        worksheet.append([label, value])
        if fmt:
            worksheet.cell(row=worksheet.max_row, column=2).number_format = fmt

    worksheet.freeze_panes = "A2"
    worksheet.column_dimensions["A"].width = 44
    worksheet.column_dimensions["B"].width = 60


def summary_rows(records, totals, params):
    rows = []
    rows.append(("총 광고비(부가세 별도)", totals["cost"], "#,##0"))
    rows.append(("총 광고비(부가세 포함)", totals["cost"] * VAT, "#,##0"))
    rows.append(("총 매출(보고서 기준)", totals["revenue"], "#,##0"))
    rows.append(("총 매출(보정 반영)", totals["real_revenue"], "#,##0"))
    rows.append(("총 노출", totals["impressions"], "#,##0"))
    rows.append(("총 클릭", totals["clicks"], "#,##0"))
    rows.append(("총 주문", totals["orders"], "#,##0"))
    rows.append(("전체 CTR", totals["ctr"], "0.00%"))
    rows.append(("썸네일 점검 CTR 기준(전체 CTR×50%)",
                 totals["ctr"] * 0.5 if totals["ctr"] is not None else None, "0.00%"))
    rows.append(("전체 CVR(평균)", totals["cvr"], "0.00%"))
    rows.append(("화면 ROAS", totals["screen_roas"], "0.00"))
    rows.append(("실제 ROAS", totals["real_roas"], "0.00"))
    rows.append(("손익분기 ROAS", totals["breakeven_roas"], "0.00"))
    rows.append(("목표 ROAS", totals["target_roas"], "0.00"))
    average_cvr = totals["cvr"]
    rows.append(("평균 CVR 기준 최대허용 CPC",
                 params["breakeven_ad"] * average_cvr if average_cvr is not None else None,
                 "#,##0"))
    rows.append(("", None, None))
    rows.append(("판정별 현황", None, None))

    counts = {}
    for record in records:
        entry = counts.setdefault(record["verdict"], [0, 0.0])
        entry[0] += 1
        entry[1] += record["cost"]
    for verdict in VERDICTS:
        entry = counts.get(verdict, [0, 0.0])
        rows.append((verdict, "%d건 / 광고비 %s원" % (entry[0], format(entry[1], ",.0f")), None))

    rows.append(("", None, None))
    rows.append(("제외 키워드 복사용", excluded_keywords(records), None))
    rows.append(("", None, None))
    rows.append(("보정 가정", None, None))
    rows.append(("쿠폰 반영 비율(실제판매가/보고서가)", params["coupon_ratio"], "0.00"))
    rows.append(("취소·반품률", params["cancel_rate"], "0.00%"))
    rows.append(("부가세 배율", VAT, "0.00"))
    rows.append(("", None, None))
    rows.append(("입력 조건", None, None))
    rows.append(("판매가", params["price"], "#,##0"))
    rows.append(("개당 손익분기 광고비(부가세 별도)", params["breakeven_ad"], "#,##0"))
    rows.append(("개당 목표 광고비(부가세 별도)", params["target_ad"], "#,##0"))
    rows.append(("판정 최소 클릭수", params["min_clicks"], "#,##0"))
    rows.append(("지켜보기 광고비 기준(판매가×비율)",
                 params["price"] * params["watch_spend_ratio"], "#,##0"))
    rows.append(("지켜보기 광고비 비율", params["watch_spend_ratio"], "0.00"))
    rows.append(("확장 후보 ROAS 하한", params["expand_roas"], "0.00"))
    rows.append(("상품 핵심어(product-terms)",
                 ", ".join(params["product_terms"]) if params["product_terms"] else "(미지정)", None))
    rows.append(("넓은 단어(broad-terms)",
                 ", ".join(params["broad_terms"]) if params["broad_terms"] else "(미지정)", None))
    rows.append(("최소 입찰가", params["min_bid"], "#,##0"))
    return rows


def format_value(value, fmt):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if fmt == "0.00%":
        return "%.2f%%" % (value * 100)
    if fmt == "#,##0":
        return format(value, ",.0f")
    if fmt == "0.00":
        return "%.2f" % value
    return str(value)


def build_workbook(out_path, records, campaigns, params, totals):
    workbook = Workbook()

    worksheet = workbook.active
    worksheet.title = "키워드판정"
    headers = ["캠페인", "광고그룹", "상품", "키워드", "연관성", "노출", "클릭", "광고비", "주문", "매출",
               "판매수량", "CTR", "CVR", "실제CPC", "실제매출", "화면ROAS", "실제ROAS",
               "주문당광고비", "최대허용CPC", "판정", "비고"]
    formats = [None, None, None, None, None, "#,##0", "#,##0", "#,##0", "#,##0", "#,##0", "#,##0",
               "0.00%", "0.00%", "#,##0", "#,##0", "0.00", "0.00", "#,##0", "#,##0", None, None]
    rows = []
    for record in records:
        rows.append([
            record["campaign"], record["adgroup"], record["product"], record["keyword"],
            REL_LABELS.get(record["relevance"], record["relevance"]),
            record["impressions"], record["clicks"], record["cost"], record["orders"],
            record["revenue"], record["qty"], record["ctr"], record["cvr"], record["real_cpc"],
            record["real_revenue"], record["screen_roas"], record["real_roas"],
            record["cost_per_order"], record["max_cpc"], record["verdict"], record["note"],
        ])
    write_sheet(worksheet, headers, rows, formats, verdict_col=20)

    worksheet = workbook.create_sheet("캠페인요약")
    headers = ["캠페인", "키워드수", "노출", "클릭", "광고비", "주문", "매출", "판매수량",
               "CTR", "CVR", "실제CPC", "실제매출", "화면ROAS", "실제ROAS", "주문당광고비", "최대허용CPC"]
    formats = [None, "#,##0", "#,##0", "#,##0", "#,##0", "#,##0", "#,##0", "#,##0",
               "0.00%", "0.00%", "#,##0", "#,##0", "0.00", "0.00", "#,##0", "#,##0"]
    rows = []
    for campaign in campaigns:
        rows.append([
            campaign["campaign"], campaign["keywords"], campaign["impressions"], campaign["clicks"],
            campaign["cost"], campaign["orders"], campaign["revenue"], campaign["qty"],
            campaign["ctr"], campaign["cvr"], campaign["real_cpc"], campaign["real_revenue"],
            campaign["screen_roas"], campaign["real_roas"], campaign["cost_per_order"],
            campaign["max_cpc"],
        ])
    write_sheet(worksheet, headers, rows, formats)

    worksheet = workbook.create_sheet("전체요약")
    write_summary_sheet(worksheet, summary_rows(records, totals, params))

    worksheet = workbook.create_sheet("수동캠페인 키워드")
    headers = ["캠페인", "키워드", "클릭", "주문", "CVR", "화면ROAS", "최대허용CPC", "권장입찰가"]
    formats = [None, None, "#,##0", "#,##0", "0.00%", "0.00", "#,##0", "#,##0"]
    rows = []
    for record in records:
        if record["verdict"] != V_EXPAND:
            continue
        cap = record["max_cpc"]
        if cap is None or cap < params["min_bid"]:
            continue
        bid = min(params["min_bid"] + 10, cap)
        rows.append([
            record["campaign"], record["keyword"], record["clicks"], record["orders"],
            record["cvr"], record["screen_roas"], cap, float(int(round(bid))),
        ])
    write_sheet(worksheet, headers, rows, formats)

    workbook.save(out_path)


def run(input_path, out_path, params, quiet=False):
    rows = read_rows(input_path)
    header_index = find_header(rows)
    if header_index is None:
        raise SystemExit("헤더 행을 찾지 못했습니다: 처음 15행 안에 '노출'과 '클릭'이 함께 있는 행이 필요합니다.")

    mapping = build_mapping(rows[header_index])
    if not quiet:
        print_mapping(rows[header_index], mapping)
    if "impressions" not in mapping or "clicks" not in mapping:
        raise SystemExit("'노출'/'클릭' 열을 찾지 못했습니다. 보고서 형식을 확인하세요.")

    for key in ("cost", "orders", "revenue"):
        if key not in mapping:
            print("[경고] '%s' 열을 찾지 못해 0으로 계산합니다." % LABELS[key])

    if not params["product_terms"]:
        print("[경고] --product-terms 미지정: 키워드 연관성 분류를 건너뛰고 전부 related로 판정합니다.",
              file=sys.stderr)

    groups = aggregate(rows, header_index, mapping)
    if not groups:
        raise SystemExit("집계할 데이터 행이 없습니다.")

    records = build_records(groups, params)
    campaigns = campaign_summary(records, params)
    totals = totals_of(records, params)
    build_workbook(out_path, records, campaigns, params, totals)

    if not quiet:
        print()
        print("=== 전체요약 ===")
        for label, value, fmt in summary_rows(records, totals, params):
            if label:
                print("%s: %s" % (label, format_value(value, fmt)))
            else:
                print()
        print()
        print("결과 저장: %s" % out_path)

    return {"records": records, "campaigns": campaigns, "totals": totals}


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="쿠팡 윙 광고 보고서 키워드별 판정 엑셀 생성")
    parser.add_argument("input_file", nargs="?", help="입력 보고서 (.xlsx / .csv)")
    parser.add_argument("--out", default="coupang_ad_report_out.xlsx", help="결과 엑셀 경로")
    parser.add_argument("--price", type=float, default=0.0, help="판매가(원)")
    parser.add_argument("--breakeven-ad", type=float, default=0.0, help="개당 손익분기 광고비(부가세 별도)")
    parser.add_argument("--target-ad", type=float, default=None, help="개당 목표 광고비(부가세 별도)")
    parser.add_argument("--coupon-ratio", type=float, default=1.0, help="실제판매가/보고서가 비율")
    parser.add_argument("--cancel-rate", type=float, default=0.05, help="취소·반품률")
    parser.add_argument("--min-clicks", type=int, default=20, help="판정 최소 클릭수")
    parser.add_argument("--min-bid", type=float, default=100.0, help="최소 입찰가(원)")
    parser.add_argument("--product-terms", default="",
                        help="상품 핵심어(쉼표 구분). 예: \"손선풍기,휴대용 선풍기,핸디 선풍기,미니 선풍기\"")
    parser.add_argument("--broad-terms", default="",
                        help="사용자가 넓다고 지정하는 단어(쉼표 구분, 선택). 예: \"선물,여름용품\"")
    parser.add_argument("--watch-spend-ratio", type=float, default=0.3,
                        help="지켜보기 기준 광고비 비율(판매가×비율)")
    parser.add_argument("--expand-roas", type=float, default=6.0,
                        help="수동 확장 후보 화면 ROAS 하한(배수, 6.0=600%%)")
    parser.add_argument("--selftest", action="store_true", help="자체 테스트 실행")
    return parser.parse_args(argv)


def selftest():
    temp_dir = tempfile.mkdtemp(prefix="coupang_ad_report_selftest_")
    source = os.path.join(temp_dir, "sample_report.xlsx")
    output = os.path.join(temp_dir, "sample_out.xlsx")

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "보고서"
    worksheet.append(["쿠팡 광고 보고서(키워드별)"])
    worksheet.append(["기간: 2026-01-01 ~ 2026-01-31 / 통화: KRW"])
    worksheet.append(["캠페인명", "키워드", "노출수", "클릭수", "광고비",
                      "총 주문수(14일)", "총 전환매출액(14일)"])
    sample = [
        # 손선풍기: related, 광고비 큼, 화면 ROAS 400% < 손익분기 500% → 점검(메인)
        ("자동캠페인A", "손선풍기", 6000, 60, 20000, 3, 80000),
        # 선풍기: broad(손선풍기의 부분 문자열), ROAS 392% → 제외(범위 넓음)
        ("자동캠페인A", "선풍기", 8000, 50, 5000, 2, 19600),
        # 직장인 선물: broad(선물 포함), ROAS 533% → 제외(범위 넓음)
        ("자동캠페인A", "직장인 선물", 3000, 40, 3000, 2, 15990),
        # 핸디 선풍기: related, ROAS 800%, 주문 5 → 수동 확장 후보
        ("자동캠페인A", "핸디 선풍기", 9000, 30, 6000, 5, 48000),
        # 핸디 선풍기 BLDC: related, 클릭 2 < 20 → 지켜보기(광고비 9500 ≥ 6000 이어도 클릭 부족)
        ("자동캠페인A", "핸디 선풍기 BLDC", 500, 2, 9500, 0, 0),
        # 캠핑 의자: unrelated → 제외(연관성 없음)
        ("자동캠페인A", "캠핑 의자", 4000, 30, 2000, 1, 4000),
        # 비검색 지면 → 유지
        ("자동캠페인A", "", 8000, 200, 5000, 0, 0),
        # D11: related, 클릭 25, 광고비 7000(≥6000, <손익분기×2 8000), 주문 0 → 상세-키워드 불일치 점검
        #      CTR 0.25% < 전체 평균의 50% → 비고 썸네일 점검
        ("자동캠페인A", "미니 선풍기 무소음", 10000, 25, 7000, 0, 0),
        # D11: related, 클릭 40, 광고비 9000(≥8000), 주문 0 → 제외(전환 0, 손익분기×2 소진)
        ("자동캠페인A", "휴대용 선풍기 충전", 3000, 40, 9000, 0, 0),
        # D11: related, ROAS 300% < 500%, 광고비 상위 3 아님, 주문 4(상위 3) → 점검(판매 기여 키워드 보호)
        ("자동캠페인A", "미니 선풍기 휴대", 3000, 30, 6500, 4, 19500),
    ]
    for row in sample:
        worksheet.append(list(row))
    workbook.save(source)

    params = {
        "price": 20000.0,
        "breakeven_ad": 4000.0,
        "target_ad": 3000.0,
        "coupon_ratio": 1.0,
        "cancel_rate": 0.05,
        "min_clicks": 20,
        "min_bid": 100.0,
        "product_terms": parse_terms("손선풍기,휴대용 선풍기,핸디 선풍기,미니 선풍기"),
        "broad_terms": parse_terms("선물,여름용품"),
        "watch_spend_ratio": 0.3,
        "expand_roas": 6.0,
    }
    assert params["product_terms"] == ["손선풍기", "휴대용선풍기", "핸디선풍기", "미니선풍기"]
    result = run(source, output, params, quiet=True)

    expected = {
        "손선풍기": V_CHECK,
        "선풍기": V_BROAD,
        "직장인 선물": V_BROAD,
        "핸디 선풍기": V_EXPAND,
        "핸디 선풍기 BLDC": V_DATA,
        "캠핑 의자": V_UNRELATED,
        NONSEARCH: V_NONSEARCH,
        "미니 선풍기 무소음": V_MISMATCH,
        "휴대용 선풍기 충전": V_ZERO,
        "미니 선풍기 휴대": V_PROTECT,
    }
    assert len(result["records"]) == 10, len(result["records"])
    found = {record["keyword"]: record["verdict"] for record in result["records"]}
    for keyword, want in expected.items():
        assert found.get(keyword) == want, "%s: %r != %r" % (keyword, found.get(keyword), want)

    relevance = {record["keyword"]: record["relevance"] for record in result["records"]}
    assert relevance["손선풍기"] == REL_RELATED, relevance["손선풍기"]
    assert relevance["핸디 선풍기"] == REL_RELATED, relevance["핸디 선풍기"]
    assert relevance["핸디 선풍기 BLDC"] == REL_RELATED, relevance["핸디 선풍기 BLDC"]
    assert relevance["선풍기"] == REL_BROAD, relevance["선풍기"]
    assert relevance["직장인 선물"] == REL_BROAD, relevance["직장인 선물"]
    assert relevance["캠핑 의자"] == REL_UNRELATED, relevance["캠핑 의자"]

    notes = {record["keyword"]: record["note"] for record in result["records"]}
    assert notes["미니 선풍기 무소음"] == NOTE_THUMB, notes["미니 선풍기 무소음"]
    assert notes["핸디 선풍기"] == NOTE_THUMB, notes["핸디 선풍기"]
    assert notes["손선풍기"] == NOTE_CPC, notes["손선풍기"]
    assert notes["미니 선풍기 휴대"] == "", notes["미니 선풍기 휴대"]
    assert notes["휴대용 선풍기 충전"] == "", notes["휴대용 선풍기 충전"]
    assert notes["선풍기"] == "" and notes[NONSEARCH] == "", notes

    copy_text = excluded_keywords(result["records"])
    assert copy_text == "휴대용 선풍기 충전,선풍기,직장인 선물,캠핑 의자", copy_text
    assert classify_keyword("손선풍기", [], []) == REL_SKIP

    written = load_workbook(output)
    assert written.sheetnames == ["키워드판정", "캠페인요약", "전체요약", "수동캠페인 키워드"], written.sheetnames

    sheet = written["키워드판정"]
    assert sheet.cell(row=1, column=5).value == "연관성", sheet.cell(row=1, column=5).value
    assert sheet.cell(row=1, column=21).value == "비고", sheet.cell(row=1, column=21).value
    costs = [sheet.cell(row=row, column=8).value for row in range(2, sheet.max_row + 1)]
    assert costs == sorted(costs, reverse=True), costs

    summary = written["전체요약"]
    summary_values = {summary.cell(row=row, column=1).value: summary.cell(row=row, column=2).value
                      for row in range(2, summary.max_row + 1)}
    assert summary_values.get("제외 키워드 복사용") == copy_text, summary_values.get("제외 키워드 복사용")
    assert summary_values.get(V_BROAD) == "2건 / 광고비 8,000원", summary_values.get(V_BROAD)

    manual = written["수동캠페인 키워드"]
    assert manual.max_row == 2, manual.max_row
    assert manual.cell(row=2, column=2).value == "핸디 선풍기", manual.cell(row=2, column=2).value
    bids = [manual.cell(row=2, column=8).value]
    assert bids == [110], bids

    written.close()
    shutil.rmtree(temp_dir, ignore_errors=True)
    print("SELFTEST OK")


def main(argv=None):
    args = parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    if not args.input_file:
        print("사용법: python coupang_ad_report.py <보고서.xlsx|csv> --price 19900 --breakeven-ad 4000 "
              "--product-terms \"손선풍기,휴대용 선풍기\"", file=sys.stderr)
        return 2
    if not os.path.exists(args.input_file):
        print("입력 파일이 없습니다: %s" % args.input_file, file=sys.stderr)
        return 2
    if args.breakeven_ad <= 0:
        print("[경고] --breakeven-ad 가 0 이하입니다. 손익분기/목표 ROAS 판정이 동작하지 않습니다.",
              file=sys.stderr)

    target_ad = args.target_ad if args.target_ad is not None else args.breakeven_ad * 0.6
    params = {
        "price": args.price,
        "breakeven_ad": args.breakeven_ad,
        "target_ad": target_ad,
        "coupon_ratio": args.coupon_ratio,
        "cancel_rate": args.cancel_rate,
        "min_clicks": args.min_clicks,
        "min_bid": args.min_bid,
        "product_terms": parse_terms(args.product_terms),
        "broad_terms": parse_terms(args.broad_terms),
        "watch_spend_ratio": args.watch_spend_ratio,
        "expand_roas": args.expand_roas,
    }
    run(args.input_file, args.out, params)
    return 0


if __name__ == "__main__":
    sys.exit(main())
