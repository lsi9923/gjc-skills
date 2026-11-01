/**
 * Ego-native Naver SmartStore filler (6th revision).
 *
 * The legacy fill_naver.js is left untouched. This module re-implements the
 * steps that need ego-specific behaviour:
 *   - category selection first, with categoryId readBack gate
 *   - blocking modal classification (previous draft / tag warning / unknown)
 *   - selectize UI handled through real page.evaluate because
 *     select[ng-model="vm.selectizeType"] is the hidden select that only
 *     carries the currently selected option, never the full list
 *   - per-tag try/catch so one missing dropdown cannot abort the loop
 *   - origin selectize with null guards
 *
 * Never clicks 저장하기 / 상품등록 / 임시저장. save is ignored (dry-run only).
 */

import { createRequire } from 'node:module';
// NAVER-PREP-2: 화면 없이 테스트되는 순수 로직(태그 후보·고시 상품군 우선순위·KC 문구)
const { pickTags, chooseNoticeGroup, noticePrefer, kcTarget, isForbiddenSelection } =
  createRequire(import.meta.url)('./naver_logic.cjs');

const sleep = ms => new Promise(r => setTimeout(r, ms));

async function poll(fn, ms = 8000) {
  const started = Date.now();
  while (Date.now() - started < ms) {
    const value = await fn().catch(() => null);
    if (value) return value;
    await sleep(200);
  }
  return null;
}

async function handleModal(page, log, { currentTag = null } = {}) {
  const found = await page.evaluate(() => {
    const modals = Array.from(document.querySelectorAll('.modal-content, .modal-dialog'));
    const blocking = modals.filter(m => {
      const rect = m.getBoundingClientRect();
      const style = getComputedStyle(m);
      return rect.width > 100 && rect.height > 100 && style.display !== 'none' && style.visibility !== 'hidden';
    });
    if (!blocking.length) return null;
    const modal = blocking[blocking.length - 1];
    const buttons = Array.from(modal.querySelectorAll('button, a, [role="button"]'))
      .map(b => ({ text: (b.innerText || '').trim() }))
      .filter(b => b.text);
    return { text: (modal.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 220), buttons };
  });
  if (!found) return { kind: 'none' };

  const text = found.text;
  let kind = 'unknown';
  if (/이전에\s*작성하던\s*내용/.test(text)) kind = 'previousDraft';
  else if (/(태그|검색어).*(사용할 수 없|사용할수 없|불가|제한|이미 사용|중복)/.test(text)) kind = 'tagWarning';

  log.push({ kind, text: text.slice(0, 130) });

  const pick = (patterns) => {
    for (const pattern of patterns) {
      const hit = found.buttons.find(b => pattern.test(b.text));
      if (hit) return hit.text;
    }
    return null;
  };
  const target = kind === 'previousDraft' ? pick([/^취소$/]) : pick([/^확인$/, /^닫기$/]);
  if (!target) return { kind, dismissed: false, text };

  await page.evaluate((label) => {
    const modals = Array.from(document.querySelectorAll('.modal-content, .modal-dialog'));
    const blocking = modals.filter(m => {
      const rect = m.getBoundingClientRect();
      const style = getComputedStyle(m);
      return rect.width > 100 && rect.height > 100 && style.display !== 'none' && style.visibility !== 'hidden';
    });
    const modal = blocking[blocking.length - 1];
    if (!modal) return;
    const button = Array.from(modal.querySelectorAll('button, a, [role="button"]'))
      .find(b => (b.innerText || '').trim() === label);
    if (button) button.click();
  }, target);
  await sleep(600);

  if (kind === 'tagWarning' && currentTag) {
    return { kind, dismissed: true, rejectedTag: currentTag, text };
  }
  return { kind, dismissed: true, text };
}

function makeGuard(page, log, stepName) {
  return async (context = {}) => {
    for (let attempt = 0; attempt < 10; attempt++) {
      const result = await handleModal(page, log, context);
      if (result.kind === 'none') return { ok: true };
      if (result.kind === 'previousDraft') continue;
      if (result.kind === 'tagWarning') return { ok: true, ...result };
      log.push({ kind: 'stopped', step: stepName, text: result.text });
      return { ok: false, ...result };
    }
    log.push({ kind: 'stopped', step: stepName, text: 'modal_limit_10' });
    return { ok: false, kind: 'unknown', text: 'modal_limit_10' };
  };
}

/**
 * Section opener: use existing controls first, otherwise scroll the header,
 * DOM-click it, wait 1s and re-check. Two attempts.
 */
async function openSection(page, title, controlSelector) {
  const section = page.locator('.form-section').filter({ hasText: title }).first();
  if (!(await section.count())) throw new Error(`section_missing:${title}`);
  const target = controlSelector ? section.locator(controlSelector).first() : null;
  const controls = section.locator('input, select, [role="combobox"], button');

  const isOpen = async () => {
    if (target) {
      if ((await target.count()) && (await target.isVisible().catch(() => false))) return true;
    }
    if ((await controls.count()) > 3) return true;
    return false;
  };

  if (await isOpen()) return section;

  const header = section.locator('.title-line').first();
  for (let attempt = 0; attempt < 2; attempt++) {
    await header.evaluate(el => el.scrollIntoView({ block: 'center', inline: 'center' })).catch(() => {});
    await sleep(250);
    try {
      await header.click();
    } catch {
      await header.evaluate(el => el.click()).catch(() => {});
    }
    await sleep(1000);
    if (await isOpen()) return section;
  }
  throw new Error(`section_controls_not_rendered:${title}`);
}

/**
 * Sections render their controls lazily. openSection() returns early when a
 * sibling control already exists in the collapsed markup, so a control that is
 * only created on expansion (e.g. the origin selectize) may still be missing.
 * This forces the header open until the exact control exists.
 */
async function ensureSectionControl(page, title, selector, attempts = 3) {
  const exists = () => page.evaluate((sel) => {
    const el = document.querySelector(sel);
    return !!(el && (el.offsetParent || el.getClientRects().length));
  }, selector).catch(() => false);

  if (await exists()) return true;

  const header = page.locator('.form-section').filter({ hasText: title }).first().locator('.title-line').first();
  for (let i = 0; i < attempts; i++) {
    await header.evaluate(el => el.scrollIntoView({ block: 'center', inline: 'center' })).catch(() => {});
    await sleep(250);
    try {
      await header.click();
    } catch {
      await header.evaluate(el => el.click()).catch(() => {});
    }
    await sleep(1200);
    if (await exists()) return true;
  }
  return false;
}

/**
 * Category gate: search first, fall back to step-by-step tree.
 * Must confirm categoryId === 50004108 before any later step.
 */
async function selectCategory(page, naverSpec) {
  const parts = naverSpec.categoryPath.split('>').map(s => s.trim());
  const leaf = parts[parts.length - 1];
  const expectedId = String(naverSpec.categoryId);

  const readCategoryId = () => page.evaluate(() => {
    const el = document.querySelector('input[ng-model="vm.category"]');
    return el ? String(el.value || '') : '';
  });

  if ((await readCategoryId()) === expectedId) {
    return { ok: true, categoryId: expectedId, mode: 'already' };
  }

  // 1) 카테고리명 검색
  await page.getByText('카테고리명 검색', { exact: true }).click().catch(() => {});
  const searchInput = page.locator('input[placeholder="카테고리명 입력"]').first();
  let matched = false;

  if (await searchInput.isVisible({ timeout: 3000 }).catch(() => false)) {
    await searchInput.click();
    await searchInput.fill('');
    await searchInput.fill(leaf);
    await page.keyboard.press('Enter');
    const options = page.locator('.selectize-dropdown-content .option');
    const texts = await poll(async () => {
      const values = await options.evaluateAll(items => items.map(i => (i.innerText || '').replace(/\s+/g, '').trim()));
      return values.length ? values : null;
    }, 8000);
    if (texts) {
      const wanted = parts.map(p => p.replace(/\s+/g, ''));
      const index = texts.findIndex(t => wanted.every(w => t.includes(w)));
      if (index >= 0) {
        await options.nth(index).click();
        await sleep(1800);
        matched = (await readCategoryId()) === expectedId;
      }
    }
  }

  // 2) 단계별 트리 폴백
  if (!matched) {
    await page.getByText('카테고리명 선택', { exact: true }).click().catch(() => {});
    for (const part of parts) {
      const item = page.getByRole('button', { name: part, exact: true }).last();
      const visible = await poll(() => item.isVisible().catch(() => false), 5000);
      if (!visible) return { ok: false, reason: `tree_step_not_found:${part}` };
      await item.click();
      await sleep(700);
    }
    await sleep(1500);
  }

  const finalId = await readCategoryId();
  if (finalId !== expectedId) {
    return { ok: false, reason: `category_id_mismatch_${finalId}`, categoryId: finalId };
  }
  return { ok: true, categoryId: finalId, mode: matched ? 'search' : 'tree' };
}

/**
 * selectize helper: the visible option list lives in the selectize widget,
 * never in the hidden <select>. All work goes through real page.evaluate.
 */
/**
 * Free-text selectize fields (브랜드/제조사) only commit when an option in
 * THEIR OWN dropdown is clicked. Typing alone leaves vm.searchKeyword bound and
 * the widget empty, so the click is mandatory.
 */
async function commitSelectizeText(page, placeholder, value) {
  const openState = await page.evaluate(({ ph, val }) => {
    const input = Array.from(document.querySelectorAll('input')).find(i => (i.getAttribute('placeholder') || '') === ph);
    if (!input) return { ok: false, reason: 'input_missing' };
    const ctrl = input.closest('.selectize-control');
    if (!ctrl) return { ok: false, reason: 'control_missing' };

    input.scrollIntoView({ block: 'center' });
    input.click();
    input.focus();
    const proto = Object.getPrototypeOf(input);
    const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
    setter.call(input, val);
    input.dispatchEvent(new Event('input', { bubbles: true }));
    return { ok: true };
  }, { ph: placeholder, val: value });

  if (!openState.ok) return openState;
  await sleep(4200);

  // 1) 원격 검색 결과 옵션 → 2) '직접입력: <값>' create 옵션 순으로 시도.
  const probe = await page.evaluate(({ ph, val }) => {
    const visible = el => !!(el.offsetParent || el.getClientRects().length);
    const input = Array.from(document.querySelectorAll('input')).find(i => (i.getAttribute('placeholder') || '') === ph);
    const ctrl = input && input.closest('.selectize-control');
    if (!ctrl) return { ok: false, reason: 'control_missing' };
    const dd = ctrl.querySelector('.selectize-dropdown');
    const flat = t => (t || '').replace(/\s+/g, '');
    const options = Array.from(ctrl.querySelectorAll('.selectize-dropdown .option'));
    const createEl = dd ? dd.querySelector('.create') : null;
    const exact = options.find(o => flat(o.innerText) === flat(val));
    const loose = options.find(o => flat(o.innerText).includes(flat(val)));
    return {
      ok: true,
      ddDisplay: dd ? getComputedStyle(dd).display : null,
      optionTexts: options.map(o => (o.innerText || '').replace(/\s+/g, ' ').trim()).slice(0, 20),
      createText: createEl ? (createEl.innerText || '').replace(/\s+/g, ' ').trim() : null,
      hasExact: !!exact,
      hasLoose: !!loose
    };
  }, { ph: placeholder, val: value });

  let picked = null;

  if (probe.hasExact || probe.hasLoose) {
    const r = await page.evaluate(({ ph, val }) => {
      const flat = t => (t || '').replace(/\s+/g, '');
      const input = Array.from(document.querySelectorAll('input')).find(i => (i.getAttribute('placeholder') || '') === ph);
      const ctrl = input && input.closest('.selectize-control');
      const options = Array.from(ctrl.querySelectorAll('.selectize-dropdown .option'));
      const hit = options.find(o => flat(o.innerText) === flat(val)) || options.find(o => flat(o.innerText).includes(flat(val)));
      if (!hit) return { ok: false, reason: 'option_gone' };
      hit.scrollIntoView({ block: 'center' });
      hit.click();
      return { ok: true, mode: 'option', text: (hit.innerText || '').replace(/\s+/g, ' ').trim() };
    }, { ph: placeholder, val: value });
    picked = r;
  } else if (probe.createText) {
    // '직접입력: <값>' — selectize는 mousedown을 preventDefault해야 blur로 닫히지 않는다.
    const r = await page.evaluate(({ ph, val }) => {
      const input = Array.from(document.querySelectorAll('input')).find(i => (i.getAttribute('placeholder') || '') === ph);
      const ctrl = input && input.closest('.selectize-control');
      const dd = ctrl ? ctrl.querySelector('.selectize-dropdown') : null;
      const createEl = dd ? dd.querySelector('.create') : null;
      if (!createEl) return { ok: false, reason: 'create_gone' };
      const opts = { bubbles: true, cancelable: true, view: window, button: 0 };
      createEl.scrollIntoView({ block: 'center' });
      createEl.dispatchEvent(new MouseEvent('mousedown', opts));
      createEl.dispatchEvent(new MouseEvent('mouseup', opts));
      createEl.dispatchEvent(new MouseEvent('click', opts));
      return { ok: true, mode: 'create', text: (createEl.innerText || '').replace(/\s+/g, ' ').trim() };
    }, { ph: placeholder, val: value });
    picked = r;
  } else {
    picked = { ok: false, reason: 'no_option', texts: probe.optionTexts, ddDisplay: probe.ddDisplay };
  }

  await sleep(1600);
  const back = await page.evaluate((ph) => {
    const input = Array.from(document.querySelectorAll('input')).find(i => (i.getAttribute('placeholder') || '') === ph);
    const ctrl = input && input.closest('.selectize-control');
    const wrap = ctrl && ctrl.parentElement;
    const orig = wrap ? wrap.querySelector('[selectize]') : null;
    const hidden = Array.from(document.querySelectorAll('input[type=hidden]'))
      .filter(h => /brandName|manufacturerName/.test(h.getAttribute('name') || ''));
    return {
      item: ctrl ? (ctrl.querySelector('.selectize-input .item')?.innerText || '').trim() : '',
      text: ctrl ? (ctrl.querySelector('.selectize-input')?.innerText || '').replace(/\s+/g, ' ').trim() : '',
      origValue: orig ? orig.value : '',
      items: orig && orig.selectize ? [...orig.selectize.items] : [],
      hidden: hidden.map(h => ({ name: (h.getAttribute('name') || '').split('.').pop(), value: h.value }))
    };
  }, placeholder);

  return { ok: true, picked, back, probe, committed: !!(back.item || back.origValue) };
}

/**
 * Tag chips live in one place on the form; the section wrappers differ between
 * collapsed states. Read them globally and strip the trailing "(12345)" count.
 */
function readTagChips(page) {
  return page.evaluate(() => {
    const nodes = Array.from(document.querySelectorAll(
      '.tag, .tag-chip, .tag-item, [ng-repeat*="sellerTag"], [ng-repeat*="tag"]'
    ));
    const seen = new Set();
    const out = [];
    for (const n of nodes) {
      const raw = (n.innerText || '').replace(/\s+/g, ' ').trim();
      if (!raw || raw.length > 40) continue;
      const name = raw
        .replace(/^#/, '')
        .replace(/\s*\([0-9]+\).*$/, '')
        .replace(/\s*[×✕]\s*$/, '')
        .trim();
      if (!name || seen.has(name)) continue;
      seen.add(name);
      out.push(name);
    }
    return out;
  }).catch(() => []);
}

function makeSelectize(page) {
  const open = (args) => page.evaluate(({ ngModel, sectionText, typeText }) => {
    const findControl = () => {
      if (ngModel) {
        const sel = document.querySelector('select[ng-model="' + ngModel + '"]');
        if (!sel) return { control: null, reason: 'select_missing' };
        if (sel.closest('.selectize-control')) return { control: sel.closest('.selectize-control') };
        const prev = sel.previousElementSibling;
        if (prev && prev.classList && prev.classList.contains('selectize-control')) return { control: prev };
        const next = sel.nextElementSibling;
        if (next && next.classList && next.classList.contains('selectize-control')) return { control: next };
        const parent = sel.parentElement;
        if (parent) {
          const found = parent.querySelector('.selectize-control');
          if (found) return { control: found };
        }
        return { control: null, reason: 'selectize_control_missing' };
      }
      const sections = Array.from(document.querySelectorAll('.form-section, .section, section'));
      const sec = sections.find(s => (s.innerText || '').includes(sectionText));
      if (!sec) return { control: null, reason: 'section_missing' };
      const control = sec.querySelector('.selectize-control');
      if (!control) return { control: null, reason: 'selectize_control_missing' };
      return { control };
    };

    const { control, reason } = findControl();
    if (!control) return { ok: false, reason };
    const input = control.querySelector('.selectize-input');
    if (!input) return { ok: false, reason: 'selectize_input_missing' };
    input.scrollIntoView({ block: 'center' });
    input.click();
    const textInput = input.querySelector('input');
    if (textInput) {
      textInput.focus();
      if (typeText) {
        const proto = Object.getPrototypeOf(textInput);
        const desc = Object.getOwnPropertyDescriptor(proto, 'value');
        const setter = desc && desc.set;
        if (setter) setter.call(textInput, typeText); else textInput.value = typeText;
        textInput.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }
    return { ok: true };
  }, args);

  const list = () => page.evaluate(() => {
    const visible = el => !!(el.offsetParent || el.getClientRects().length);
    return Array.from(document.querySelectorAll('.selectize-dropdown .option'))
      .filter(o => (o.innerText || '').trim())
      .map(o => ({ text: (o.innerText || '').trim(), visible: visible(o) }));
  });

  const click = (text) => page.evaluate((text) => {
    const visible = el => !!(el.offsetParent || el.getClientRects().length);
    const flat = t => (t || '').replace(/[\s:\uff1a]/g, '');
    const all = Array.from(document.querySelectorAll('.selectize-dropdown .option'))
      .filter(o => (o.innerText || '').trim());
    const exact = all.filter(o => flat(o.innerText) === flat(text));
    const loose = all.filter(o => flat(o.innerText).includes(flat(text)));
    const hit = exact.find(visible) || exact[0] || loose.find(visible) || loose[0];
    if (!hit) {
      return { ok: false, reason: 'option_not_found', available: all.map(o => (o.innerText || '').trim()).slice(0, 30) };
    }
    hit.scrollIntoView({ block: 'center' });
    hit.click();
    return { ok: true, text: (hit.innerText || '').trim() };
  }, text);

  const selected = (args) => page.evaluate(({ ngModel, sectionText }) => {
    const findControl = () => {
      if (ngModel) {
        const sel = document.querySelector('select[ng-model="' + ngModel + '"]');
        if (!sel) return { control: null };
        if (sel.closest('.selectize-control')) return { control: sel.closest('.selectize-control') };
        const prev = sel.previousElementSibling;
        if (prev && prev.classList && prev.classList.contains('selectize-control')) return { control: prev };
        const next = sel.nextElementSibling;
        if (next && next.classList && next.classList.contains('selectize-control')) return { control: next };
        const parent = sel.parentElement;
        if (parent) return { control: parent.querySelector('.selectize-control') };
        return { control: null };
      }
      const sections = Array.from(document.querySelectorAll('.form-section, .section, section'));
      const sec = sections.find(s => (s.innerText || '').includes(sectionText));
      return { control: sec ? sec.querySelector('.selectize-control') : null };
    };
    const { control } = findControl();
    if (!control) return { ok: false, reason: 'control_missing' };
    const items = Array.from(control.querySelectorAll('.selectize-input .item')).map(i => (i.innerText || '').trim());
    const input = control.querySelector('.selectize-input input');
    const box = control.querySelector('.selectize-input');
    return {
      ok: true,
      item: items[0] || '',
      items,
      inputValue: input ? input.value : '',
      text: box ? (box.innerText || '').replace(/\s+/g, ' ').trim() : ''
    };
  }, args);

  return { open, list, click, selected };
}

export async function fillNaverEgo({ page: rawPage, spec, makerTags = [], log }) {
  const adapterModule = await import('./ego_page_adapter.js');
  const factory = adapterModule.egoPageAdapter || adapterModule.default?.egoPageAdapter || adapterModule.default;
  const page = factory(rawPage);
  const selectize = makeSelectize(page);

  const naverSpec = spec.naver;
  const events = log || [];
  const result = {
    step: 'start',
    errors: [],
    filled: {},
    rejectedTags: [],
    tagDetails: [],
    warnings: [],
    modals: events,
    success: false
  };
  const guard = makeGuard(page, events, 'global');

  const initial = await guard();
  if (!initial.ok) {
    result.errors.push({ step: 'modal', error: initial.text });
    return result;
  }

  // ---------- 0. 카테고리 확정 (게이트) ----------
  try {
    const category = await selectCategory(page, naverSpec);
    if (!category.ok) {
      result.errors.push({ step: 'category', error: category.reason });
      result.step = 'category_gate_failed';
      return result;
    }
    result.filled.categoryId = category.categoryId;
    result.filled.categoryMode = category.mode;
    await sleep(2000);
  } catch (e) {
    result.errors.push({ step: 'category', error: String(e.message || e) });
    result.step = 'category_gate_failed';
    return result;
  }

  // ---------- 1. 판매가 / 할인 / 재고 ----------
  try {
    const priceSpec = naverSpec.singleProduct || (naverSpec.optionRows && naverSpec.optionRows[0]);
    if (priceSpec) {
      const listPrice = priceSpec.originalPrice != null ? priceSpec.originalPrice : priceSpec.salePrice;
      const priceInput = page.locator('input[name="product.salePrice"], input[name="salePrice"]').first();
      if (await priceInput.isVisible({ timeout: 3000 }).catch(() => false)) {
        await priceInput.fill(String(listPrice));
        const readBack = await priceInput.inputValue().catch(() => '');
        if (String(readBack).replace(/[^0-9]/g, '') !== String(listPrice)) {
          result.errors.push({ step: 'salePrice', error: `readback_mismatch_${readBack}` });
        } else {
          result.filled.originalPrice = listPrice;
        }
      } else {
        result.errors.push({ step: 'salePrice', error: 'input_not_found' });
      }

      const discount = priceSpec.discount || 0;
      if (discount > 0) {
        const radio = page.locator('input[name="sale2"][value="true"]').first();
        if (await radio.count()) {
          await radio.check();
          await sleep(600);
          if (!(await radio.isChecked().catch(() => false))) {
            result.errors.push({ step: 'discount', error: 'radio_not_checked' });
          }
        } else {
          result.errors.push({ step: 'discount', error: 'radio_not_found' });
        }

        const discountInput = page.locator('input[name="product.customerBenefit.immediateDiscountPolicy.discountMethod.value"], #prd_sale').first();
        if (await poll(() => discountInput.isVisible().catch(() => false), 8000)) {
          await discountInput.fill(String(discount));
          const amount = await discountInput.inputValue().catch(() => '');
          if (String(amount).replace(/[^0-9]/g, '') !== String(discount)) {
            result.errors.push({ step: 'discount', error: `amount_readback_${amount}` });
          } else {
            result.filled.discount = discount;
            result.filled.discountUnit = '원';
          }
        } else {
          result.errors.push({ step: 'discount', error: 'input_not_found' });
        }
      }
      result.filled.salePrice = listPrice - discount;

      const stockInput = page.locator('input[placeholder*="재고수량"], input[name="product.stockQuantity"], input[name="stockQuantity"]').first();
      if (await stockInput.isVisible({ timeout: 2000 }).catch(() => false)) {
        await stockInput.fill(String(priceSpec.stock));
        const stockBack = await stockInput.inputValue().catch(() => '');
        if (String(stockBack).replace(/[^0-9]/g, '') !== String(priceSpec.stock)) {
          result.errors.push({ step: 'stock', error: `readback_${stockBack}` });
        } else {
          result.filled.stock = priceSpec.stock;
        }
      } else {
        result.errors.push({ step: 'stock', error: 'input_not_found' });
      }
    }
  } catch (e) {
    result.errors.push({ step: 'price_stock', error: String(e.message || e) });
  }

  // ---------- 2. 고시 상품군: selectize UI에서 선택 ----------
  try {
    await openSection(page, '상품정보제공고시', '.selectize-control');
    // N2: 타이핑 하드코딩('자동차') 제거. 먼저 전체 목록을 열고, 비어 있으면 spec 우선순위 첫 항목으로만 필터한다.
    const prefer = noticePrefer(naverSpec.notice);
    let openResult = await selectize.open({ ngModel: 'vm.selectizeType' });
    if (!openResult || !openResult.ok) {
      result.errors.push({ step: 'notice', error: `selectize_open_failed_${openResult && openResult.reason}` });
    } else {
      let options = await poll(async () => {
        const rows = await selectize.list();
        return rows.length ? rows : null;
      }, 5000);
      if (!options && prefer.length) {
        openResult = await selectize.open({ ngModel: 'vm.selectizeType', typeText: prefer[0] });
        options = await poll(async () => {
          const rows = await selectize.list();
          return rows.length ? rows : null;
        }, 5000);
      }
      result.filled.noticeOptions = (options || []).map(o => o.text).slice(0, 40);

      // N4: 고시 상품군 우선순위(spec.notice.groupPrefer, 없으면 [group]). 목록에 없으면 기본값으로 떨어지지 않고 오류.
      let chosenGroup = null;
      try {
        chosenGroup = chooseNoticeGroup(options || [], prefer);
      } catch (e) {
        result.errors.push({ step: 'notice', error: String(e.message || e) });
      }
      result.filled.noticeGroupChosen = chosenGroup;
      const clickResult = chosenGroup ? await selectize.click(chosenGroup) : { ok: false, reason: 'no_allowed_group' };
      await sleep(1200);
      if (!clickResult || !clickResult.ok) {
        result.errors.push({
          step: 'notice',
          error: `notice_option_not_found_${clickResult && clickResult.reason}`,
          available: clickResult && clickResult.available
        });
      } else {
        const readBack = await selectize.selected({ ngModel: 'vm.selectizeType' });
        result.filled.noticeGroup = readBack && readBack.item;
        if (!readBack || !chosenGroup || !readBack.item.includes(chosenGroup) || isForbiddenSelection(readBack.item, ['주방용품'])) {
          result.errors.push({
            step: 'notice',
            error: 'notice_group_readback_mismatch',
            actual: readBack && readBack.item,
            clicked: clickResult.text
          });
        }
      }
    }
  } catch (e) {
    result.errors.push({ step: 'notice', error: String(e.message || e) });
  }

  // ---------- 3. 태그 (1개 단위 격리) ----------
  try {
    const tagSection = await openSection(page, '검색설정', 'input[placeholder*="태그"]');
    const tagInput = tagSection.locator('input[placeholder*="태그"]').first();
    const selected = [];
    const rejected = [];

    const readChips = () => readTagChips(page);

    // N3: 차량/컵 정규식 대체 후보 제거. spec.tags → spec.tagAlternates 순서만 쓴다(makerTags 는 근거 기록용).
    const candidates = pickTags(naverSpec.tags, naverSpec.tagAlternates || [], Number.MAX_SAFE_INTEGER);

    for (const tag of candidates) {
      if (selected.length >= naverSpec.tags.length) break;
      if (rejected.includes(tag)) continue;

      const detail = { tag, added: false, reason: null };
      try {
        const stepGuard = makeGuard(page, events, `tag:${tag}`);
        const pre = await stepGuard({ currentTag: tag });
        if (pre.rejectedTag) {
          detail.reason = 'rejected_before_input';
          rejected.push(tag);
          result.tagDetails.push(detail);
          continue;
        }
        if (!pre.ok) {
          detail.reason = `modal_stop_${pre.text}`;
          rejected.push(tag);
          result.tagDetails.push(detail);
          continue;
        }

        const before = await readChips();
        await tagInput.fill(tag);
        await tagInput.press('Enter');
        await sleep(500);

        const post = await stepGuard({ currentTag: tag });
        if (post.rejectedTag) {
          detail.reason = 'rejected_by_warning_modal';
          rejected.push(tag);
          result.tagDetails.push(detail);
          continue;
        }
        if (!post.ok) {
          detail.reason = `modal_stop_${post.text}`;
          rejected.push(tag);
          result.tagDetails.push(detail);
          continue;
        }

        const rows = tagSection.locator('.selectize-dropdown-content .option');
        const rowCount = await rows.count().catch(() => 0);
        if (rowCount > 0) {
          const directIndex = await rows.evaluateAll((options, value) => {
            const norm = t => (t || '').replace(/[\s:：]/g, '');
            const target = norm(value);
            return options.findIndex(o => {
              const text = norm(o.innerText);
              return text === target || text === `직접입력${target}`;
            });
          }, tag).catch(() => -1);
          if (directIndex >= 0) {
            await rows.nth(directIndex).click();
            await sleep(400);
          }
        }

        const after = await readChips();
        const added = after.some(t => t.replace(/\s/g, '') === tag.replace(/\s/g, '')) || after.length > before.length;
        if (added) {
          selected.push(tag);
          detail.added = true;
        } else {
          detail.reason = 'chip_not_added';
          rejected.push(tag);
        }
      } catch (e) {
        detail.reason = `error_${String(e.message || e).slice(0, 90)}`;
        if (!rejected.includes(tag)) rejected.push(tag);
      }
      result.tagDetails.push(detail);
    }

    // 화면에 실제로 남은 칩이 권위 값이다. 루프 중 판정은 중간 상태일 수 있다.
    const finalChips = (await readChips()).filter(c => c && !/^\d+$/.test(c));
    result.filled.tags = finalChips;
    result.filled.tagsAttempted = selected;
    result.rejectedTags = rejected;
    if (finalChips.length < naverSpec.tags.length) {
      result.errors.push({
        step: 'tags',
        error: `fewer_than_${naverSpec.tags.length}_tags`,
        actual: finalChips.length,
        chips: finalChips,
        rejectedTags: rejected
      });
    }
  } catch (e) {
    result.errors.push({ step: 'tags', error: String(e.message || e) });
  }

  // ---------- 4. 상품명 ----------
  try {
    const nameSection = await openSection(page, '상품명', 'input[name="product.name"], input[placeholder*="상품명"]');
    const nameInput = nameSection.locator('input[name="product.name"], input[name="name"], input[placeholder*="상품명"]').first();
    if (await nameInput.isVisible({ timeout: 2000 }).catch(() => false)) {
      await nameInput.fill(naverSpec.productName);
      const back = await nameInput.inputValue().catch(() => '');
      if (back !== naverSpec.productName) result.errors.push({ step: 'productName', error: `readback_${back}` });
      else result.filled.productName = naverSpec.productName;
    } else {
      result.errors.push({ step: 'productName', error: 'input_not_found' });
    }
  } catch (e) {
    result.errors.push({ step: 'productName', error: String(e.message || e) });
  }

  // ---------- 5. 브랜드 / 제조사 (지연 렌더 대응) ----------
  try {
    const brandValue = naverSpec.brand || '끄롱마제';
    const brandPh = '브랜드를 입력해주세요.';
    const brandShown = await ensureSectionControl(page, '상품 주요정보', `input[placeholder="${brandPh}"]`);
    if (!brandShown) {
      result.errors.push({ step: 'brand', error: 'brand_input_not_rendered' });
    } else {
      const brandResult = await commitSelectizeText(page, brandPh, brandValue);
      const brandItem = brandResult && brandResult.committed ? (brandResult.back.item || brandResult.back.origValue) : '';
      if (brandItem) {
        result.filled.brand = brandItem;
      } else {
        const brandUi = await page.evaluate(() => {
          const input = Array.from(document.querySelectorAll('input'))
            .find(i => (i.getAttribute('placeholder') || '') === '브랜드를 입력해주세요.');
          const group = input && (input.closest('.form-group') || input.parentElement.parentElement);
          const btn = group ? group.querySelector('a.btn, button.btn') : null;
          const ctrl = input && input.closest('.selectize-control');
          return {
            buttonText: btn ? (btn.innerText || '').trim() : null,
            chip: ctrl ? (ctrl.querySelector('.selectize-input .item')?.innerText || '').trim() : '',
            typed: input ? input.value : ''
          };
        });
        result.filled.brand = null;
        result.filled.brandState = brandUi.buttonText === '설정안함' ? 'unset(설정안함)' : (brandUi.chip || 'unset');
        result.warnings.push({
          step: 'brand',
          reason: 'brand_deferred_unset',
          detail: 'b_' + brandValue + '_not_committed',
          picked: brandResult && brandResult.picked,
          probe: brandResult && brandResult.probe,
          ui: brandUi
        });
      }
    }

    const mfgValue = naverSpec.manufacturer || '협력업체';
    const mfgPh = '제조사를 입력해주세요.';
    const mfgShown = await ensureSectionControl(page, '상품 주요정보', `input[placeholder="${mfgPh}"]`);
    if (!mfgShown) {
      result.warnings.push({ step: 'manufacturer', error: 'manufacturer_input_not_rendered' });
    } else {
      const mfgResult = await commitSelectizeText(page, mfgPh, mfgValue);
      const mfgItem = mfgResult && mfgResult.committed ? (mfgResult.back.item || mfgResult.back.origValue) : '';
      if (mfgItem) {
        result.filled.manufacturer = mfgItem;
      } else {
        // 이 화면의 create 콜백이 id:""를 넘겨 스크립트 커밋이 불가능하다.
        // 네이버 제조사는 필수가 아니므로 오류가 아닌 '사용자 확인 항목'으로 분류한다.
        result.warnings.push({
          step: 'manufacturer',
          error: 'manufacturer_needs_user_input',
          required: false,
          picked: mfgResult && mfgResult.picked,
          probe: mfgResult && mfgResult.probe,
          back: mfgResult && mfgResult.back
        });
      }
    }
  } catch (e) {
    result.errors.push({ step: 'mfg_brand', error: String(e.message || e) });
  }

  // ---------- 6. 원산지 (섹션 지연 렌더 대응) ----------
  try {
    const originVisible = await ensureSectionControl(
      page,
      '상품 주요정보',
      'select[ng-model="vm.viewData.originAreaInfo.originAreaExposureType"]'
    );
    if (!originVisible) {
      result.errors.push({ step: 'origin', error: 'origin_select_not_rendered_after_3_opens' });
      throw new Error('origin_section_not_expanded');
    }
    const levels = [
      ['vm.viewData.originAreaInfo.originAreaExposureType', '수입산'],
      ['vm.viewData.originAreaInfo.firstSubOriginAreaType', '아시아'],
      ['vm.viewData.originAreaInfo.secondSubOriginAreaType', '중국']
    ];
    const done = [];
    for (const [ngModel, value] of levels) {
      const current = await selectize.selected({ ngModel });
      if (!current || !current.ok) {
        result.errors.push({ step: 'origin', error: `control_missing_${value}` });
        break;
      }
      if (current.item && current.item.includes(value)) { done.push(value); continue; }

      const opened = await selectize.open({ ngModel });
      if (!opened || !opened.ok) {
        result.errors.push({ step: 'origin', error: `open_failed_${value}_${opened && opened.reason}` });
        break;
      }
      await sleep(500);
      const options = await poll(async () => {
        const rows = await selectize.list();
        return rows.length ? rows : null;
      }, 4000);
      if (!options) {
        result.errors.push({ step: 'origin', error: `no_options_${value}` });
        break;
      }
      const picked = await selectize.click(value);
      await sleep(700);
      const back = await selectize.selected({ ngModel });
      if (!picked || !picked.ok || !back || !back.item || !back.item.includes(value)) {
        result.errors.push({
          step: 'origin',
          error: `readback_mismatch_${value}`,
          picked: picked && picked.text,
          actual: back && back.item,
          available: (options || []).map(o => o.text).slice(0, 15)
        });
        break;
      }
      done.push(value);
    }
    if (done.length) result.filled.origin = done.join(' > ');
  } catch (e) {
    const msg = String(e.message || e);
    if (msg !== 'origin_section_not_expanded') {
      result.errors.push({ step: 'origin', error: msg });
    }
  }

  // ---------- 7. 배송 ----------
  try {
    await openSection(page, '배송', 'input[placeholder*="배송"]');
    result.filled.shippingSection = 'opened';
  } catch (e) {
    result.errors.push({ step: 'shipping', error: String(e.message || e) });
  }

  // ---------- 7b. KC 인증 (N6) — spec.kc === 'SAFETY_STANDARD' → '인증 없음 > 안전기준 준수' ----------
  // 화면 실측 전(TBD_SCREEN): 라벨/라디오 텍스트로 찾고, 못 찾으면 추측 클릭 없이 오류로 남긴다.
  try {
    const kc = kcTarget(spec);
    if (kc.kind === 'SAFETY_STANDARD') {
      const pickByText = (text) => page.evaluate((text) => {
        const flat = t => (t || '').replace(/[\s:\uff1a]/g, '');
        const visible = el => !!(el.offsetParent || el.getClientRects().length);
        const cands = Array.from(document.querySelectorAll('label, button, a, li, option, .selectize-dropdown .option, span'))
          .filter(el => visible(el) && flat(el.innerText) === flat(text));
        const hit = cands[0];
        if (!hit) {
          const all = Array.from(document.querySelectorAll('label, button, a, li, .selectize-dropdown .option'))
            .filter(el => visible(el) && flat(el.innerText).length < 40 && /인증|KC|안전/.test(el.innerText || ''))
            .map(el => (el.innerText || '').trim()).slice(0, 20);
          return { ok: false, available: all };
        }
        hit.scrollIntoView({ block: 'center' });
        hit.click();
        return { ok: true, text: (hit.innerText || '').trim() };
      }, text);
      let r = await pickByText(kc.path[1]);
      if (!r.ok) {
        const first = await pickByText(kc.path[0]);
        await sleep(500);
        r = first.ok ? await pickByText(kc.path[1]) : first;
      }
      await sleep(500);
      if (!r.ok) {
        result.errors.push({ step: 'kc', error: 'kc_option_not_found', want: kc.path.join(' > '), available: r.available });
      } else {
        result.filled.kc = kc.path.join(' > ');
      }
    }
  } catch (e) {
    result.errors.push({ step: 'kc', error: String(e.message || e) });
  }

  // ---------- 8. 감사 (읽기 전용) ----------
  try {
    result.audit = await page.evaluate(() => {
      const text = document.body ? document.body.innerText : '';
      const money = (sel) => {
        const el = document.querySelector(sel);
        return el ? (el.value || '').replace(/[^0-9]/g, '') : null;
      };
      const cat = document.querySelector('input[ng-model="vm.category"]');
      const name = document.querySelector('input[name="product.name"], input[name="name"]');
      return {
        categoryId: cat ? cat.value : null,
        salePrice: money('input[name="product.salePrice"], input[name="salePrice"]'),
        discount: money('input[name="product.customerBenefit.immediateDiscountPolicy.discountMethod.value"], #prd_sale'),
        stock: money('input[name="product.stockQuantity"], input[name="stockQuantity"]'),
        productName: name ? name.value : null,
        hasSubmitButton: /상품등록|저장하기/.test(text),
        originType: (() => {
          const s = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.originAreaExposureType"]');
          return s ? (s.options[s.selectedIndex]?.text || '').trim() : null;
        })(),
        originRegion: (() => {
          const s = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.firstSubOriginAreaType"]');
          return s ? (s.options[s.selectedIndex]?.text || '').trim() : null;
        })(),
        originCountry: (() => {
          const s = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.secondSubOriginAreaType"]');
          return s ? (s.options[s.selectedIndex]?.text || '').trim() : null;
        })(),
        noticeType: (() => {
          const s = document.querySelector('select[ng-model="vm.selectizeType"]');
          return s ? (s.options[s.selectedIndex]?.text || '').trim() : null;
        })(),
        manufacturer: (() => {
          const i = Array.from(document.querySelectorAll('input'))
            .find(x => (x.getAttribute('placeholder') || '') === '제조사를 입력해주세요.');
          const ctrl = i && i.closest('.selectize-control');
          return ctrl ? (ctrl.querySelector('.selectize-input .item')?.innerText || '').trim() : '';
        })()
      };
    });
  } catch (e) {
    result.errors.push({ step: 'audit', error: String(e.message || e) });
  }

  result.step = 'done';
  result.success = result.errors.length === 0;
  return result;
}

export async function openNaverForm(page) {
  await page.goto('https://sell.smartstore.naver.com/#/products/create', {
    waitUntil: 'commit',
    timeout: 60_000
  });
  return page;
}
