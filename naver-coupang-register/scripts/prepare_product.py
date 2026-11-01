#!/usr/bin/env python3
"""상세페이지 메이커 완료폴더 1개 → 네이버/쿠팡 등록 계획(registration_plan.json) 생성.

- 메이커 산출물(1~5.png, detail_page.png, sections/*.png, source.json, metadata.json,
  copy_manifest.json, result.md)을 읽어 사실값만 추출한다. 값을 지어내지 않는다.
- 업로드용 이미지를 Aside 세션 폴더(--out) 안으로 ASCII 파일명으로 복사한다.
  (Aside 브라우저 setFiles 는 세션 디렉터리 밖 경로를 거부한다.)
- 마켓별 이미지 규격을 검사하고, 사람이 정해야 할 값은 needsUser 로 남긴다.

사용
  python prepare_product.py <완료폴더\\N 또는 N> --out <세션 tmp 폴더> [--cost-krw 5000 | --cost-cny 20]
"""
from __future__ import annotations

import argparse
import io
import json
import re
import shutil
import struct
import sys
from datetime import datetime
from pathlib import Path

# Windows PowerShell(cp949) 콘솔에서 한글/em-dash 출력 시 UnicodeEncodeError 크래시 방지 (audit A1/A2)
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass

SKILL_DIR = Path(__file__).resolve().parent.parent
PROFILE = json.loads((SKILL_DIR / "config" / "seller_profile.json").read_text(encoding="utf-8"))

COUPANG_PRICE_DIR = Path.home() / ".claude" / "skills" / "coupang-ads" / "scripts"
if str(COUPANG_PRICE_DIR) not in sys.path:
    sys.path.insert(0, str(COUPANG_PRICE_DIR))
from coupang_price import Item, analyze, ceil_to, parser as price_parser

SITE_SUFFIX = re.compile(r"\s*\|\s*[^|]{1,15}$")  # " | 쿠팡", " | 토스쇼핑" 등 사이트명 꼬리
BLOCK_MARKERS = ("사용권한이 없습니다", "사용권한이 제한", "Access Denied", "로봇이 아닙니다", "captcha")

# A3: 옵션값(색상·수량·규격 선택) 판별 — 상품명/고시 품명에서 제거할 세그먼트
OPTION_VALUE = re.compile(
    r"(^\d+\s*(개|매|장|팩|세트|입|병|캔|포|묶음|박스|p|pcs?)$"
    r"|화이트|블랙|그레이|그레이지|아이보리|베이지|네이비|카키|브라운|레드|블루|그린|핑크|퍼플|옐로우"
    r"|웜그레이|민트|라벤더|버건디|와인|카멜|크림|실버|골드|로즈골드"
    r"|흰색|검정|검은색|회색|남색|빨강|파랑|초록|분홍|보라|노랑|주황|갈색|하늘색"
    r"|색상\s*(랜덤|선택)?|랜덤|택1|옵션\s*\d*|사이즈\s*(선택)?|[SML]사이즈)",
    re.IGNORECASE,
)
# 색상 쿠팡 표준명 정규화 (근거 있는 소량 매핑 — 색상 표준명은 사실. legacy coupang_category_matcher 개념 이식)
COUPANG_COLOR = {
    "흰색": "화이트", "하양": "화이트", "white": "화이트",
    "검정": "블랙", "검은색": "블랙", "블랙색": "블랙", "black": "블랙",
    "회색": "그레이", "그레이색": "그레이", "gray": "그레이", "grey": "그레이",
    "남색": "네이비", "navy": "네이비", "빨강": "레드", "빨간색": "레드", "red": "레드",
    "파랑": "블루", "파란색": "블루", "blue": "블루", "초록": "그린", "녹색": "그린", "green": "그린",
    "분홍": "핑크", "pink": "핑크", "보라": "퍼플", "purple": "퍼플", "노랑": "옐로우", "yellow": "옐로우",
}


def normalize_coupang_color(word: str) -> str:
    """색상 단어를 쿠팡 표준 색상명으로. 매핑 없으면 원문 유지(추측 금지)."""
    return COUPANG_COLOR.get(nfc_lower(word), word)


def nfc_lower(s: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFC", str(s or "")).strip().lower()


def source_blocked(title: str, text: str) -> bool:
    t = (title or "").strip()
    if t in ("", "쿠팡!", "쿠팡", "Coupang") or t.startswith("Loading ") or t.startswith("http"):
        return True
    return any(m.lower() in (text or "")[:600].lower() for m in BLOCK_MARKERS)


def png_size(p: Path):
    with open(p, "rb") as fh:
        head = fh.read(26)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", head[16:24])
    if head[:2] == b"\xff\xd8":  # JPEG: 스캔
        data = p.read_bytes()
        i = 2
        while i < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg
    return None


def load_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def product_id_from_url(url: str):
    m = re.search(r"/vp/products/(\d+)", url or "")
    if m:
        return ("coupang", m.group(1))
    m = re.search(r"toss\.shopping/t/(\d+)", url or "")
    if m:
        return ("toss", m.group(1))
    m = re.search(r"[?&]id=(\d+)", url or "") or re.search(r"offer/(\d+)", url or "")
    if m:
        return ("1688/tmall", m.group(1))
    m = re.search(r"/products/(\d+)", url or "")
    return ("naver", m.group(1)) if m else (None, None)


def parse_facts(facts):
    """'키\t값\t키\t값' 형태의 고시 행을 dict 로."""
    out = {}
    for row in facts or []:
        cells = [c.strip() for c in str(row).split("\t")]
        if len(cells) >= 2 and len(cells) % 2 == 0:
            for k, val in zip(cells[0::2], cells[1::2]):
                if k and val:
                    out[k] = val
    return out


def strip_option_values(raw: str) -> str:
    """쉼표 뒤 옵션값(색상/수량 등)을 제거. "무선청소기 YQ-669, 화이트, 1개" → "무선청소기 YQ-669".

    A3: 이호 규칙상 옵션포괄/옵션값은 상품명·고시 품명에 금지. 쉼표 세그먼트 중 옵션성만 컷.
    브랜드 제거는 하지 않는다(고시 품명은 제품 정체성 유지). 상품명/고시 품명 공통 사용.
    """
    name = (raw or "").strip()
    if "," in name:
        segs = [s.strip() for s in name.split(",")]
        kept = [segs[0]]
        for s in segs[1:]:
            if s and not OPTION_VALUE.search(s):
                kept.append(s)
        name = " ".join(kept).strip()
    return re.sub(r"\s+", " ", name).strip()


def clean_name(raw: str, brands):
    name = SITE_SUFFIX.sub("", raw or "").strip()
    # 쿠팡 제목의 " - 대표키워드" 꼬리 분리
    tail = ""
    if " - " in name:
        name, tail = [s.strip() for s in name.rsplit(" - ", 1)]
    # A3: 쉼표 뒤 옵션값(색상/수량 등) 제거
    name = strip_option_values(name)
    for b in brands:
        name = re.sub(rf"(^|\s){re.escape(b)}(\s|$)", " ", name).strip()
    name = re.sub(r"\s+", " ", name)
    return name, tail


def parse_prices(text: str):
    nums = [int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?=\s*원)", text or "")]
    return nums


MAKER_FALLBACK_WORDS = {"생활용품", "인테리어소품", "공간활용", "실용템", "집들이선물", "살림템", "신혼집",
                        "정리용품", "실용아이템", "공간연출", "감성조명"}
SEED_STOP = {"상품", "구성", "옵션", "사용", "제품", "확인", "이런", "분께", "좋아요", "하세요", "있어요", "1개", "개"}
# 섹션 제목은 문장이라 조사·어미가 붙은 토큰을 뺀다 (명사형 후보만 남김)
NON_NOUN_END = re.compile(r"(으로|에서|에게|까지|부터|처럼|보다|하게|하고|해서|했다면|였다면|웠다면|졌다면|다면|"
                          r"세요|어요|아요|해요|네요|니다|습니다|는데|지만|으면|려면|는|은|을|를|이|가|로|에|도|의|과|와|"
                          r"면|게|고|한|던|된|운|인|할|될|찾|다|요|만|지|든|기)$")
SECTION_STOP = {"때마다", "간편하게", "다양하게", "자연스럽게", "깔끔하게", "가볍고", "평범한", "복잡하지",
                "디자인", "분명한", "이것만", "살펴볼수록", "화면에서", "익숙하지", "충분합니다", "특히"}


def keyword_seeds(cleaned, tail, sections, maker_kw, secondary_title):
    """F12 검증 전 '후보' 키워드. source 로 출처를 남긴다. 확정 키워드가 아니다."""
    seeds = []

    def add(k, source, confidence):
        k = re.sub(r"[^0-9A-Za-z가-힣+ ]", "", str(k or "")).strip()
        if len(k.replace(" ", "")) < 2 or k in SEED_STOP or re.fullmatch(r"[\d ]+", k):
            return
        if any(s["keyword"].replace(" ", "") == k.replace(" ", "") for s in seeds):
            return
        seeds.append({"keyword": k, "source": source, "confidence": confidence, "f12": None})

    if cleaned:
        add(cleaned.split(",")[0], "원상품명(전체)", "high")
        for tok in cleaned.replace(",", " ").split():
            add(tok, "원상품명(토큰)", "high")
    if tail:
        for t in re.split(r"[/,]", tail):
            add(t, "원상품 대표키워드(제목 꼬리)", "high")
    for s in sections:
        name = s.get("section_name", "")
        for tok in re.findall(r"[가-힣A-Za-z0-9]{2,}", name):
            if len(tok) >= 3 and not NON_NOUN_END.search(tok) and tok not in SECTION_STOP:
                add(tok, "메이커 섹션 제목", "medium")
    for k in maker_kw:
        add(k, "메이커 seo_keywords.json(규칙기반)" if k not in MAKER_FALLBACK_WORDS else "메이커 고정 대체어(근거 약함)",
            "low")
    return {"seeds": seeds[:40],
            "from1688": {"title": secondary_title, "needsTranslation": bool(re.search(r"[\u4e00-\u9fff]", secondary_title or "")),
                         "howTo": "중국어 제목·옵션명을 한국어 상품 용어로 번역해 후보에 추가(source='1688 번역')"},
            "rule": "후보일 뿐이다. naver_f12_capture.js 판정이 '미적용/판정불가'이거나 카테고리 relevance 가 실제 상품 카테고리를 가리키지 않으면 상품명·태그에 쓰지 않는다"}


def load_maker_keywords(folder: Path):
    p = folder / "market" / "seo_keywords.json"
    data = load_json(p) if p.exists() else None
    out = []
    if isinstance(data, list):
        out = [x if isinstance(x, str) else (x.get("keyword") or x.get("text") or "") for x in data]
    elif isinstance(data, dict):
        for key in ("keywords", "related_keywords", "seo_keywords", "tags", "search_tags"):
            v = data.get(key)
            if isinstance(v, list):
                out += [x if isinstance(x, str) else (x.get("keyword") or "") for x in v]
    return [x for x in out if x]


def section_copy(manifest, result_md: str):
    out = []
    for s in manifest.get("sections", []) or []:
        out.append({k: s.get(k) for k in ("section_index", "section_name", "headline", "subcopy") if s.get(k)})
    if not any("headline" in s for s in out):
        heads = re.findall(r"- 헤드라인:\s*(.+)", result_md or "")
        for i, h in enumerate(heads):
            if i < len(out):
                out[i]["headline"] = h.strip()
            else:
                out.append({"section_index": i + 1, "headline": h.strip()})
    return out


# ---------------------------------------------------------------- 연결 스킬 판정
# china-sourcing 3-6 인증 게이트 / coupang-ads §4 광고 시작 조건.
# 두 스킬은 값을 만들지 않고 판정 기준만 준다. 근거가 없으면 '판정불가'로 남긴다.

CERT_TARGETS = (
    ("전기·무선(전파/KC)", ("무선", "충전식", "충전하는", "usb충전", "배터리", "전동", "블루투스",
                            "전기장판", "전기매트", "전기요", "전기히터", "전기포트", "전기밥솥", "어댑터", "리모컨",
                            "led", "무드등", "스탠드조명", "선풍기", "가습기", "공기청정기", "전기면도기",
                            "헤어드라이어", "드라이기", "고데기", "전기주전자", "에어프라이어", "전자레인지")),
    ("어린이제품(KC)", ("유아", "아동", "어린이", "키즈", "베이비", "신생아", "유모차", "젖병")),
    ("식품접촉(식약처)", ("식기", "도마", "이유식", "텀블러", "밀폐", "조리", "주방", "식품", "컵", "냄비")),
    ("생활화학제품", ("세제", "살균", "소독", "방향제", "탈취", "코팅제", "페인트", "접착제")),
)


def certification_gate(title, facts, options_text=""):
    """china-sourcing 3-6. '판매 가능 / 인증 필요(대행 상담) / 보류' 3분류.

    키워드로 인증 대상을 찾고, 상품정보제공고시의 인증 항목과 대조한다.
    인증서 내용(번호·유효기간)을 확인하지 못하면 통과로 처리하지 않는다.
    """
    blob = " ".join(str(x or "") for x in (title, options_text,
                                             " ".join(str(v) for v in (facts or {}).values()))).lower()
    targets = [name for name, keys in CERT_TARGETS if any(k in blob for k in keys)]
    cert_text = nfc_lower(facts.get("인증/허가 사항") or facts.get("인증") or "")
    has_cert_number = bool(cert_text) and cert_text not in ("-", "해당없음", "해당 없음", "없음")
    if not targets:
        return {"verdict": "판매 가능", "targets": [],
                "basis": "키워드 기준 인증 대상 미검출",
                "certEvidence": cert_text or "상품정보제공고시 인증 항목 없음",
                "source": "china-sourcing 3-6"}
    if has_cert_number:
        return {"verdict": "판매 가능", "targets": targets,
                "basis": "인증 대상이나 상품정보제공고시에 인증 표기 있음 — 원본 인증서·모델명 대조 필요",
                "certEvidence": cert_text, "source": "china-sourcing 3-6"}
    return {"verdict": "인증 필요(대행 상담)", "targets": targets,
            "basis": "인증 대상인데 상품정보제공고시 인증 항목이 비어 있음",
            "certEvidence": cert_text or "비어 있음",
            "source": "china-sourcing 3-6"}


def ad_start_gate(pricing_suggested, supply, review_count=None):
    """coupang-ads §4 광고 전 점검. 캠페인은 만들지 않고 시작 여부만 판정한다."""
    s = pricing_suggested or {}
    reasons = []
    if review_count is None:
        reasons.append("리뷰 수 미확인 — 0개면 광고 보류(최소 10개, 권장 30개)")
    elif review_count == 0:
        reasons.append("리뷰 0개 — 광고 보류")
    max_cpc = s.get("maxCpc")
    if isinstance(max_cpc, (int, float)) and max_cpc < 100:
        reasons.append(f"최대 CPC {max_cpc}원 < 최소 입찰가 100원 — 광고하지 않음")
    if supply == "overseas_or_unknown":
        reasons.append("사입 상품 — 로켓그로스 입고 후 광고 권장(D11-3)")
    blocked = any("광고 비추천" in str(x) for x in (s.get("판정"),))
    verdict = "광고 보류" if (blocked or (review_count == 0)) else "조건부 가능"
    if review_count is None and not blocked:
        verdict = "판정불가(리뷰 수 미확인)"
    return {"verdict": verdict, "reasons": reasons,
            "learningTargetRoas": s.get("learningTargetRoas"),
            "breakevenRoas": s.get("breakevenRoas"),
            "maxCpc": max_cpc,
            "note": "캠페인 생성은 승인 후 별도 실행",
            "source": "coupang-ads §4"}


ROCKET_LEAD_DAYS = (3, 10)
ROCKET_BARCODE_FEE = {"일반": 125, "중형": 175}
ROCKET_FREE_STORAGE_DAYS = {"기본": 30, "의류·신발·액세서리": 45}
ROCKET_RETURN_REINSTOCK_FEE = 2000


def rocket_gate(supply, daily_sales=None, first_qty=None, barcode_agency=True, smart_placement=True):
    """rocket-growth-ops 입고 전 점검. 사입 상품만 대상.

    값을 확정하지 않고 '무엇을 확인해야 하는지'와 계산 결과만 낸다.
    물류비·보관료는 이 스킬에서 확정하지 않는다(D5).
    """
    if supply != "overseas_or_unknown":
        return {"verdict": "해당 없음", "reason": "사입 상품이 아님(로켓그로스 입고 전제 아님)",
                "source": "rocket-growth-ops"}

    free_days = ROCKET_FREE_STORAGE_DAYS["기본"]
    checks = [
        {"item": "입고 후 광고 순서", "value": "입고 완료 후 광고 시작", "status": "확인",
         "basis": "판매자배송은 로켓 필터에서 걸러진다(D11-3), rocket-growth-ops 규칙 1"},
        {"item": "입고 리드타임", "value": f"정상 {ROCKET_LEAD_DAYS[0]}일 / 병목 {ROCKET_LEAD_DAYS[1]}일",
         "status": "확인", "basis": "YUseiB8f1uU(06:05~06:30)"},
        {"item": "포장 순서", "value": "개별 포장 → 바코드 → 박스 문서 → 박스별 송장",
         "status": "확인", "basis": "Yz7D_LmAaGk(03:53~05:07)"},
    ]
    if barcode_agency:
        checks.append({"item": "바코드 부착 대행",
                       "value": f"일반 {ROCKET_BARCODE_FEE['일반']}원 / 중형 {ROCKET_BARCODE_FEE['중형']}원(개당, 2024-04 기준, 현행 확인 필요)",
                       "status": "현행 확인 필요", "basis": "YXiwtBdFPkA(03:46), Yz7D_LmAaGk(03:00~03:06)"})
    else:
        checks.append({"item": "바코드 부착", "value": "직접 부착(대행 미사용)", "status": "확인",
                       "basis": "대행과 입고 가능 센터 조건이 다르다"})
    if isinstance(first_qty, (int, float)) and isinstance(daily_sales, (int, float)) and daily_sales > 0:
        cover_days = round(first_qty / daily_sales, 1)
        checks.append({"item": "보관 가능 일수",
                       "value": f"{cover_days}일 (입고 {int(first_qty)}개 ÷ 일평균 {daily_sales}개, 무료 {free_days}일)",
                       "status": "무료 보관 내" if cover_days <= free_days else "무료 보관 초과 — 물량 축소 검토",
                       "basis": "YXiwtBdFPkA(02:57, 03:15), wing-fees-live(2026-10-22)"})
    else:
        checks.append({"item": "보관 가능 일수",
                       "value": f"무료 {free_days}일(의류·신발·액세서리 45일) — 입고 수량·일평균 판매량 미확인으로 계산 보류",
                       "status": "판정불가", "basis": "YXiwtBdFPkA(02:57, 03:15)"})
    checks.append({"item": "스마트 재고 배치", "value": "선택" if smart_placement else "미사용",
                   "status": "확인", "basis": "Yz7D_LmAaGk(06:46~08:23) 무료·평균 3일 단축 안내"})
    checks.append({"item": "반품 재판매·재입고비",
                   "value": f"재판매 옵션은 등급별 보상(3·10·15·20%), 재입고비 {ROCKET_RETURN_REINSTOCK_FEE:,}원(2만 원 이상, 프로모션 1,000원, 현행 확인 필요)",
                   "status": "현행 확인 필요", "basis": "IcipEDUabD0(04:22~05:12), QnCKGHwBMtk(01:49~02:11)"})
    checks.append({"item": "아이템 위너 매칭", "value": "입고 후 다른 판매자와 묶였는지 확인, 묶이면 분리 요청",
                   "status": "입고 후", "basis": "QFeG1dyVuKo(06:15, 07:01)"})
    return {
        "verdict": "입고 전 점검 필요",
        "checks": checks,
        "costs": {"barcodeFeePerUnit": ROCKET_BARCODE_FEE if barcode_agency else 0,
                  "returnReinstockFee": ROCKET_RETURN_REINSTOCK_FEE,
                  "note": "물류비·보관료 실액은 윙 요금표 현행값으로 coupang-pricing에서 계산한다(D5)"},
        "blocking": ["입고 수량·일평균 판매량이 정해지지 않으면 보관료 계산 불가 — 사용자 확인",
                     "바코드 부착 대행 여부에 따라 입고 가능 센터가 달라진다 — 입고 신청 전 확인"],
        "source": "rocket-growth-ops",
    }


def suggest_price(cost_krw=None, cost_ship=0, naver_fee_rate=0.0563, coupon_krw=0,
                  biz="saip", landed_rate=330, coupang_category=None, cost_cny=None):
    pr = PROFILE["pricing"]
    category_fee = pr.get("coupangCategoryFeeRate")
    if category_fee is not None:
        coupang_fee_rate = float(category_fee)
    elif coupang_category:
        coupang_fee_rate = None  # coupang_price 가 --category 로 윙 안내 수수료를 채운다
    else:
        coupang_fee_rate = 0.108
    fee_source = ("seller_profile.pricing.coupangCategoryFeeRate" if category_fee is not None
                  else (f"coupang_price --category {coupang_category} (윙 수수료 안내값)"
                        if coupang_category else "미확인 기본값"))
    naver_fee_source = "미확인 기본값" if naver_fee_rate == 0.0563 else "사용자 입력(--naver-fee-rate)"
    step = int(pr["roundTo"])

    # 위안으로 받았으면 위안 그대로 넘긴다. 원화로 환산해 --cost-krw 로 넘기면
    # coupang_price 가 그 금액을 '관세 전 상품가'로 보고 관세를 더해 값이 어긋난다.
    # landed-rate 는 --cost-ship 미지정일 때만 적용된다. 사입에서 0을 명시하면
    # 환율(200) 기준으로 되돌아가므로 값이 있을 때만 넘긴다.
    ship_args = ["--cost-ship", str(cost_ship)] if (cost_ship or biz == "daehaeng") else []
    if cost_cny is not None:
        cost_args = ["--cost-cny", str(cost_cny), "--landed-rate", str(landed_rate)]
    else:
        cost_args = ["--cost-krw", str(cost_krw)]
    base_args = [
        "--channel", "wing",
        "--ship-cost", str(pr["shippingCostKrw"]),
        "--vat-mode", pr.get("vatMode", "general"),
        "--target-margin", "0.15", "--target-roas", "5.0",
        "--ad-sales-ratio", "0.5",
        "--cny-rate", str(pr["cnyToKrw"]), "--round-to", str(step),
        "--coupon-krw", str(coupon_krw),
        "--biz", biz,
    ] + (["--cvr", "0.03"] if biz != "daehaeng" else []) + cost_args + ship_args
    # 구매대행은 --cvr 을 넘기지 않는다: coupang_price 가 자체 규칙(2%)을 적용해
    # --compare 의 '구매대행(wing)' 행과 값이 같아진다.

    def calculate(fee_rate, use_category=False):
        extra = (["--category", coupang_category] if (use_category and coupang_category)
                 else ["--fee-rate", str(fee_rate)])
        args = price_parser().parse_args(base_args + extra)
        result = analyze(args)
        if "오류" in result:
            raise ValueError(f"가격 계산 실패(수수료 {fee_rate}): {result['오류']}")
        return args, result

    coupang_args, coupang_result = calculate(coupang_fee_rate, use_category=True)
    _, naver_result = calculate(naver_fee_rate)
    effective_fee = getattr(coupang_args, "fee_rate", None) or coupang_fee_rate or 0.108
    sale = coupang_result["권장판매가"]["최종판매가"]
    registered_price = coupang_result["권장판매가"]["등록 판매가(쿠폰 전)"]
    list_price = ceil_to(registered_price / 0.8, 100)
    naver_sale = naver_result["권장판매가"]["최종판매가"]
    metrics = coupang_result["결과"]
    deductible, nondeductible = Item(coupang_args).fixed()
    return {
        "naverSalePrice_paidShipping": naver_sale,
        "coupangSalePrice_freeShipping": sale,
        "coupangOriginalPrice": list_price,
        "coupangSalePrice": sale,
        "coupangListPrice": list_price,
        "naverSalePrice": naver_sale,
        "breakevenRoas": metrics.get("손익분기 ROAS(쿠팡화면)"),
        "maxCpc": metrics.get("최대 허용 CPC(손익분기,부가세별도)"),
        "판정": metrics["판정"],
        "minAllowedPrice": metrics.get("최저 허용 판매가(광고 없이 순이익 0)"),
        "maxDiscountRate": metrics.get("최대 허용 할인율(등록 판매가 대비, 손익분기까지)"),
        "learningTargetRoas": metrics.get("학습 단계 목표ROAS(첫 1~2주)"),
        "profitTargetRoas": metrics.get("수익 단계 목표ROAS(주간 점검부터)"),
        "totalCostRate": metrics.get("총 비용률(수수료+물류·택배+광고, 판매가 대비)"),
        "warnings": coupang_result.get("메모", ""),
        "registeredPrice": registered_price,
        "formula": (
            "coupang_price.Item.net(P, P × 광고주문비중/목표ROAS) = 목표순이익률 × P; "
            "analyze()로 풀어 100원 단위 올림, VAT·수수료·광고비·배송비 반영; "
            f"쿠팡 수수료={effective_fee}, 네이버 수수료={naver_fee_rate}, "
            f"광고비율=0.5/5.0, 목표순이익률=0.15"
        ),
        "assumptions": {
            "channel": coupang_args.channel,
            "costKrw": coupang_args.cost_krw,
            "costCnyToKrw": coupang_args.cny_rate,
            "costShipKrw": coupang_args.cost_ship,
            "extraKrw": coupang_args.extra,
            "costVatDeductible": coupang_args.cost_vat_deductible,
            "coupangFeeRate": effective_fee,
            "coupangFeeRateSource": fee_source,
            "biz": biz,
            "landedRate": landed_rate,
            "coupangCategory": coupang_category,
            "naverFeeRate": naver_fee_rate,
            "naverFeeRateSource": naver_fee_source,
            "shipCostKrw": coupang_args.ship_cost,
            "vatMode": coupang_args.vat_mode,
            "simpleRate": coupang_args.simple_rate,
            "targetMargin": coupang_args.target_margin,
            "targetRoas": coupang_args.target_roas,
            "targetRoasDisplay": "500%",
            "adSalesRatio": coupang_args.ad_sales_ratio,
            "cvr": coupang_args.cvr,
            "returnRate": coupang_args.return_rate,
            "returnLossKrw": coupang_args.return_loss,
            "rgFulfill": coupang_args.rg_fulfill,
            "rgReturnPickup": coupang_args.rg_return_pickup,
            "rgRestock": coupang_args.rg_restock,
            "minBid": coupang_args.min_bid,
            "roundTo": coupang_args.round_to,
            "couponKrw": coupang_args.coupon_krw,
            "fixedDeductibleKrw": deductible,
            "fixedNonDeductibleKrw": nondeductible,
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--out", required=True, help="Aside 세션 tmp 안의 작업 폴더")
    ap.add_argument("--cost-krw", type=float)
    ap.add_argument("--cost-cny", type=float)
    ap.add_argument("--cost-ship", type=float, default=0)
    ap.add_argument("--coupon-krw", type=float, default=0, help="즉시할인·쿠폰 합계(원)")
    ap.add_argument("--naver-fee-rate", type=float, default=0.0563)
    ap.add_argument("--biz", choices=["saip", "daehaeng"], default="saip",
                    help="사입=위안×landed-rate, 구매대행=위안×환율+--cost-ship")
    ap.add_argument("--landed-rate", type=float, default=330,
                    help="[사입] 위안당 실매입가 어림값(D7 기본 330)")
    ap.add_argument("--coupang-category", default=None,
                    help="쿠팡 대분류명(예 가전디지털): 윙 안내 수수료를 coupang_price 에 넘긴다")
    ap.add_argument("--cost-evidence", default=None,
                    help="원가 출처 문구(예 '1688 추정 원가(위안×330, 2026-10-23 OmO 페이지 확인, <offer URL>)')")
    a = ap.parse_args()

    folder = Path(a.folder)
    if not folder.is_absolute() and not folder.exists():
        folder = Path(PROFILE["sourceFolders"]["makerDoneRoot"]) / a.folder
    folder = folder.resolve()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    blockers, warnings, needs_user = [], [], []
    src = load_json(folder / "source.json")
    meta = load_json(folder / "metadata.json")
    manifest = load_json(folder / "copy_manifest.json")
    result_md = (folder / "result.md").read_text(encoding="utf-8") if (folder / "result.md").exists() else ""
    if not src and not meta:
        blockers.append("source.json / metadata.json 이 없어 원상품 근거를 확인할 수 없습니다")

    url = src.get("url") or meta.get("url") or ""
    secondary = src.get("secondary_url") or meta.get("secondary_url") or ""
    kind, pid = product_id_from_url(url)
    meta_kind, meta_pid = product_id_from_url(meta.get("url", ""))
    if pid and meta_pid and pid != meta_pid:
        blockers.append(f"source.json 상품번호 {pid} 와 metadata.json 상품번호 {meta_pid} 가 다릅니다")

    facts = parse_facts(src.get("facts"))
    maker_of = facts.get("제조자(수입자)") or facts.get("제조자") or facts.get("제조사") or ""
    raw_title = src.get("product_name") or src.get("title") or meta.get("product_name") or ""
    first_token = (SITE_SUFFIX.sub("", raw_title).split() or [""])[0]
    brands = []
    if maker_of:
        brands.append(maker_of)
    if first_token and first_token == maker_of:
        pass
    elif first_token and maker_of and first_token in maker_of:
        brands.append(first_token)
    own = [b for b in PROFILE["seller"].get("ownBrands", []) if b and b in raw_title]
    brands = sorted(set(b for b in brands if b and not any(o in b for o in own)), key=len, reverse=True)
    blocked = source_blocked(raw_title, src.get("text", ""))
    needs_browser = []
    if blocked:
        cleaned, tail_kw = "", ""
        needs_browser.append(
            "원상품 페이지 수집이 차단/실패했습니다. Aside 브라우저로 source.url 을 직접 열어 상품명·가격·옵션·"
            "상품정보제공고시(제조자/제조국/인증)·브랜드를 읽고 plan.source 에 채운 뒤 진행하세요. "
            "그 전까지 상품명은 sectionCopy·1688 제목(secondaryTitle)으로만 추정 후보를 만들고 확정하지 않습니다")
    else:
        cleaned, tail_kw = clean_name(raw_title, brands)
    if own:
        warnings.append(f"자체 브랜드({', '.join(own)})로 판단해 브랜드를 유지합니다. 아니면 config ownBrands 에서 빼세요")

    origins = meta.get("source_image_counts_by_origin") or {}
    # 상품 URL 플랫폼이 최우선 근거다. 1688 상품에 참고용 ownerclan 이미지가 섞여 있어도
    # 사입으로 판정해야 로켓그로스 입고 단계가 켜진다.
    if kind == "1688/tmall":
        supply = "overseas_or_unknown"
        needs_user.append("공급 방식: 1688 직구 해외구매대행인지 국내 재고/위탁인지 확인 (쿠팡 해외구매대행은 해외 출고지·인보이스 필요)")
    elif "ownerclan" in origins or kind == "coupang":
        supply = "domestic"  # 국내 위탁/도매(오너클랜 등) → 국내 일반배송
    else:
        supply = "unknown"
        needs_user.append("공급 방식(국내배송/해외구매대행) 확인")

    prices = parse_prices(src.get("price_text") or meta.get("price_text") or "")
    if a.cost_krw:
        cost = a.cost_krw
    elif a.cost_cny:
        unit = a.landed_rate if a.biz == "saip" else PROFILE["pricing"]["cnyToKrw"]
        cost = a.cost_cny * unit
    else:
        cost = None
    pricing = {"sourcePriceTextKrw": prices, "note": "원상품(경쟁) 판매가 참고값. 원가 아님"}
    if cost:
        pricing["suggested"] = suggest_price(cost, cost_ship=a.cost_ship, naver_fee_rate=a.naver_fee_rate,
                                             coupon_krw=a.coupon_krw, biz=a.biz,
                                             landed_rate=a.landed_rate, coupang_category=a.coupang_category,
                                             cost_cny=a.cost_cny)
        pricing["costKrw"] = cost
        cost_label = a.cost_evidence or (
            f"1688 추정 원가(위안×{a.landed_rate:g})" if a.biz == "saip"
            else "구매대행 원가(위안×환율)+배송")
        pricing["costBasis"] = {
            "biz": a.biz,
            "costCny": a.cost_cny,
            "landedRate": a.landed_rate,
            "cnyToKrw": PROFILE["pricing"]["cnyToKrw"],
            "coupangCategory": a.coupang_category,
            "label": cost_label,
            "sourceUrl": ((src.get("secondary_source") or {}).get("url") or secondary or "").split("?")[0],
        }
        pricing["costEvidence"] = cost_label
    else:
        needs_user.append("판매가 또는 공급원가(원/위안) - 원가 근거가 없어 판매가를 계산하지 않았습니다")

    options = src.get("option_rows") or []
    if not options and not (src.get("options_text") or "").strip():
        warnings.append("수집된 옵션이 없습니다 → 단일상품으로 등록 (1688 원문 옵션이 있으면 확인)")

    # 이미지 — 완료된폴더는 루트에 1~5.png, 상세페이지 자동화 결과 폴더는 thumbnails/1~5.png 에 둔다.
    thumbs, missing = [], []
    for i in range(1, 6):
        candidates = [folder / f"{i}.png", folder / "thumbnails" / f"{i}.png"]
        p = next((c for c in candidates if c.exists()), candidates[0])
        (thumbs if p.exists() else missing).append(p)
    if missing:
        blockers.append("썸네일 누락: " + ", ".join(m.name for m in missing) + " (루트 또는 thumbnails\\ 폴더)")
    detail = folder / "detail_page.png"
    if not detail.exists():
        blockers.append("detail_page.png 누락")
    sections = sorted((folder / "sections").glob("*.png")) if (folder / "sections").exists() else []

    up = out / "upload"
    up.mkdir(exist_ok=True)
    files = {"thumbs": [], "detail": None, "sections": []}
    for i, p in enumerate(thumbs, 1):
        dst = up / f"thumb_{i}.png"
        shutil.copy2(p, dst)
        wh = png_size(dst)
        mb = dst.stat().st_size / 1e6
        files["thumbs"].append({"path": str(dst), "size": wh, "mb": round(mb, 2), "source": p.name})
        if i == 1 and (not wh or wh[0] != wh[1] or wh[0] < 500 or mb > 3):
            blockers.append(f"쿠팡 대표이미지 규격 위반(정사각형 500~5000px, 3MB 이하): {wh} {mb:.2f}MB")
        if wh and wh[0] != wh[1]:
            warnings.append(f"{p.name} 정사각형 아님 {wh}")
    if detail.exists():
        dst = up / "detail_page.png"
        shutil.copy2(detail, dst)
        mb = dst.stat().st_size / 1e6
        files["detail"] = {"path": str(dst), "size": png_size(dst), "mb": round(mb, 2)}
        if mb > 20:
            warnings.append(f"detail_page.png {mb:.1f}MB > 20MB: 네이버 에디터 업로드 실패 가능 → sections 순서 업로드로 대체")
    for i, p in enumerate(sections, 1):
        dst = up / f"section_{i:02d}.png"
        shutil.copy2(p, dst)
        files["sections"].append({"path": str(dst), "size": png_size(dst), "mb": round(dst.stat().st_size / 1e6, 2), "source": p.name})
    if not sections:
        warnings.append("sections 폴더가 없어 쿠팡 상세설명은 detail_page.png 1장으로 시도")

    cert_gate = certification_gate(raw_title, facts, src.get("options_text", ""))
    ad_gate = ad_start_gate((pricing.get("suggested") or {}), supply) if pricing.get("suggested") else None
    rocket = rocket_gate(supply)

    # 고시 기본값: 원상품 고시에 근거가 없으면 AGENTS.md 기본값을 쓰고 출처를 남긴다.
    NOTICE_PLACEHOLDERS = ("상품 상세페이지 참조", "상세페이지 참조", "상세 정보 참조", "상세정보 참조", "-", "미정", "확인 필요")

    def _notice_value(raw, default):
        val = (raw or "").strip()
        if val and val not in NOTICE_PLACEHOLDERS:
            return val, "원상품 고시"
        return default, "기본값(AGENTS.md)"

    notice_origin, notice_origin_src = _notice_value(facts.get("제조국(원산지)") or facts.get("제조국"), "중국")
    notice_maker, notice_maker_src = _notice_value(maker_of, "협력업체")
    as_phone = (PROFILE["seller"].get("asPhone") or "").strip()
    as_guide = (PROFILE["seller"].get("asGuide") or "").strip()
    notice_as = f"{as_guide} {as_phone}".strip() if as_phone else ""

    plan = {
        "createdAt": datetime.now().isoformat(timespec="seconds"),
        "productFolder": str(folder),
        "workDir": str(out),
        "source": {"url": url, "platform": kind, "productId": pid, "secondaryUrl": secondary,
                   "rawTitle": raw_title, "tailKeyword": tail_kw, "category": src.get("category") or meta.get("category") or "",
                   "facts": facts, "optionsText": src.get("options_text", ""), "optionRows": options,
                   "supply": supply, "imageOrigins": origins, "blocked": blocked,
                   "secondaryTitle": (src.get("secondary_source") or {}).get("title", "")},
        "brand": {"removedFromMarketing": brands, "ownKept": own,
                  "rule": "브랜드/판매자명은 상품명·태그·홍보문구에서 제거. 고시정보 제조자·수입자·제조국은 사실대로 유지"},
        "cleanedName": cleaned,
        "notice": {"품명": strip_option_values(facts.get("품명 및 모델명") or cleaned), "제조국": notice_origin,
                   "제조자/수입자": notice_maker, "인증": facts.get("인증/허가 사항") or "",
                   "A/S 책임자·전화": notice_as},
        "noticeSources": {"제조국": notice_origin_src, "제조자/수입자": notice_maker_src,
                          "A/S 책임자·전화": "seller_profile.json" if as_phone else ""},
        "sectionCopy": section_copy(manifest, result_md),
        "keywordSeeds": keyword_seeds(cleaned, tail_kw, section_copy(manifest, result_md), load_maker_keywords(folder),
                                      (src.get("secondary_source") or {}).get("title", "")),
        "pricing": pricing,
        "images": {
            "naver": {"representative": files["thumbs"][0]["path"] if files["thumbs"] else None,
                      "additional": [t["path"] for t in files["thumbs"][1:]],
                      "detailEditor": [files["detail"]["path"]] if files["detail"] else [s["path"] for s in files["sections"]]},
            "coupang": {"representative": files["thumbs"][0]["path"] if files["thumbs"] else None,
                        "additional": [t["path"] for t in files["thumbs"][1:]],
                        "detailContents": [s["path"] for s in files["sections"]] or ([files["detail"]["path"]] if files["detail"] else [])},
            "files": files,
        },
        "certGate": cert_gate,
        "adStart": ad_gate,
        "rocketGrowth": rocket,
        "naver": {"categoryPath": "", "categoryEvidence": {}, "f12Evidence": [], "keywordJudgements": [],
                  "productName": "", "tags": [],
                  "salePrice": (pricing.get("suggested") or {}).get("naverSalePrice"),
                  "salePriceSource": (("coupang-pricing(coupang_price.py, 네이버 수수료)"
                                       + (f" · {pricing['costEvidence']}" if pricing.get("costEvidence") else ""))
                                      if pricing.get("suggested") else None)},
        "coupang": {"categoryPath": "", "productName": "", "tags": [],
                    "salePrice": (pricing.get("suggested") or {}).get("coupangSalePrice"),
                    "originalPrice": (pricing.get("suggested") or {}).get("coupangOriginalPrice"),
                    "salePriceSource": (("coupang-pricing(coupang_price.py, 윙 수수료)"
                                        + (f" · {pricing['costEvidence']}" if pricing.get("costEvidence") else ""))
                                       if pricing.get("suggested") else None),
                    "deliveryMethod": PROFILE["coupang"]["deliveryMethodDomestic"] if supply == "domestic" else None},
        "blockers": blockers,
        "warnings": warnings,
        "needsUser": needs_user,
        "needsBrowser": needs_browser,
    }
    if PROFILE["seller"].get("asPhone") in (None, ""):
        plan["needsUser"].append("A/S 전화번호 (한 번 받으면 config/seller_profile.json 에 저장)")
    if cert_gate["verdict"] != "판매 가능":
        plan["blockers"].append(
            f"인증 게이트 {cert_gate['verdict']}: {', '.join(cert_gate['targets'])} — "
            f"{cert_gate['basis']}. 인증 근거 없이 제출하지 않는다(china-sourcing 3-6)")
    path = out / "registration_plan.json"
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"plan": str(path), "cleanedName": cleaned, "brandRemoved": brands, "supply": supply,
                      "sourceBlocked": blocked, "needsBrowser": needs_browser,
                      "certGate": cert_gate["verdict"], "adStart": (ad_gate or {}).get("verdict"),
                      "rocketGrowth": rocket["verdict"],
                      "blockers": plan["blockers"], "warnings": warnings, "needsUser": plan["needsUser"]}, ensure_ascii=False, indent=2))
    return 2 if plan["blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
