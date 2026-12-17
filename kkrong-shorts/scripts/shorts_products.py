"""쇼츠 재료 목록: 로컬 판매대에서 임시저장·승인까지 간 상품을 상품(후보)별로 모은다. 읽기만 한다.

출력 shorts-products.json:
  candidate, title(쿠팡/네이버 상품명), channels[{channel, state(승인·임시저장·등록), product_id, sale, list}],
  options[{이름, 판매가}], supplier_offer, detail_jobs[{job, state, folder, images[]}]
서버 판매대 목록은 omp(kk_listing_drafts)로 따로 받아 같은 모양으로 합친다(--server 파일).

  python shorts_products.py [--server server-drafts.json]
"""
import argparse
import json
import os
import sqlite3
from collections import defaultdict
from pathlib import Path

PIPE = Path(r"C:\Users\imda0\tmp\pipeline")
DB = PIPE / "hub" / "coupon-automation.sqlite"
JOBS = [Path(os.environ["LOCALAPPDATA"]) / "KkrongmajeAutomation" / "detail-jobs",
        Path(r"Z:\doritem\shared\server\detail")]  # 서버에서 만든 상세는 kk-zsync가 Z로 올린다
OUT = Path(__file__).with_name("shorts-products.json")
DONE = {"succeeded": "등록 완료", "approved": "승인"}


def detail_jobs():
    found = defaultdict(list)
    for state_file in (f for root in JOBS if root.is_dir() for f in root.glob("*/state.json")):
        try:
            s = json.loads(state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        cand = s.get("candidate")
        if not cand:
            continue
        for variant in ("A", "B"):
            folder = state_file.parent / variant
            images = sorted(p.name for p in folder.glob("*.png")) if folder.is_dir() else []
            if images:
                found[cand].append({"job": state_file.parent.name, "state": s.get("state"), "folder": str(folder),
                                    "images": images, "url": s.get("url")})
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", help="omp가 준 서버 초안 목록 JSON(선택)")
    a = ap.parse_args()
    db = sqlite3.connect(DB.resolve().as_uri() + "?mode=ro", uri=True)
    temp = {r[0]: (r[1], r[2]) for r in db.execute("SELECT draft_id, channel, state FROM seller_first_temp")}
    products = {}
    for did, cand, title, state, pid, payload in db.execute(
            "SELECT id, candidate_id, candidate_title, state, external_product_id, payload_json "
            "FROM coupang_listing_drafts ORDER BY updated_at DESC"):
        t_channel, t_state = temp.get(did, (None, None))
        if state not in DONE and t_state != "temp_saved":
            continue
        p = json.loads(payload or "{}")
        channel = p.get("channel") or t_channel or "coupang"
        item = products.setdefault(cand, {"candidate": cand, "title": {}, "channels": [], "options": [],
                                          "supplier_offer": p.get("supplierOfferId"), "source": "local"})
        item["title"].setdefault(channel, p.get("sellerProductName") or p.get("productName") or title)
        # 쇼츠 제목·해시태그·설명 재료: 판매대가 등록에 쓴 태그(네이버)·검색어(쿠팡)·상품정보고시 값.
        for word in list(p.get("tags") or []) + list(p.get("searchTerms") or []):
            if word not in item.setdefault("keywords", []):
                item["keywords"].append(word)
        for key, value in (p.get("notice") or {}).items():
            if any(k in key for k in ("재질", "소재", "크기", "치수", "적용", "구성", "색상", "모델")):
                item.setdefault("facts", {}).setdefault(key, value)
        price = p.get("price") or {}
        item["channels"].append({"channel": channel, "draft": did[:12],
                                 "state": "임시저장" if t_state == "temp_saved" else DONE.get(state, state),
                                 "product_id": pid, "sale": price.get("sale"), "list": price.get("list")})
        for o in p.get("options") or ():
            name = " ".join(str(o[k]) for k in ("color", "size", "qty") if o.get(k) not in (None, "", "Free"))
            entry = {"name": name, "sale": (o.get("price") or {}).get("sale")}
            if entry not in item["options"]:
                item["options"].append(entry)
    jobs = detail_jobs()
    for cand, item in products.items():
        item["detail_jobs"] = jobs.get(cand, [])
    if a.server:
        for row in json.loads(Path(a.server).read_text(encoding="utf-8")):
            products.setdefault(row["candidate"], {**row, "source": "server"})
    OUT.write_text(json.dumps(list(products.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    for item in products.values():
        title = item["title"].get("coupang") or item["title"].get("naver") or next(iter(item["title"].values()), "")
        chans = ", ".join(f"{c['channel']} {c['state']} {c['sale'] or ''}" for c in item["channels"])
        print(f"- {title} | {chans} | 이미지 작업 {len(item.get('detail_jobs', []))}개")
    print(f"{len(products)}종 → {OUT}")


if __name__ == "__main__":
    main()
