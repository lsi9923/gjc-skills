'use strict';
/**
 * naver_logic.cjs — 화면 없이 검증 가능한 순수 로직 (NAVER-PREP-2, 2026-10-30).
 * fill_naver.js(CJS)와 fill_naver_ego.mjs(createRequire)가 같이 쓴다.
 * 같은 규칙의 Python 쪽 사본: pipeline/adapters/register/naver_form.py (동치 테스트: test_register_naver_green.py).
 */

const flat = (t) => String(t == null ? '' : t).replace(/[\s:\uff1a]/g, '');

// N3: 태그 후보 순서 = spec.tags → spec.tagAlternates. 차량/컵홀더 정규식 대체 후보는 쓰지 않는다.
// rejected 는 이미 거부된 태그. limit 만큼만 돌려준다.
function pickTags(candidates, alternates, limit, rejected) {
  const rej = new Set((rejected || []).map(flat));
  const out = [];
  const seen = new Set();
  for (const tag of [...(candidates || []), ...(alternates || [])]) {
    const key = flat(tag);
    if (!key || seen.has(key) || rej.has(key)) continue;
    seen.add(key);
    out.push(tag);
    if (out.length >= limit) break;
  }
  return out;
}

// N2/N4: 고시 상품군은 prefer 순서대로만 고른다. 목록에 없으면 던진다(주방용품 같은 자동 기본값으로 떨어지지 않음).
function chooseNoticeGroup(options, prefer, forbid) {
  const bad = new Set((forbid || []).map(flat));
  const opts = (options || []).map((o) => (typeof o === 'string' ? o : o && o.text)).filter(Boolean);
  for (const want of prefer || []) {
    const w = flat(want);
    if (!w || bad.has(w)) continue;
    const hit = opts.find((o) => flat(o) === w) || opts.find((o) => flat(o).startsWith(w));
    if (hit && !bad.has(flat(hit))) return hit;
  }
  throw new Error('notice_group_not_available: prefer=' + JSON.stringify(prefer) + ' options=' + JSON.stringify(opts.slice(0, 40)));
}

// spec.naver.notice → 우선순위 목록. groupPrefer 가 있으면 그것, 없으면 [group].
function noticePrefer(noticeSpec) {
  if (!noticeSpec) return [];
  if (Array.isArray(noticeSpec.groupPrefer) && noticeSpec.groupPrefer.length) return noticeSpec.groupPrefer;
  return noticeSpec.group ? [noticeSpec.group] : [];
}

// N6: spec.kc / spec.naver.kc / certification.kcExemptionType 에서 KC 칸에 고를 문구를 정한다.
// SAFETY_STANDARD → '인증 없음' 아래의 '안전기준 준수'. OVERSEAS/NOT_REQUIRED 는 기존 동작 유지.
function kcTarget(spec) {
  const naver = (spec && spec.naver) || {};
  const kc = (spec && spec.kc) || naver.kc || (naver.certification && naver.certification.kc) || null;
  if (kc === 'SAFETY_STANDARD') return { kind: 'SAFETY_STANDARD', path: ['인증 없음', '안전기준 준수'], label: '안전기준 준수' };
  const t = naver.certification && naver.certification.kcExemptionType;
  if (t === 'OVERSEAS') return { kind: 'OVERSEAS', path: null, label: null };
  return { kind: kc || 'NONE', path: null, label: null };
}

// 주방용품 같은 잘못된 기본값이 selectize 에 이미 들어간 경우 감지(읽기 전용 판정).
function isForbiddenSelection(selectedText, forbid) {
  const s = flat(selectedText);
  return (forbid || []).some((f) => s && s.includes(flat(f)));
}

module.exports = { flat, pickTags, chooseNoticeGroup, noticePrefer, kcTarget, isForbiddenSelection };
