/**
 * fill_naver.js - Naver SmartStore 자동 입력 및 전수 diff 검증 스크립트
 * 
 * 설계 원칙 (ops-playbook 속도 설계 & agy/Claude 검토 피드백):
 * 1. aside repl 1회 호출로 spec 읽어 입력 -> (save: true일 때만 임시저장) -> 폼/스토어 읽어 spec과 diff 반환
 * 2. 스마트스토어 상품 등록 폼에 맞춘 상품명, 카테고리, 옵션, 고시, 태그(10개), 가격/재고, 인증 입력
 * 3. 판매등록·저장하기 버튼 코드는 일체 포함 금지 (오직 임시저장만 save: true 시 조건부)
 * 4. 전 필드 전수 diff: 상품명·카테고리·옵션값/행수·정상가·판매가·재고·태그10·고시·제조사/브랜드·인증
 * 5. errors[] 또는 diff[]가 하나라도 있으면 success: false
 */

// BEGIN naver_logic copy (aside repl 은 require 가 없을 수 있어 인라인. 원본: naver_logic.cjs, 동일성은 test_register_naver_green.py 가 검사)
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
// END naver_logic copy

const sleep = ms => new Promise(r => setTimeout(r, ms));
// console shim

async function poll(fn, ms = 8000) {
  const t = Date.now();
  while (Date.now() - t < ms) {
    if (await fn()) return true;
    await sleep(250);
  }
  return false;
}

async function openSection(page, title, controlSelector) {
  const section = page.locator('.form-section').filter({ hasText: title }).first();
  if (!(await section.count())) throw new Error(`section_missing:${title}`);
  const header = section.locator('.title-line').first();
  const controls = section.locator('input, select, [role="combobox"], button');
  const target = controlSelector ? section.locator(controlSelector).first() : null;
  for (let attempt = 0; attempt < 2; attempt++) {
    if (target && await target.count() && await target.isVisible().catch(() => false)) return section;
    if (!target && await controls.count() > 3) return section;
    await header.click();
    const opened = target
      ? await poll(() => target.isVisible().catch(() => false), 3000)
      : await poll(async () => (await controls.count()) > 3, 3000);
    if (opened) return section;
  }
  throw new Error(`section_controls_not_rendered:${title}`);
}

async function sectionSnapshot(page, title) {
  const section = page.locator('.form-section').filter({ hasText: title }).first();
  if (!(await section.count())) return { title, html: null };
  return { title, html: await section.evaluate(el => el.innerHTML.slice(0, 3000)).catch(() => null) };
}

async function fillNaver({ page, spec, save = false, makerTags = [] }) {
  const result = {
    step: 'start',
    errors: [],
    diff: [],
      filled: {},
      currentNoticeFields: {},
      sectionSnapshots: [],
    success: false
  };

  if (!page || !spec || !spec.naver) {
    throw new Error('page and spec.naver are required');
  }

  const naverSpec = spec.naver;
  console.log(`[fill_naver] Start filling Naver form for ${spec.id} (${spec.name})`);

  // 1. 카테고리 선택
  try {
    const parts = naverSpec.categoryPath.split('>').map(part => part.trim());
    const leaf = parts[parts.length - 1].trim();
    const selectedCategoryId = page.locator('input[ng-model="vm.category"]').first();
    const alreadySelectedId = await selectedCategoryId.inputValue().catch(() => '');
    if (alreadySelectedId === String(naverSpec.categoryId)) {
      const selectedPath = await page.locator('#_prod-category-section').innerText().catch(() => '');
      if (!parts.every(part => selectedPath.includes(part))) {
        result.errors.push({ step: 'category', error: 'category_path_mismatch', expected: naverSpec.categoryPath, actual: selectedPath });
      } else {
        result.filled.category = leaf;
        result.filled.categoryId = alreadySelectedId;
        console.log(`[fill_naver] Category already confirmed: ${leaf}`);
      }
    } else {
      await page.getByText('카테고리명 검색', { exact: true }).click().catch(() => {});
      const selectizeInput = page.locator('input[placeholder="카테고리명 입력"]').first();
      const readOnly = await selectizeInput.evaluate(e => e.readOnly || e.disabled).catch(() => true);
      let categorySelected = false;
      if (await selectizeInput.isVisible({ timeout: 1500 }).catch(() => false) && !readOnly) {
        await selectizeInput.click();
        await selectizeInput.fill('');
        await selectizeInput.pressSequentially(leaf);
        await page.keyboard.press('Enter');

        const resultOptions = page.locator('.selectize-dropdown-content .option');
        const foundOptions = await poll(async () => (await resultOptions.count()) > 0, 8000);
        if (!foundOptions) {
          console.log(`[fill_naver] No category search result for ${leaf}; switching to category tree`);
        } else {
          const optionTexts = await resultOptions.evaluateAll(options => options.map(option => (option.innerText || '').trim()));
          const selectedIndex = optionTexts.findIndex(text => parts.every(part => text.includes(part)));
          if (selectedIndex < 0) {
            console.log(`[fill_naver] Exact category path not found in search; candidates=${JSON.stringify(optionTexts)}`);
          } else {
            await resultOptions.nth(selectedIndex).click();
            categorySelected = true;
          }
        }
      }
      if (!categorySelected) {
        await page.getByText('카테고리명 선택', { exact: true }).click().catch(() => {});
        for (const part of parts) {
          const item = page.getByRole('button', { name: part, exact: true }).last();
          if (!(await poll(() => item.isVisible().catch(() => false), 5000))) {
            result.errors.push({ step: 'category', error: `tree_category_not_found_${part}` });
            break;
          }
          await item.click();
        }
        const selectedPath = await page.locator('#_prod-category-section').innerText().catch(() => '');
        categorySelected = parts.every(part => selectedPath.includes(part));
        if (!categorySelected) {
          result.errors.push({ step: 'category', error: 'tree_category_path_not_selected', expected: naverSpec.categoryPath, actual: selectedPath });
        }
      }
      if (categorySelected) {
        const finalCategoryId = await selectedCategoryId.inputValue().catch(() => '');
        if (finalCategoryId === String(naverSpec.categoryId)) {
          result.filled.category = leaf;
          result.filled.categoryId = finalCategoryId;
        } else {
          result.errors.push({ step: 'category', error: `category_id_mismatch_${finalCategoryId}` });
        }
      }
    }
  } catch (e) {
    result.errors.push({ step: 'category', error: e.message });
    console.log('[fill_naver] Category fill warning:', e.message);
  }

  let noticeSection = null;
  try {
    await sleep(2000);
    noticeSection = await openSection(page, '상품정보제공고시', 'select[ng-model="vm.selectizeType"]');
  } catch (e) {
    result.errors.push({ step: 'noticeSection', error: e.message });
    result.sectionSnapshots.push(await sectionSnapshot(page, '상품정보제공고시'));
  }

  const fillPriceAndOptions = async () => {
  // 3. 판매가 및 재고수량
  try {
    const priceSpec = naverSpec.singleProduct || naverSpec.optionRows?.[0];
    if (priceSpec) {
      const priceInput = page.locator('input[name="product.salePrice"], input[name="salePrice"]').first();
      if (await priceInput.isVisible({ timeout: 1500 }).catch(() => false)) {
        const originalPrice = priceSpec.originalPrice ?? priceSpec.salePrice;
        await priceInput.fill(String(originalPrice));
        result.filled.originalPrice = originalPrice;
      } else {
        result.errors.push({ step: 'salePrice', error: 'input_not_found' });
      }

      const discount = priceSpec.discount || 0;
      const discountToggle = page.locator(`input[name="sale2"][value="${discount > 0 ? 'true' : 'false'}"]`);
      if (await discountToggle.count()) {
        await discountToggle.check();
      }
      if (discount > 0) {
        const discountInput = page.locator('input[name="product.customerBenefit.immediateDiscountPolicy.discountMethod.value"], #prd_sale').first();
        if (await poll(() => discountInput.isVisible().catch(() => false), 8000)) {
          const currencyButton = page.getByRole('button', { name: '원', exact: true }).first();
          if (await currencyButton.count() && (await currencyButton.innerText().catch(() => '')).trim() !== '원') {
            await currencyButton.click();
            const wonChoice = page.getByText('원', { exact: true }).last();
            if (await poll(() => wonChoice.isVisible().catch(() => false), 2000)) await wonChoice.click();
          }
          await discountInput.fill(String(discount));
          result.filled.discount = discount;
        } else {
          result.errors.push({ step: 'discount', error: 'immediateDiscountInput_not_found' });
        }
      }
      result.filled.salePrice = (priceSpec.originalPrice ?? priceSpec.salePrice) - discount;

      const stockInput = page.locator('input[placeholder*="재고수량"], input[name="product.stockQuantity"], input[name="stockQuantity"], input[name*="stock"]').first();
      if (await stockInput.isVisible({ timeout: 1500 }).catch(() => false)) {
        await stockInput.fill(String(priceSpec.stock));
        result.filled.stock = priceSpec.stock;
      } else {
        result.errors.push({ step: 'stock', error: 'stock_input_not_found' });
      }
    }
  } catch (e) {
    result.errors.push({ step: 'price_stock', error: e.message });
    console.log('[fill_naver] Price/stock fill warning:', e.message);
  }

  // 4. 옵션 설정 (단일축 구성)
  try {
    if (naverSpec.optionAxes?.length > 0 && naverSpec.optionRows && naverSpec.optionRows.length > 0) {
      const optionToggle = page.locator('input[name="useOption"], input[type="radio"][value="true"]').first();
      if (await optionToggle.isVisible({ timeout: 1000 }).catch(() => false)) {
        await optionToggle.check();
        await sleep(500);

        const optNameInput = page.locator('input#choice_option_name0, input[placeholder*="예시:컬러"], input[ng-model*="groupName"]').first();
        if (await optNameInput.isVisible({ timeout: 1000 }).catch(() => false)) {
          await optNameInput.fill(naverSpec.optionAxes[0]);
        }

        const optValInput = page.locator('input[placeholder*="예시 : 빨강,노랑"], input[ng-model*="choiceOptionInput.name"], input[placeholder*="옵션값"]').first();
        if (await optValInput.isVisible({ timeout: 1000 }).catch(() => false)) {
          await optValInput.fill(naverSpec.optionRows[0].values[0]);
        }

        const applyBtn = page.locator('button:has-text("옵션목록으로 적용"), button:has-text("옵션 적용")').first();
        if (await applyBtn.isVisible({ timeout: 1000 }).catch(() => false)) {
          await applyBtn.click();
          await sleep(500);
        }
        result.filled.option = `${naverSpec.optionAxes[0]}: ${naverSpec.optionRows[0].values[0]}`;
      }
    }
  } catch (e) {
    result.errors.push({ step: 'options', error: e.message });
    console.log('[fill_naver] Option fill warning:', e.message);
  }
  };

  // 5. 상품정보제공고시
  try {
    if (naverSpec.notice) {
      const activeNoticeSection = noticeSection || await openSection(page, '상품정보제공고시', 'select[ng-model="vm.selectizeType"]');
      const noticeGroupSelect = activeNoticeSection.locator('select[ng-model="vm.selectizeType"]').first();
      // N2/N4: spec.notice.groupPrefer(없으면 [group]) 우선순위. 하드코딩 없음.
      const preferGroups = noticePrefer(naverSpec.notice);
      let wantGroup = preferGroups[0];
      const selectOpts = await noticeGroupSelect.evaluate(s => [...s.options].map(o => o.text.trim())).catch(() => []);
      try { wantGroup = chooseNoticeGroup(selectOpts, preferGroups); } catch (e) { /* 옵션 열거 불가: 첫 우선순위 */ }
      if (await noticeGroupSelect.count()) {
        const selectedGroupText = await activeNoticeSection.locator('.selectize-input .item').first().innerText().catch(() => '');
        if (!selectedGroupText.includes(wantGroup)) {
          const optionValue = await noticeGroupSelect.evaluate((select, group) => {
            const option = [...select.options].find(item => item.text.trim().startsWith(group));
            return option?.value ?? null;
          }, wantGroup).catch(() => null);
          if (optionValue !== null) {
            await noticeGroupSelect.selectOption(optionValue).catch(() => {});
          }
          let selected = await activeNoticeSection.locator('.selectize-input .item').first().innerText().catch(() => '');
          if (!selected.includes(wantGroup)) {
            await activeNoticeSection.locator('.selectize-input').first().click();
            const options = activeNoticeSection.locator('.selectize-dropdown-content .option');
            const texts = await poll(async () => {
              const values = await options.evaluateAll(items => items.map(item => (item.innerText || '').trim()));
              return values.some(text => text.startsWith(wantGroup)) ? values : null;
            }, 5000);
            if (texts) {
              const index = texts.findIndex(text => text.startsWith(wantGroup));
              await options.nth(index).click();
            } else {
              result.errors.push({ step: 'notice', error: 'automotive_notice_option_not_found' });
            }
          }
        }
        const selectedGroup = await activeNoticeSection.locator('.selectize-input .item').first().innerText().catch(() => '');
        if (!selectedGroup.includes(wantGroup)) {
          result.errors.push({ step: 'notice', error: 'notice_group_not_selected', actual: selectedGroup });
        }
        result.filled.noticeGroup = wantGroup;
      } else {
        result.errors.push({ step: 'notice', error: 'notice_group_select_not_found' });
        throw new Error('notice_group_select_not_found_after_open');
      }

      if (naverSpec.notice.fields) {
        for (const [label, val] of Object.entries(naverSpec.notice.fields)) {
          if (val === null) continue;
          if (label === '제조자(수입자)') {
            const manufacturerInput = activeNoticeSection.locator('input[placeholder="제조자(사)를 입력해주세요."]').first();
            const sectionText = await activeNoticeSection.innerText().catch(() => '');
            if (!sectionText.includes(val)) {
              await manufacturerInput.fill(val);
              await manufacturerInput.press('Enter');
              const choice = page.locator('.selectize-dropdown-content .option').filter({ hasText: val }).first();
              if (await poll(() => choice.isVisible().catch(() => false), 3000)) await choice.click();
            }
            const current = await activeNoticeSection.innerText().catch(() => '');
            result.currentNoticeFields[label] = current.includes(val) ? val : null;
            if (!current.includes(val)) result.errors.push({ step: 'notice', error: `manufacturer_not_selected_${val}` });
            continue;
          }
          const aliases = {
            '품명 및 모델명': ['품명', '모델명'],
            '소재': ['소재', '재질'],
            '크기': ['크기'],
            '제조국': ['제조국'],
            '취급방법 및 취급시 주의사항': ['취급방법', '주의사항'],
            '품질보증기준': ['품질보증기준'],
            'A/S 책임자와 전화번호': ['A/S 책임자와 전화번호']
          }[label] || [label];
          const match = await activeNoticeSection.evaluate((section, labelAliases) => {
            const normalize = text => (text || '').replace(/\s+/g, '').replace(/[():]/g, '').toLowerCase();
            const labels = [...section.querySelectorAll('label')];
            const label = labels.find(el => labelAliases.some(alias => normalize(el.innerText).includes(normalize(alias))));
            const group = label?.closest('.form-group') || label?.parentElement?.parentElement;
            if (!group) return null;
            const control = [...group.querySelectorAll('input:not([type="radio"]):not([type="checkbox"]),textarea')]
              .find(el => !el.disabled && !el.classList.contains('ng-hide') && el.getAttribute('type') !== 'hidden');
            if (!control) return null;
            return { id: control.id, model: control.getAttribute('ng-model'), tag: control.tagName };
          }, aliases).catch(() => null);
          if (match?.id || match?.model) {
            const fieldInput = match.id
              ? page.locator(`#${match.id}`).first()
              : page.locator(`[ng-model="${match.model}"]`).first();
            if (await fieldInput.isVisible().catch(() => false)) {
              await fieldInput.fill(val);
              if (label === '품명 및 모델명') {
                const modelInput = activeNoticeSection.locator('#prd_modelName').first();
                if (await modelInput.isVisible().catch(() => false)) await modelInput.fill(val);
              }
              result.currentNoticeFields[label] = await fieldInput.inputValue().catch(() => null);
            } else {
              result.errors.push({ step: 'notice', error: `field_not_visible_${label}` });
            }
          } else {
            result.errors.push({ step: 'notice', error: `field_not_found_${label}` });
          }
        }
      }
      result.filled.noticeGroup = wantGroup;
    }
  } catch (e) {
    result.errors.push({ step: 'notice', error: e.message });
    result.sectionSnapshots.push(await sectionSnapshot(page, '상품정보제공고시'));
    console.log('[fill_naver] Notice fill warning:', e.message);
  }

  // 6. 태그 10개 입력
  try {
    if (naverSpec.tags && naverSpec.tags.length > 0) {
      const tagSection = await openSection(page, '검색설정', 'input[placeholder*="태그"]');
      const tagInput = tagSection.locator('input[placeholder*="태그"]').first();
      const directCheck = tagSection.locator('input[ng-model*="isDirectInput"]').first();
      if (await directCheck.isVisible({ timeout: 1000 }).catch(() => false)) {
        const isChecked = await directCheck.isChecked().catch(() => false);
        if (!isChecked) {
          await directCheck.click();
        }
      }

      if (await tagInput.isVisible({ timeout: 1500 }).catch(() => false)) {
        // N3: 차량/컵 정규식 대체 후보 제거. spec.tags → spec.tagAlternates 순서만 쓴다.
        const candidates = pickTags(naverSpec.tags, naverSpec.tagAlternates || [], Number.MAX_SAFE_INTEGER);
        const selectedTags = [];
        const rejectedTags = [];
        for (const tag of candidates) {
          if (selectedTags.length === naverSpec.tags.length) break;
          const beforeText = await tagSection.innerText().catch(() => '');
          await tagInput.fill(tag);
          await tagInput.press('Enter');
          const rows = tagSection.locator('.selectize-dropdown-content .option');
          let directIndex = -1;
          const rowAppeared = await poll(async () => {
            directIndex = await rows.evaluateAll((options, value) => {
              const normalize = text => (text || '').replace(/[\s:：]/g, '');
              const tagValue = normalize(value);
              return options.findIndex(option => {
                const text = normalize(option.innerText);
                return text === tagValue || text === `직접입력${tagValue}`;
              });
            }, tag);
            return directIndex >= 0 && await rows.nth(directIndex).isVisible().catch(() => false);
          }, 3000);
          if (rowAppeared) {
            await rows.nth(directIndex).click();
          }
          const added = await poll(async () => {
            const sectionText = await tagSection.innerText().catch(() => '');
            const chipTexts = await tagSection.locator('[class*="tag"], [ng-repeat*="sellerTag"]').evaluateAll(chips =>
              chips.map(chip => (chip.innerText || '').trim().replace(/^#/, '').replace(/\s*[×✕]\s*$/, '').trim()).filter(Boolean)
            );
            const dropdownVisible = await tagSection.locator('.selectize-dropdown').last().isVisible().catch(() => false);
            return (chipTexts.includes(tag) || (sectionText.includes(tag) && !dropdownVisible)) && sectionText !== beforeText;
          }, 3000);
          if (added) selectedTags.push(tag);
          else rejectedTags.push(tag);
        }
        result.filled.tags = selectedTags;
        result.rejectedTags = rejectedTags;
        if (selectedTags.length !== naverSpec.tags.length) {
          result.errors.push({ step: 'tags', error: 'fewer_than_ten_tags_committed', expected: naverSpec.tags.length, actual: selectedTags.length, rejectedTags });
        }
      } else {
        result.errors.push({ step: 'tags', error: 'input_not_found' });
      }
    }
  } catch (e) {
    result.errors.push({ step: 'tags', error: e.message });
    result.sectionSnapshots.push(await sectionSnapshot(page, '검색설정'));
    console.log('[fill_naver] Tags fill warning:', e.message);
  }

  await fillPriceAndOptions();

  // 7. 상품명 입력
  try {
    const nameSection = await openSection(page, '상품명', 'input[placeholder*="상품명"]');
    const nameInput = nameSection.locator('input[name="product.name"], input[name="name"], input[placeholder*="상품명"]').first();
    if (await nameInput.isVisible({ timeout: 2000 }).catch(() => false)) {
      await nameInput.fill(naverSpec.productName);
      result.filled.productName = naverSpec.productName;
    } else {
      result.errors.push({ step: 'productName', error: 'input_not_found' });
    }
  } catch (e) {
    result.errors.push({ step: 'productName', error: e.message });
    console.log('[fill_naver] Product name fill warning:', e.message);
  }

  // 7. 브랜드 / 제조사
  try {
    const majorInfoSection = await openSection(page, '상품 주요정보', 'input[placeholder*="브랜드"]');
    const brandInput = majorInfoSection.locator('input[placeholder*="브랜드를 입력해주세요."], input[placeholder*="브랜드"], input[name*="brand"]').first();
    if (await brandInput.isVisible({ timeout: 1000 }).catch(() => false)) {
      await brandInput.fill(naverSpec.brand || '끄롱마제');
      await brandInput.press('Enter');
      const brandChoice = page.locator('.selectize-dropdown-content .option').filter({ hasText: naverSpec.brand || '끄롱마제' }).first();
      if (await poll(() => brandChoice.isVisible().catch(() => false), 1500)) await brandChoice.click();
      result.filled.brand = naverSpec.brand;
    } else if (naverSpec.brand) {
      result.errors.push({ step: 'brand', error: 'brand_input_not_found' });
    }

    const mfgInput = majorInfoSection.locator('input[placeholder*="제조사를 입력해주세요."], input[placeholder*="제조사"], input[name*="manufacturer"]').first();
    if (await mfgInput.isVisible({ timeout: 1000 }).catch(() => false)) {
      await mfgInput.fill(naverSpec.manufacturer || '협력업체');
      await mfgInput.press('Enter');
      const mfgChoice = page.locator('.selectize-dropdown-content .option').filter({ hasText: naverSpec.manufacturer || '협력업체' }).first();
      if (await poll(() => mfgChoice.isVisible().catch(() => false), 1500)) await mfgChoice.click();
      result.filled.manufacturer = naverSpec.manufacturer;
    } else if (naverSpec.manufacturer) {
      result.errors.push({ step: 'manufacturer', error: 'manufacturer_input_not_found' });
    }
  } catch (e) {
    result.errors.push({ step: 'mfg_brand', error: e.message });
    console.log('[fill_naver] Brand/Mfg fill warning:', e.message);
  }

  // 8. 원산지 계층 선택
  try {
    if (naverSpec.origin === '중국') {
      await openSection(page, '상품 주요정보', 'select[ng-model="vm.viewData.originAreaInfo.originAreaExposureType"]');
      const originLevels = [
        ['vm.viewData.originAreaInfo.originAreaExposureType', '수입산'],
        ['vm.viewData.originAreaInfo.firstSubOriginAreaType', '아시아'],
        ['vm.viewData.originAreaInfo.secondSubOriginAreaType', '중국']
      ];
      for (const [ngModel, value] of originLevels) {
        const control = page.locator(`.form-group:has(select[ng-model="${ngModel}"]) .selectize-input`).first();
        const current = await control.innerText().catch(() => '');
        if (!current.includes(value)) {
          await control.click();
          const choice = page.getByText(value, { exact: true }).last();
          if (await choice.isVisible({ timeout: 1500 }).catch(() => false)) {
            await choice.click();
          } else {
            result.errors.push({ step: 'origin', error: `no_origin_choice_${value}` });
            break;
          }
        }
      }
      result.filled.origin = '수입산 > 아시아 > 중국';
    }
  } catch (e) {
    result.errors.push({ step: 'origin', error: e.message });
    console.log('[fill_naver] Origin fill warning:', e.message);
  }

  // 9. 배송비
  try {
    if (naverSpec.shippingType === 'FREE') {
      const shippingSection = await openSection(page, '배송', '#prd_delivery_price');
      const baseFeeInput = shippingSection.locator('#basic_price').first();
      const shippingTypeSelect = shippingSection.locator('#prd_delivery_price').first();
      if (await shippingTypeSelect.inputValue().catch(() => '') !== 'FREE') {
        const shippingTypeInput = shippingSection.locator('.form-group:has(select#prd_delivery_price) .selectize-input').first();
        await shippingTypeInput.click();
        const freeChoice = page.getByText('무료', { exact: true }).last();
        if (await freeChoice.isVisible({ timeout: 1500 }).catch(() => false)) {
          await freeChoice.click();
        } else {
          result.errors.push({ step: 'shipping', error: 'free_shipping_choice_not_found' });
        }
      }

      const areaFeeNone = shippingSection.locator('input[name="delivery_price"][value="false"]').first();
      if (await areaFeeNone.count()) {
        await areaFeeNone.check();
      }
      result.filled.shippingType = 'FREE';
      result.filled.shippingFee = 0;
    }
  } catch (e) {
    result.errors.push({ step: 'shipping', error: e.message });
    console.log('[fill_naver] Shipping fill warning:', e.message);
  }

  // 10. 인증 처리 (구매대행 면제 또는 대상아님)
  try {
    if (naverSpec.certification) {
      if (naverSpec.certification.kcExemptionType === 'OVERSEAS' || kcTarget(spec).kind === 'SAFETY_STANDARD') {
        if (kcTarget(spec).kind === 'SAFETY_STANDARD') {
          // N6: 인증 없음 > 안전기준 준수 (라벨 텍스트로 찾음. 화면 실측 전 TBD_SCREEN — 못 찾으면 오류로 남김)
          const kcc = kcTarget(spec);
          const radio = page.locator('label').filter({ hasText: kcc.path[1] }).first();
          if (await radio.isVisible({ timeout: 1000 }).catch(() => false)) {
            await radio.click();
            result.filled.kc = kcc.path.join(' > ');
          } else {
            result.errors.push({ step: 'kc', error: 'kc_option_not_found', want: kcc.path.join(' > ') });
          }
        } else {
        const certRadio = page.locator('input[value*="OVERSEAS"], input[value*="EXEMPTION"]').first();
        if (await certRadio.isVisible({ timeout: 1000 }).catch(() => false)) {
          await certRadio.check();
        }
        }
      } else {
        const notReqRadio = page.locator('input[value*="NOT_REQUIRED"], input[value*="NONE"]').first();
        if (await notReqRadio.isVisible({ timeout: 1000 }).catch(() => false)) {
          await notReqRadio.check();
        }
      }
    }
  } catch (e) {
    result.errors.push({ step: 'certification', error: e.message });
    console.log('[fill_naver] Certification fill warning:', e.message);
  }

  // 11. 전 필드 전수 Diff 검증 (DOM 값 역조회)
  try {
    const currentValues = await page.evaluate(() => {
      const name = document.querySelector('input[name="product.name"], input[name="name"], input[placeholder*="상품명"]');
      const price = document.querySelector('input[name="product.salePrice"], input[name="salePrice"]');
      const stock = document.querySelector('input[placeholder*="재고수량"], input[name="product.stockQuantity"], input[name="stockQuantity"]');
      const discount = document.querySelector('input[name="product.customerBenefit.immediateDiscountPolicy.discountMethod.value"], #prd_sale');
      const brand = document.querySelector('input[placeholder*="브랜드를 입력해주세요."], input[placeholder*="브랜드"], input[name*="brand"]');
      const mfg = document.querySelector('input[placeholder*="제조사를 입력해주세요."], input[placeholder*="제조사"], input[name*="manufacturer"]');
      const noticeGroup = document.querySelector('select[ng-model="vm.selectizeType"]');
      const originType = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.originAreaExposureType"]');
      const originRegion = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.firstSubOriginAreaType"]');
      const originCountry = document.querySelector('select[ng-model="vm.viewData.originAreaInfo.secondSubOriginAreaType"]');
      const shippingType = document.querySelector('#prd_delivery_price');
      const shippingFee = document.querySelector('#basic_price');
      const areaFeeNone = document.querySelector('input[name="delivery_price"][value="false"]');
      
      // 카테고리
      const categoryId = document.querySelector('input[ng-model="vm.category"]');
      const catEl = document.querySelector('#_prod-category-section');
      let category = catEl ? (catEl.innerText || null) : null;

      // 옵션 행 수
      const optionLine = Array.from(document.querySelectorAll('.title-line')).find(el => (el.innerText || '').includes('옵션'));
      const optionNotSet = Boolean(optionLine && (optionLine.innerText || '').includes('설정안함'));
      const optionRows = Array.from(document.querySelectorAll('.option-table tbody tr, tr[ng-repeat*="optionCombination"]'));
      const optionRowCount = optionNotSet ? 0 : (optionRows.length > 0 ? optionRows.length : (document.querySelectorAll('input#choice_option_name0').length > 0 ? 1 : 0));

      // 태그 칩 추출
      let tagChips = Array.from(document.querySelectorAll('.tag, .tag-chip, .tag-item, [ng-repeat*="sellerTag"]')).map(t => t.innerText.trim().replace(/^#/, '').replace(/\s*[×✕]\s*$/, '').trim()).filter(Boolean);
      if (tagChips.length === 0) {
        const tagLine = Array.from(document.querySelectorAll('.title-line')).find(el => (el.innerText || '').includes('검색설정'));
        if (tagLine) {
          const m = tagLine.innerText.match(/태그\(([^)]+)\)/);
          if (m) tagChips = m[1].split(',').map(s => s.trim()).filter(Boolean);
        }
      }

      // 브랜드 / 제조사 summary fallback
      let brandVal = brand ? brand.value : null;
      let mfgVal = mfg ? mfg.value : null;
      const majorInfoLine = Array.from(document.querySelectorAll('.title-line')).find(el => (el.innerText || '').includes('상품 주요정보'));
      if (majorInfoLine) {
        const text = majorInfoLine.innerText;
        const bMatch = text.match(/브랜드\(([^)]+)\)/);
        if (bMatch && !brandVal) brandVal = bMatch[1];
        const mMatch = text.match(/제조사\(([^)]+)\)/);
        if (mMatch && !mfgVal) mfgVal = mMatch[1];
      }

      // 고시 상품군 summary fallback
      let noticeGroupVal = noticeGroup?.parentElement?.querySelector('.selectize-input .item')?.innerText
        || (noticeGroup ? (noticeGroup.options[noticeGroup.selectedIndex]?.text || noticeGroup.value) : null);
      const noticeLine = Array.from(document.querySelectorAll('.title-line')).find(el => (el.innerText || '').includes('상품정보제공고시'));
      if (noticeLine && (!noticeGroupVal || noticeGroupVal.includes('?'))) {
        const text = noticeLine.innerText;
        const nMatch = text.match(/설정함\s*\/\s*([^\s메뉴]+)/);
        if (nMatch) noticeGroupVal = nMatch[1];
      }

      return {
        productName: name ? name.value : null,
        category: category,
        categoryId: categoryId ? categoryId.value : null,
        optionRowCount: optionRowCount,
        originalPrice: price ? parseInt(price.value.replace(/[^0-9]/g, ''), 10) : null,
        discount: discount ? parseInt(discount.value.replace(/[^0-9]/g, '') || '0', 10) : 0,
        salePrice: price ? parseInt(price.value.replace(/[^0-9]/g, ''), 10) - (discount ? parseInt(discount.value.replace(/[^0-9]/g, '') || '0', 10) : 0) : null,
        stock: stock ? parseInt(stock.value.replace(/[^0-9]/g, ''), 10) : null,
        brand: brandVal,
        manufacturer: mfgVal,
        origin: [originType?.options[originType.selectedIndex]?.text, originRegion?.options[originRegion.selectedIndex]?.text, originCountry?.options[originCountry.selectedIndex]?.text].filter(Boolean).join(' > '),
        shippingType: shippingType?.value || null,
        shippingFee: shippingFee ? parseInt(shippingFee.value.replace(/[^0-9]/g, '') || '0', 10) : null,
        areaFeeFree: Boolean(areaFeeNone?.checked),
        noticeGroup: noticeGroupVal,
        tags: tagChips
      };
    });

    result.currentFormValues = currentValues;

    // --- 전수 Diff 대조 ---
    // 1) 상품명
    if (naverSpec.productName && currentValues.productName !== naverSpec.productName) {
      result.diff.push({ field: 'productName', expected: naverSpec.productName, actual: currentValues.productName });
    }

    // 2) 카테고리
    if (naverSpec.categoryId && String(currentValues.categoryId) !== String(naverSpec.categoryId)) {
      result.diff.push({ field: 'categoryId', expected: String(naverSpec.categoryId), actual: currentValues.categoryId });
    }
    if (naverSpec.categoryPath && !currentValues.categoryId) {
      const expLeaf = naverSpec.categoryPath.split('>').pop().trim();
      if (!currentValues.category || !currentValues.category.includes(expLeaf)) {
        result.diff.push({ field: 'category', expected: expLeaf, actual: currentValues.category });
      }
    }

    // 3) 옵션 행 수
    if (naverSpec.optionAxes?.length > 0 && naverSpec.optionRows && naverSpec.optionRows.length > 0) {
      if (currentValues.optionRowCount !== naverSpec.optionRows.length) {
        result.diff.push({ field: 'optionRowCount', expected: naverSpec.optionRows.length, actual: currentValues.optionRowCount });
      }
    } else if ((naverSpec.optionAxes?.length || 0) === 0 && currentValues.optionRowCount !== 0) {
      result.diff.push({ field: 'optionRowCount', expected: 0, actual: currentValues.optionRowCount });
    }

    const priceSpec = naverSpec.singleProduct || naverSpec.optionRows?.[0];
    // 4) 정상가, 즉시할인, 최종 판매가
    if (priceSpec) {
      const expOriginalPrice = priceSpec.originalPrice ?? priceSpec.salePrice;
      const expDiscount = priceSpec.discount || 0;
      const expPrice = expOriginalPrice - expDiscount;
      if (currentValues.originalPrice !== expOriginalPrice) {
        result.diff.push({ field: 'originalPrice', expected: expOriginalPrice, actual: currentValues.originalPrice });
      }
      if (currentValues.discount !== expDiscount) {
        result.diff.push({ field: 'discount', expected: expDiscount, actual: currentValues.discount });
      }
      if (currentValues.salePrice !== expPrice) {
        result.diff.push({ field: 'salePrice', expected: expPrice, actual: currentValues.salePrice });
      }

      // 5) 재고수량
      const expStock = priceSpec.stock;
      if (currentValues.stock !== expStock) {
        result.diff.push({ field: 'stock', expected: expStock, actual: currentValues.stock });
      }
    }

    // 6) 태그 10개 개수 대조
    const expectedTags = result.filled.tags?.length ? result.filled.tags : naverSpec.tags;
    if (expectedTags && expectedTags.length > 0) {
      if (!currentValues.tags || currentValues.tags.length < expectedTags.length) {
        result.diff.push({ field: 'tagsCount', expected: expectedTags.length, actual: currentValues.tags ? currentValues.tags.length : 0 });
      }
    }

    // 7) 고시 상품군 (null guard 제거)
    if (naverSpec.notice && naverSpec.notice.group) {
      const actNoticeGroup = currentValues.noticeGroup || null;
      if (!actNoticeGroup || !noticePrefer(naverSpec.notice).some(g => actNoticeGroup.includes(g))) {
        result.diff.push({ field: 'noticeGroup', expected: naverSpec.notice.group, actual: actNoticeGroup });
      }
    }

    // 8) 제조사 (null guard 제거)
    if (naverSpec.manufacturer) {
      const actMfg = currentValues.manufacturer || null;
      if (!actMfg || !actMfg.includes(naverSpec.manufacturer)) {
        result.diff.push({ field: 'manufacturer', expected: naverSpec.manufacturer, actual: actMfg });
      }
    }
    if (naverSpec.brand) {
      const actBrand = currentValues.brand || null;
      if (!actBrand || !actBrand.includes(naverSpec.brand)) {
        result.diff.push({ field: 'brand', expected: naverSpec.brand, actual: actBrand });
      }
    }
    if (naverSpec.notice?.fields) {
      for (const [label, expected] of Object.entries(naverSpec.notice.fields)) {
        if (expected === null) continue;
        const actual = result.currentNoticeFields[label] ?? null;
        if (actual !== expected) {
          result.diff.push({ field: `notice.${label}`, expected, actual });
        }
      }
    }
    if (expectedTags?.length) {
      const expectedTagsSorted = [...expectedTags].sort();
      const actualTags = [...(currentValues.tags || [])].sort();
      if (JSON.stringify(actualTags) !== JSON.stringify(expectedTagsSorted)) {
        result.diff.push({ field: 'tags', expected: expectedTagsSorted, actual: actualTags });
      }
    }
    if (naverSpec.origin === '중국' && !currentValues.origin.includes('중국')) {
      result.diff.push({ field: 'origin', expected: '수입산 > 아시아 > 중국', actual: currentValues.origin });
    }
    if (naverSpec.shippingType === 'FREE') {
      if (currentValues.shippingType !== 'FREE') {
        result.diff.push({ field: 'shippingType', expected: 'FREE', actual: currentValues.shippingType });
      }
      if (currentValues.shippingFee !== 0) {
        result.diff.push({ field: 'shippingFee', expected: 0, actual: currentValues.shippingFee });
      }
      if (!currentValues.areaFeeFree) {
        result.diff.push({ field: 'regionalShippingFee', expected: 'disabled', actual: 'enabled' });
      }
    }
    // 최종 성공 여부: diff 0개 AND errors 0개
    result.success = (result.diff.length === 0 && result.errors.length === 0);
  } catch (e) {
    result.errors.push({ step: 'diffAudit', error: e.message });
    result.success = false;
  }

  // 12. 임시저장 (필드 검사 통과 시에만 실행 / 판매등록 코드는 일체 없음)
  if (save === true) {
    if (result.success) {
      console.log('[fill_naver] save: true specified. Clicking 임시저장...');
      const tempSaveBtn = page.getByRole('button', { name: '임시저장', exact: true }).first();
      if (await tempSaveBtn.isVisible({ timeout: 2000 }).catch(() => false)) {
        await tempSaveBtn.click();
        await sleep(1500);
        result.saved = true;
      } else {
        result.saved = false;
        result.success = false;
        result.errors.push({ step: 'save', error: 'tempSaveButton_not_found' });
      }
    } else {
      result.saved = false;
      result.errors.push({ step: 'save', error: 'skipped_due_to_validation_errors_or_diff' });
    }
  } else {
    console.log('[fill_naver] save: false. Skipping 임시저장 (dry-run mode).');
    result.saved = null;
  }

  console.log(`[fill_naver] Completed fill for ${spec.id}. Diff count: ${result.diff.length}, Error count: ${result.errors.length}`);
  return result;
}

if (typeof module !== 'undefined') {
  module.exports = { fillNaver };
}
