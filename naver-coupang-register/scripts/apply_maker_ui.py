# -*- coding: utf-8 -*-
"""maker_ui.json 을 registration_plan.json 의 네이버 필드에 연결한다.

- 상품명: '끄롱마제' + 원상품 사실 + Maker 키워드/태그 칩 (Maker JSON 에는 title 이 없다)
- 태그: Maker tags[].term 상위 10개
- 카테고리: Maker categories[0] 후보(path/id). 라이브 선택은 화면 단계에서 검증한다.
- 출처: naver.productNameSource / tagsSource = "maker_ui"
- 관련성: 상품 사실에 없는 소재·용도 단어가 든 태그는 지우지 않고 표시만 한다.

사용:
  python apply_maker_ui.py --plan "<workDir>\registration_plan.json" [--maker-ui "<maker_ui.json>"]
--maker-ui 를 주지 않으면 상품 폴더에서 maker_ui.json 을 자동으로 찾는다.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PREFIX = "끄롱마제"
NAME_MAX = 35          # SKILL.md: 100자 초과 BLOCK, 25~35자 참고
NAME_MIN = 25
TAG_TARGET = 10

# 소재·용도 단어가 상품 사실에 있는지 확인할 때 쓰는 동의어 묶음.
TAG_ATTRIBUTES = {
    "가죽": ("가죽", "pu", "인조가죽"),
    "스판": ("스판", "스판덱스"),
    "나일론": ("나일론",),
    "폴리": ("폴리", "폴리에스터"),
    "실리콘": ("실리콘",),
    "금속": ("금속", "도금", "스테인리스"),
    "원목": ("원목", "우드"),
    "유리": ("유리",),
    "세라믹": ("세라믹", "도자기"),
    "벨벳": ("벨벳",),
    "린넨": ("린넨",),
    "메모리폼": ("메모리폼",),
    "방수": ("방수",),
    "충전식": ("충전",),
    "무선": ("무선",),
    "접이식": ("접이",),
    "자석": ("자석",),
    "발열": ("발열", "가열"),
    "usb": ("usb",),
}

# 다른 제품·다른 고객층을 가리키는 단어. 삭제하지 않고 '관련성 확인 필요'로만 표시한다.
OFF_TOPIC_WORDS = ("남자", "여자", "남성", "여성", "아동", "유아", "키즈", "미용실", "전문가용", "업소용")
# 원본 사실로 확인되지 않으면 쓰면 안 되는 주장 표현. 삭제하지 않고 표시만 한다.
CLAIM_WORDS = ("안전", "인증", "특허", "친환경", "무독성", "살균", "항균", "1위", "최고", "최강")
# 상품의 다른 부위·다른 장착 방식을 가리키는 단어. 상품 사실에 없으면 표시만 한다.
PART_WORDS = ("발커버", "발받침", "발패드", "발", "받침", "양말", "소음", "송풍구", "핸들", "팔걸이", "컵걸이")
# '발' 이 다른 낱말의 일부로 들어간 경우(단발머리·발열 등)를 부위 단어로 오인하지 않는다.
PART_EXCEPTIONS = ("단발", "발열", "발송", "개발", "발색", "발매", "폭발", "발주", "발효")
# 상품 사실이 아니라 감성·홍보 표현인 단어. 태그 후보에서 뒤로 미루고 표시한다.
PROMO_WORDS = ("느낌", "분위기", "감성", "고급스러운", "가성비", "편리한", "세련된", "깔끔한",
               "모던", "북유럽", "인테리어", "선물", "신차", "귀여운", "기분", "멋스런")

OPTION_NOISE = re.compile(r"^\d+\s*(개|매|장|세트|입|p|pack)$", re.IGNORECASE)


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def find_maker_ui(plan):
    """상품 폴더 안에서 maker_ui.json 을 찾는다."""
    folder = Path(plan.get("productFolder") or "")
    work = Path(plan.get("workDir") or ".")
    candidates = [
        folder / "maker_ui.json",
        folder / "market" / "maker_ui.json",
        folder / "maker_ui" / "maker_ui.json",
        work / "maker_ui.json",
    ]
    candidates += sorted(folder.glob("**/maker_ui.json")) if folder.exists() else []
    for c in candidates:
        if c.is_file():
            return c
    return None


def fact_corpus(plan):
    parts = [plan.get("cleanedName") or "", (plan.get("source") or {}).get("rawTitle") or ""]
    for v in (plan.get("notice") or {}).values():
        if isinstance(v, str):
            parts.append(v)
    for s in plan.get("sectionCopy") or []:
        if isinstance(s, dict):
            for k in ("headline", "subcopy", "section_name"):
                if s.get(k):
                    parts.append(str(s[k]))
    return " ".join(parts)


def maker_terms(maker):
    out = []
    for t in maker.get("tags") or []:
        term = (t.get("term") if isinstance(t, dict) else t) or ""
        term = term.strip()
        if not term:
            continue
        usage = 0
        tip = (t.get("tooltip") or "") if isinstance(t, dict) else ""
        m = re.search(r"사용된\s*횟수:\s*(\d+)", tip)
        if m:
            usage = int(m.group(1))
        out.append({"term": term, "usage": usage})
    return out


def relevance_flags(terms, corpus):
    low_corpus = corpus.lower()
    flags = []
    for item in terms:
        term = item["term"]
        low = term.lower()
        hit = next((w for w in OFF_TOPIC_WORDS if w in term), None)
        if hit:
            flags.append({"term": term, "token": hit, "reason": "다른 제품·고객층 단어"})
            continue
        claim = next((w for w in CLAIM_WORDS if w in term), None)
        if claim:
            flags.append({"term": term, "token": claim, "reason": "원본 사실 미확인 주장 표현"})
            continue
        part = None if any(x in term for x in PART_EXCEPTIONS) else \
            next((w for w in PART_WORDS if w in term and w not in low_corpus), None)
        if part:
            flags.append({"term": term, "token": part, "reason": "상품에 없는 부위·장착 방식"})
            continue
        promo = next((w for w in PROMO_WORDS if w in term), None)
        if promo:
            flags.append({"term": term, "token": promo, "reason": "홍보성 표현"})
            continue
        for token, syns in TAG_ATTRIBUTES.items():
            if token in low:
                if not any(s in low_corpus for s in syns):
                    flags.append({"term": term, "token": token, "reason": "상품 사실에 없는 소재·용도"})
                break
    return flags


def clean_tokens(plan):
    """원상품명에서 상품명 후보 토큰을 만든다. Maker 근거로 확인되지 않는 선두 토큰(브랜드 추정)은 제외."""
    raw = (plan.get("cleanedName") or (plan.get("source") or {}).get("rawTitle") or "").split("|")[0]
    tokens = [t for t in re.split(r"\s+", raw) if t]
    removed = {(b or "").strip() for b in (plan.get("brand") or {}).get("removedFromMarketing") or []}
    tokens = [t for t in tokens if t not in removed]
    maker_evidence = (plan.get("_makerEvidenceText") or "").lower()
    out, seen = [], set()
    for i, t in enumerate(tokens):
        t = t.strip(",./-")
        if not t or OPTION_NOISE.match(t) or len(t) < 2:
            continue
        if i == 0 and t.lower() not in maker_evidence:
            continue  # 브랜드 추정 선두 토큰
        low = t.lower()
        if low in seen:
            continue
        if any(low in s or s in low for s in seen):
            continue
        seen.add(low)
        out.append(t)
    return out


def build_name(plan, maker):
    flagged_terms = {f["term"] for f in relevance_flags(maker_terms(maker), fact_corpus(plan))}
    chips = [t["term"] for t in sorted(maker_terms(maker), key=lambda x: -x["usage"])
             if t["term"] not in flagged_terms]
    name = PREFIX
    for tok in clean_tokens(plan):
        cand = f"{name} {tok}"
        if len(cand) <= NAME_MAX:
            name = cand
        if len(name) >= NAME_MIN:
            break
    for chip in chips:
        if len(name) >= NAME_MAX:
            break
        if chip in name or len(chip) < 3:
            continue
        cand = f"{name} {chip}"
        if len(cand) <= NAME_MAX:
            name = cand
    return name


def quantity_token(plan):
    """원상품 문구에서 확인되는 수량 표기만 뽑는다(예 2개). 없으면 빈 문자열."""
    src = plan.get("source") or {}
    for text in (src.get("rawTitle") or "", src.get("optionsText") or ""):
        m = re.search(r"(\d+)\s*(개|매|장|세트|입|p|pack)", text, re.IGNORECASE)
        if not m:
            continue
        unit = {"p": "개", "pack": "개", "입": "개"}.get(m.group(2).lower(), m.group(2))
        if m.group(1) == "1":
            continue
        return f"{m.group(1)}{unit}"
    return ""


def build_coupang_name(plan, maker, naver_name, corpus):
    """쿠팡 상품명: 끄롱마제 + 서브 키워드 + 메인 키워드 + 실제 수량(coupang-listing-seo 1·2·11).
    네이버와 같은 문자열을 쓰지 않는다(규칙 11). 괄호 없이 브랜드를 맨 앞에 둔다(D12)."""
    flagged = {f["term"] for f in relevance_flags(maker_terms(maker), corpus)}
    chips = [t["term"] for t in sorted(maker_terms(maker), key=lambda x: -x["usage"])
             if t["term"] not in flagged and len(t["term"]) >= 3]
    toks = clean_tokens(plan)
    main = toks[0] if toks else ""
    name = PREFIX
    for tok in [t for t in toks[1:] if t != main]:   # 서브 키워드(사실 토큰)
        cand = f"{name} {tok}"
        if len(cand) <= NAME_MAX:
            name = cand
    if main:                                          # 메인 키워드
        cand = f"{name} {main}"
        if len(cand) <= NAME_MAX:
            name = cand
    for chip in chips:                                # 서브 키워드 보강
        if len(name) >= NAME_MIN:
            break
        cand = f"{name} {chip}"
        if chip in name or len(cand) > NAME_MAX:
            continue
        name = cand
    qty = quantity_token(plan)                        # 실제 수량(아라비아 숫자)
    if qty:
        cand = f"{name} {qty}"
        if len(cand) <= NAME_MAX:
            name = cand
    if name == naver_name:
        extra = next((c for c in chips if c not in name), "")
        if extra and len(f"{name} {extra}") <= NAME_MAX:
            name = f"{name} {extra}"
    return name


def pick_search_terms(plan, maker, flags, cap=20):
    """Wing 추천 검색어 대용: Maker 칩 + 확인된 상품 사실 단어. 20개는 상한이며 채우는 것이 목표가 아니다."""
    flagged = {f["term"] for f in flags}
    terms, seen = [], set()
    for t in sorted(maker_terms(maker), key=lambda x: -x["usage"]):
        term = t["term"]
        if term in flagged or term in seen or len(term) < 2:
            continue
        seen.add(term)
        terms.append({"term": term, "source": "maker_ui"})
        if len(terms) >= cap:
            return terms
    if len(terms) >= 8:      # Maker 후보가 충분하면 사실 단어로 개수를 채우지 않는다
        return terms
    for tok in clean_tokens(plan):
        if tok in seen or len(tok) < 2:
            continue
        seen.add(tok)
        terms.append({"term": tok, "source": "상품 사실"})
        if len(terms) >= cap:
            break
    return terms


def pick_tags(terms, flags, facts_text):
    flagged = {f["term"] for f in flags}
    fact_words = [w for w in re.split(r"\s+", facts_text) if len(w) >= 2]
    def score(item):
        boost = 1 if any(w and w in item["term"] for w in fact_words) else 0
        return (0 if item["term"] in flagged else 1, boost, item["usage"])
    ranked = sorted(terms, key=score, reverse=True)
    picked, seen = [], set()
    for item in ranked:
        t = item["term"]
        if t in seen:
            continue
        seen.add(t)
        picked.append(t)
        if len(picked) >= TAG_TARGET:
            break
    return picked


def validity(maker):
    issues = [i.get("code") for i in maker.get("issues") or [] if isinstance(i, dict)]
    warnings = []
    if maker.get("schemaVersion") != 1:
        warnings.append(f"schemaVersion={maker.get('schemaVersion')} (기대 1)")
    if maker.get("access") == "blocked":
        warnings.append("access=blocked — Maker 근거 무효")
    for code in issues:
        if code in ("query_missing_or_conflicting", "evidence_not_ready"):
            warnings.append(f"issues={code}")
    return issues, warnings


def apply(plan_path, maker_path=None):
    plan = load_json(plan_path)
    maker_file = Path(maker_path) if maker_path else find_maker_ui(plan)
    if not maker_file or not Path(maker_file).is_file():
        print(json.dumps({"error": "maker_ui.json 을 찾지 못했습니다",
                          "hint": "상품 폴더에 maker_ui.json 을 저장하거나 --maker-ui 로 경로를 준다",
                          "productFolder": plan.get("productFolder")}, ensure_ascii=False))
        return 2
    maker = load_json(maker_file)
    issues, warnings = validity(maker)

    categories = maker.get("categories") or []
    cat = categories[0] if categories and isinstance(categories[0], dict) else {}
    corpus = fact_corpus(plan)
    terms = maker_terms(maker)
    plan["_makerEvidenceText"] = " ".join(
        [maker.get("query") or "", cat.get("path") or ""] + [t["term"] for t in terms])
    name = build_name(plan, maker)
    plan.pop("_makerEvidenceText", None)

    flags = relevance_flags(terms, corpus)
    tags = pick_tags(terms, flags, corpus)

    nv = plan.setdefault("naver", {})
    nv["productName"] = name
    nv["tags"] = tags
    if cat:
        nv["categoryPath"] = f"{cat.get('path', '')} ({cat.get('id', '')}) — Maker 1순위 후보, live 미검증"
        nv["categoryId"] = cat.get("id")
    nv["productNameSource"] = "maker_ui"
    nv["tagsSource"] = "maker_ui"
    nv["categoryEvidence"] = {
        "method": "maker_ui_category_card",
        "makerUiPath": str(maker_file),
        "makerQuery": maker.get("query"),
        "makerCapturedAt": maker.get("capturedAt"),
        "candidates": [{"id": c.get("id"), "path": c.get("path")} for c in categories[:3] if isinstance(c, dict)],
        "liveSelected": {"ok": False, "reason": "화면 단계에서 확인 필요"},
        "titleChips": [t for t in tags if t in name],
        "tagCount": len(tags),
    }
    nv["makerUi"] = {"path": str(maker_file), "query": maker.get("query"),
                     "capturedAt": maker.get("capturedAt"), "issues": issues,
                     "warnings": warnings, "usable": not any("무효" in w for w in warnings)}
    nv["tagRelevance"] = flags

    # 쿠팡: 상품명·검색어를 별도 규칙으로 채운다. 카테고리는 Wing 라이브 선택 전이라 비워 둔다.
    cp_name = build_coupang_name(plan, maker, name, corpus)
    cp_terms = pick_search_terms(plan, maker, flags)
    cp = plan.setdefault("coupang", {})
    cp["productName"] = cp_name
    cp["tags"] = [t["term"] for t in cp_terms]
    cp["searchTerms"] = cp_terms
    cp["productNameSource"] = "coupang-listing-seo"
    cp["tagsSource"] = "coupang-listing-seo"
    cp["categoryPath"] = "Wing 라이브 확인 필요"
    cp["categoryEvidence"] = {
        "method": "wing_live_required",
        "note": "Wing 카테고리 선택 화면에서 검색·선택 후 확정",
        "liveSelected": {"ok": False, "reason": "화면 단계에서 확인 필요"},
    }
    cp["titleNote"] = ("끄롱마제 접두·괄호 없음, 네이버 상품명과 다른 문자열(coupang-listing-seo 1·11). "
                       "실제 글자 제한은 Wing 입력 화면 검증을 따른다")

    Path(plan_path).write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "plan": str(plan_path),
        "makerUi": str(maker_file),
        "productName": name,
        "nameLength": len(name),
        "tags": tags,
        "tagCount": len(tags),
        "categoryPath": nv.get("categoryPath"),
        "coupangProductName": cp_name,
        "coupangNameLength": len(cp_name),
        "coupangSearchTermCount": len(cp_terms),
        "coupangCategory": cp["categoryPath"],
        "relevanceFlags": flags,
        "warnings": warnings,
    }, ensure_ascii=False, indent=2))
    return 0


def main():
    ap = argparse.ArgumentParser(description="maker_ui.json → registration_plan.json 네이버 필드 연결")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--maker-ui", default=None, help="maker_ui.json 경로(생략 시 상품 폴더에서 자동 탐색)")
    a = ap.parse_args()
    return apply(a.plan, a.maker_ui)


if __name__ == "__main__":
    sys.exit(main())
