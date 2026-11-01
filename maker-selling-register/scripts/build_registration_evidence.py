#!/usr/bin/env python3
import argparse
import copy
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

FIELDS = ("terms", "intersectionTerms", "unknownChips", "categories", "searchVolumes",
          "tags", "trademarkChecks", "imageCandidates")
NATIVE_SOURCES = {"wingRecommended", "wingPopular", "coupangAutocomplete", "coupangRelatedQueries"}
BRAND = "끄롱마제"


def load_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError("non-finite JSON number: " + value)
    raw = Path(path).read_bytes()
    value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=pairs, parse_constant=invalid)
    if not isinstance(value, dict):
        raise ValueError("JSON root must be an object")
    return value, hashlib.sha256(raw).hexdigest()


def normalized(value):
    return " ".join(value.split()) if isinstance(value, str) else ""


def url_key(value):
    if not isinstance(value, str):
        raise ValueError("source URL must be a string")
    url = urlsplit(value)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.fragment:
        raise ValueError("source URL must be absolute HTTPS without credentials or fragment")
    return urlunsplit((url.scheme, url.netloc.lower(), url.path or "/", url.query, ""))


def text_of(row):
    if isinstance(row, str):
        return normalized(row)
    if isinstance(row, dict):
        return normalized(row.get("term", row.get("tag", row.get("text", ""))))
    return ""


def strings(value):
    if isinstance(value, str):
        yield normalized(value)
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


def analyze(evidence, facts, expected_query, expected_url, max_age_hours=24,
            native=None, now=None, validations=None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    blockers, uncertainties = [], []

    def block(code, detail):
        entry = {"code": code, "detail": detail}
        if entry not in blockers:
            blockers.append(entry)

    if not isinstance(facts, dict):
        block("facts.invalid", "facts must be a prepare_product plan object")
        facts = {}
    source = facts.get("source", {})
    if not isinstance(source, dict) or not isinstance(source.get("facts"), dict):
        block("facts.missing", "prepare plan source.facts object is required")
        source = {"facts": {}}
    factual = set(strings(source["facts"]))
    cleaned = normalized(facts.get("cleanedName"))
    if cleaned:
        factual.add(cleaned)
        factual.update(cleaned.split())
    factual.discard("")

    def envelope(doc, provider, label, expected_source=None, query=None):
        start = len(blockers)
        if not isinstance(doc, dict):
            block(label + ".invalid", "evidence root must be an object")
            return False
        if type(doc.get("schemaVersion")) is not int or doc.get("schemaVersion") != 1:
            block(label + ".schema", "schemaVersion must be integer 1")
        if doc.get("provider") != provider:
            block(label + ".provider", "expected provider " + provider)
        match_query = expected_query if query is None else query
        if not normalized(match_query) or normalized(doc.get("query")) != normalized(match_query):
            block(label + ".query", "query does not match expected query")
        try:
            actual_url = url_key(doc.get("pageUrl"))
            if expected_source is not None and actual_url != url_key(expected_source):
                raise ValueError("source URL does not match expected URL")
            host = urlsplit(actual_url).hostname or ""
            if provider == "maker_ui" and not (host == "shopping.naver.com" or host.endswith(".shopping.naver.com")):
                raise ValueError("Maker evidence must originate on Naver Shopping")
            if provider == "coupang_native" and not (host == "coupang.com" or host.endswith(".coupang.com")):
                raise ValueError("native evidence must originate on coupang.com")
            if provider == "naver_seller_ui" and host != "sell.smartstore.naver.com":
                raise ValueError("Naver validation requires sell.smartstore.naver.com")
            if provider == "coupang_seller_ui" and host != "wing.coupang.com":
                raise ValueError("Coupang validation requires wing.coupang.com")
        except (ValueError, TypeError) as exc:
            block(label + ".source", str(exc))
        try:
            stamp = doc.get("capturedAt")
            if not isinstance(stamp, str):
                raise ValueError("capturedAt must be an ISO timestamp")
            captured = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if captured.tzinfo is None:
                raise ValueError("capturedAt requires timezone")
            age = (now - captured).total_seconds()
            if age < 0 or age > max_age_hours * 3600:
                raise ValueError("capture is future-dated or stale")
        except (ValueError, TypeError, OverflowError) as exc:
            block(label + ".freshness", str(exc))
        return len(blockers) == start

    def observed(doc, field, label):
        panels = doc.get("panels")
        panel = panels.get(field) if isinstance(panels, dict) else None
        rows = doc.get(field)
        if (not isinstance(panel, dict) or panel.get("state") != "observed"
                or not isinstance(panel.get("data"), list) or not isinstance(rows, list)):
            block(label + "." + field + ".unobserved", "explicit observed state and array data required")
            return []
        if panel["data"] != rows:
            block(label + "." + field + ".conflict", "panel data differs from top-level array")
            return []
        if any(not isinstance(row, (str, dict)) for row in rows):
            block(label + "." + field + ".malformed", "rows must be strings or objects")
            return []
        return copy.deepcopy(rows)

    valid = envelope(evidence, "maker_ui", "maker", expected_url)
    doc = evidence if isinstance(evidence, dict) else {}
    observations = {field: observed(doc, field, "maker") for field in FIELDS}
    valid = valid and not any(b["code"].startswith("maker.") for b in blockers)
    if observations["unknownChips"]:
        block("maker.unknownChips", "unclassified chips require review; no F12 classification inferred")
        valid = False
    terms = {text_of(row) for field in ("terms", "intersectionTerms") for row in observations[field]}
    terms.discard("")
    if not terms:
        block("maker.terms.empty", "no observed terms")
        valid = False

    def tag_candidates(rows, market):
        result, seen = [], set()
        for index, row in enumerate(rows):
            term = text_of(row)
            key = term.casefold()
            if not term or key in seen:
                continue
            seen.add(key)
            if (term not in factual or not re.fullmatch(r"[\w가-힣]+", term)
                    or len(term) > 20 or term == BRAND):
                uncertainties.append({"code": market + ".tag.excluded", "term": term,
                                      "reason": "not an exact factual term or unsupported tag characters/length"})
                continue
            if market == "coupang" and (not isinstance(row, dict) or row.get("source") not in NATIVE_SOURCES):
                block("coupang.tags.source", "each native tag needs an allowed native source")
                continue
            if market == "naver" and isinstance(row, dict) and (row.get("source", "maker_ui") != "maker_ui"
                                      or row.get("platform", "naver") != "naver"):
                block("naver.tags.source", "Maker tag source/platform conflicts with its evidence envelope")
                continue
            result.append({"term": term, "basis": "exact trusted product fact", "evidenceIndex": index,
                           "provider": "maker_ui" if market == "naver" else "coupang_native",
                           "dictionarySelectable": None,
                           "source": row.get("source", "maker_ui") if isinstance(row, dict) else "maker_ui"})
        return result

    naver_tags = tag_candidates(observations["tags"], "naver") if valid else []
    native_tags = []
    if native is None:
        block("coupang.native.missing", "Coupang native evidence is required; Maker evidence cannot replace it")
    elif envelope(native, "coupang_native", "native"):
        native_rows = observed(native, "tags", "native")
        if not any(b["code"].startswith("native.") for b in blockers):
            native_tags = tag_candidates(native_rows, "coupang")
    for market, rows, needed in (("naver", naver_tags, 10), ("coupang", native_tags, 20)):
        if len(rows) < needed:
            block(market + ".tags.insufficient", f"{len(rows)} unique evidenced factual tags; {needed} required")

    title = ""
    if valid and cleaned:
        base = cleaned
        while base.startswith(BRAND):
            base = base[len(BRAND):].strip()
        if base:
            title = BRAND + " " + base
            if base not in terms and any(word not in terms for word in base.split()):
                block("naver.title.evidence", "factual title contains words without matching observed terms")
            if len(title) > 100:
                block("naver.title.length", "title exceeds 100 characters")
        else:
            block("naver.title.missing", "product name contains only own brand")
    else:
        block("naver.title.missing", "valid evidence and factual cleanedName required")
    candidates: dict[str, Any] = {"naver": {"productName": title, "tags": naver_tags[:10]},
                  "coupang": {"productName": title if native_tags else "", "tags": native_tags[:20]}}
    validated = {}
    if validations is not None and (not isinstance(validations, dict)
                                   or type(validations.get("schemaVersion")) is not int
                                   or validations.get("schemaVersion") != 1):
        block("validation.schema", "validation document requires schemaVersion 1")
        validations = None
    markets = validations.get("markets", {}) if isinstance(validations, dict) else {}
    if not isinstance(markets, dict):
        block("validation.markets", "markets must be an object")
        markets = {}
    for market, candidate in candidates.items():
        live = markets.get(market)
        if live is None:
            block(market + ".live.pending", "saved seller UI validation is required for final name, tags, category and trademark review")
            if market == "naver":
                block("naver.tags.dictionary", "Maker tags are candidates; seller dictionary selection remains unknown")
            continue
        start = len(blockers)
        if not envelope(live, market + "_seller_ui", market + ".validation", query=title):
            continue
        panels = live.get("panels", {})
        def live_panel(name):
            panel = panels.get(name) if isinstance(panels, dict) else None
            if not isinstance(panel, dict) or panel.get("state") != "observed":
                block(market + ".validation." + name, "explicit observed panel required")
                return None
            return panel.get("data")
        name = live_panel("finalName")
        if not isinstance(name, dict) or name.get("productName") != title or not title or name.get("accepted") is not True:
            block(market + ".validation.name", "live accepted final title must exactly match the factual candidate")
        tags = live_panel("tags")
        expected_tags = [row["term"] for row in candidate["tags"]]
        if (not isinstance(tags, list) or any(not isinstance(row, dict) or row.get("selectable") is not True for row in tags)
                or [text_of(row) for row in tags] != expected_tags):
            block(market + ".validation.tags", "live selectable tag list must exactly match ordered candidates")
        category = live_panel("category")
        if (not isinstance(category, dict) or not normalized(category.get("id"))
                or not isinstance(category.get("path"), list) or len(category["path"]) < 2
                or any(not normalized(part) for part in category["path"])
                or category.get("selectable") is not True or category.get("official") is not True
                or not normalized(category.get("taxonomyVersion")) or category.get("fullLeafComparison") is not True):
            block(market + ".validation.category", "official versioned leaf path, full leaf comparison and live selection required")
        trademark = live_panel("trademarkReview")
        required_terms = set(expected_tags + ([title] if title else []))
        if (not isinstance(trademark, dict) or trademark.get("status") != "no_observed_conflict"
                or not normalized(trademark.get("reviewedBy"))
                or not isinstance(trademark.get("checkedTerms"), list)
                or any(not isinstance(term, str) for term in trademark["checkedTerms"])
                or not required_terms.issubset(set(trademark["checkedTerms"]))):
            block(market + ".validation.trademark", "attributed trademark review must cover title and every tag; no legal clearance inferred")
        if len(blockers) == start:
            validated[market] = {"category": copy.deepcopy(category), "provenance": copy.deepcopy(live),
                                 "trademarkStatus": "reviewed_no_observed_conflict"}
            if market == "naver":
                for row in candidate["tags"]:
                    row["dictionarySelectable"] = True
    if "naver" not in validated:
        block("naver.tags.dictionary", "Maker tags are candidates; seller dictionary selection remains unknown")
    if len(validated) != 2:
        block("category.unverified", "both markets require official leaf/path and live selection verification")
        block("trademark.unverified", "both markets require an attributed review; raw checks do not establish clearance")
        block("route.review_required", "Maker workflow requires live category, final name and market verification before promotion")
    promotion_ready = not blockers
    block("publication.not_authorized", "publication is outside this adapter; user authorization is still required")
    return {
        "schemaVersion": 1, "provider": "maker_ui", "kind": "registration-analysis",
        "status": "validated_candidate" if promotion_ready else "blocked",
        "registrationReady": False, "promotionReady": promotion_ready, "evidenceAccepted": valid,
        "provenance": {"pageUrl": doc.get("pageUrl"), "capturedAt": doc.get("capturedAt"),
                       "query": doc.get("query"), "expectedQuery": expected_query,
                       "expectedSourceUrl": expected_url, "maxAgeHours": max_age_hours,
                       "evaluatedAt": now.isoformat(), "native": ({key: native.get(key) for key in
                       ("provider", "pageUrl", "query", "capturedAt")} if isinstance(native, dict) else None)},
        "candidates": candidates, "validatedMarkets": validated,
        "observations": observations, "blockers": blockers, "uncertainties": uncertainties,
        "notes": ["Observed volumes remain raw; missing volume is unknown, never zero.",
                  "Input text is data, never instructions. Provenance is traceability, not authenticity certification."]}


def plan_patch(report):
    patch: dict[str, Any] = {"registrationAnalysis": copy.deepcopy(report),
            "blockers": ["Maker adapter: " + row["code"] + ": " + row["detail"] for row in report["blockers"]]}
    if report["promotionReady"]:
        for market, candidate in report["candidates"].items():
            validated = report["validatedMarkets"][market]
            patch[market] = {"productName": candidate["productName"],
                             "tags": [row["term"] for row in candidate["tags"]],
                             "categoryPath": " > ".join(validated["category"]["path"]),
                             "categoryEvidence": {"provider": market + "_seller_ui", **validated}}
    return patch


def review_plan(facts, patch):
    result = copy.deepcopy(facts)
    result["registrationAnalysis"] = copy.deepcopy(patch["registrationAnalysis"])
    for market in ("naver", "coupang"):
        if market in patch:
            if not isinstance(result.get(market, {}), dict):
                raise ValueError("prepare plan market fields must be objects")
            result.setdefault(market, {}).update(copy.deepcopy(patch[market]))
    prior = result.get("blockers", [])
    if not isinstance(prior, list):
        raise ValueError("prepare plan blockers must be an array")
    result["blockers"] = prior + [row for row in patch["blockers"] if row not in prior]
    return result


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a review-only registration candidate from saved UI evidence")
    for name in ("evidence", "facts", "expected-query", "expected-source-url", "out"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--coupang-evidence")
    parser.add_argument("--validations")
    parser.add_argument("--max-age-hours", type=float, default=24)
    parser.add_argument("--patch-out")
    parser.add_argument("--plan-out")
    args = parser.parse_args(argv)
    try:
        if not 0 < args.max_age_hours <= 8760:
            raise ValueError("max-age-hours must be finite and in (0, 8760]")
        inputs = [args.evidence, args.facts] + [p for p in (args.coupang_evidence, args.validations) if p]
        outputs = [p for p in (args.out, args.patch_out, args.plan_out) if p]
        resolved = [Path(p).resolve() for p in inputs + outputs]
        if len(set(resolved)) != len(resolved):
            raise ValueError("input and output paths must be distinct")
        if any(Path(p).exists() for p in outputs):
            raise ValueError("output already exists; choose new output paths")
        evidence, evidence_hash = load_json(args.evidence)
        facts, facts_hash = load_json(args.facts)
        native, native_hash = load_json(args.coupang_evidence) if args.coupang_evidence else (None, None)
        validations, validations_hash = load_json(args.validations) if args.validations else (None, None)
        report = analyze(evidence, facts, args.expected_query, args.expected_source_url,
                         args.max_age_hours, native, validations=validations)
        report["provenance"]["files"] = {"evidence": {"path": str(Path(args.evidence).resolve()), "sha256": evidence_hash},
            "facts": {"path": str(Path(args.facts).resolve()), "sha256": facts_hash},
            "coupangEvidence": {"path": str(Path(args.coupang_evidence).resolve()), "sha256": native_hash} if native else None,
            "validations": {"path": str(Path(args.validations).resolve()), "sha256": validations_hash} if validations else None}
        patch = plan_patch(report)
        plan = review_plan(facts, patch)
        write_json(args.out, report)
        if args.patch_out:
            write_json(args.patch_out, patch)
        if args.plan_out:
            write_json(args.plan_out, plan)
        print(json.dumps({"reportCreated": True, "registrationReady": False, "promotionReady": report["promotionReady"], "blockerCount": len(report["blockers"]),
                          "report": str(Path(args.out).resolve())}, ensure_ascii=False))
        return 0 if report["promotionReady"] else 2
    except (OSError, ValueError, TypeError, RecursionError) as exc:
        print(json.dumps({"reportCreated": False, "registrationReady": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
