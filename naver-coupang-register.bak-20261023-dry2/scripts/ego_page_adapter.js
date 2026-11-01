/**
 * Adapter for the existing fill_* functions, which expect a Playwright-style
 * locator. Ego does not expose locator(); keep all browser actions on Ego Page.
 * This module does not create a task space or navigate a seller page.
 */
function egoPageAdapter(page) {
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  // 이전-작성내용 / 중간저장-불러오기 같은 차단 모달은 '취소'로 닫는다(불러오지 않음).
  let modalGuardClosed = 0;
  async function dismissBlockingModals({ force = false } = {}) {
    if (!force && modalGuardClosed >= 3) return { found: false, skipped: true };
    const before = await page.evaluate(() => {
      const modals = Array.from(document.querySelectorAll('.modal-content, .modal-dialog'));
      const blocking = modals.filter((m) => {
        const r = m.getBoundingClientRect();
        const cs = getComputedStyle(m);
        return r.width > 100 && r.height > 100 && cs.display !== 'none' && cs.visibility !== 'hidden';
      });
      if (!blocking.length) return { found: false };
      const modal = blocking[blocking.length - 1];
      const text = (modal.innerText || '').slice(0, 120);
      const buttons = Array.from(modal.querySelectorAll('button, a, [role="button"]'));
      const cancel = buttons.find((b) => /^(취소|닫기)$/.test((b.innerText || '').trim()))
        || buttons.find((b) => /cancel|close/i.test(b.className || ''));
      if (!cancel) return { found: true, dismissed: false, text };
      cancel.click();
      return { found: true, dismissed: true, text };
    });
    if (before.dismissed) {
      modalGuardClosed += 1;
      await sleep(400);
    }
    return before;
  }

  function locator(selector, scope = null, filterText = null, index = null, exact = false) {
    const query = { selector, scope, filterText, index, exact };
    async function inspect(operation, extra = {}) {
      return page.evaluate(({ selector, scope, filterText, index, exact, operation, extra }) => {
        function candidates(root, expression) {
          const groups = [];
          let current = '', quote = '', brackets = 0, parens = 0;
          for (const char of expression) {
            if (quote) {
              current += char;
              if (char === quote) quote = '';
            } else if (char === '"' || char === "'") {
              quote = char; current += char;
            } else if (char === '[') {
              brackets++; current += char;
            } else if (char === ']') {
              brackets--; current += char;
            } else if (char === '(') {
              parens++; current += char;
            } else if (char === ')') {
              parens--; current += char;
            } else if (char === ',' && brackets === 0 && parens === 0) {
              groups.push(current); current = '';
            } else current += char;
          }
          if (current.trim()) groups.push(current);
          return groups.flatMap(group => {
            const nested = group.match(/^(\S+):has\((\S+):has-text\((["'])(.*?)\3\)\)\s+(.+)$/);
            if (nested) {
              const [, wrapper, heading, , headingText, child] = nested;
              return [...root.querySelectorAll(wrapper)]
                .filter(el => [...el.querySelectorAll(heading)].some(h => h.textContent?.includes(headingText)))
                .flatMap(el => candidates(el, child));
            }
            const parentText = group.match(/^(\S+):has-text\((["'])(.*?)\2\)\s+(.+)$/);
            if (parentText) {
              const [, wrapper, , text, child] = parentText;
              return [...root.querySelectorAll(wrapper)]
                .filter(el => el.textContent?.includes(text))
                .flatMap(el => candidates(el, child));
            }
            const texts = [];
            const css = group.replace(/:(has-text|text-is)\((["'])(.*?)\2\)/g, (_, mode, _quote, text) => {
              texts.push({ mode, text });
              return '';
            }).trim();
            let found;
            try { found = [...root.querySelectorAll(css)]; } catch { return []; }
            return found.filter(el => texts.every(t => t.mode === 'text-is'
              ? el.textContent?.trim() === t.text
              : el.textContent?.includes(t.text)));
          });
        }
        function resolve(q, root = document) {
          const parents = q.scope ? resolve(q.scope, root) : [root];
          let list = [...new Set(parents.flatMap(parent => candidates(parent, q.selector)))];
          if (q.filterText) list = list.filter(el => q.exact
            ? el.textContent?.trim() === q.filterText
            : el.textContent?.includes(q.filterText));
          if (q.index !== null) list = q.index === -1 ? list.slice(-1) : list.slice(q.index, q.index + 1);
          return list;
        }
        let elements = resolve({ selector, scope, filterText, index, exact });
        if (selector === '*' && filterText) elements = elements.filter(el =>
          ![...el.children].some(child => child.textContent?.trim() === filterText));
        if (operation === 'count') return elements.length;
        if (operation === 'all') return elements.map(el => ({ text: el.innerText || '', value: el.value, html: el.outerHTML }));
        if (operation === 'evaluate' || operation === 'evaluateAll') {
          const callback = (0, eval)(`(${extra.source})`);
          const produced = callback(operation === 'evaluateAll' ? elements : elements[0], extra.arg);
          if (operation === 'evaluateAll') return Array.isArray(produced) ? produced : Array.from(produced ?? []);
          return produced;
        }
        const el = elements[0];
        if (!el) return null;
        if (operation === 'scroll') {
          el.scrollIntoView({ block: 'center', inline: 'center' });
          return true;
        }
        if (operation === 'hitTest') {
          const rect = el.getBoundingClientRect();
          const cx = rect.left + rect.width / 2;
          const cy = rect.top + rect.height / 2;
          const top = document.elementFromPoint(cx, cy);
          const target = el.tagName === 'LABEL' ? el.control || el : el;
          return {
            found: true,
            clear: top === target || (top && el.contains(top)) || (top && target.contains(top)) || top === el,
            coveredBy: top === target || (top && el.contains(top)) ? null : (top ? top.tagName + (top.className ? '.' + String(top.className).slice(0, 40) : '') : 'none'),
            disabled: !!el.disabled,
            cx: Math.round(cx),
            cy: Math.round(cy)
          };
        }
        if (operation === 'domClick') {
          el.click();
          return true;
        }
        if (operation === 'domSetValue') {
          const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
          if (setter) setter.call(el, String(extra.value));
          else el.value = String(extra.value);
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
          el.dispatchEvent(new Event('blur', { bubbles: true }));
          return el.value;
        }
        if (operation === 'domToggle') {
          if (!el.checked) el.click();
          return !!el.checked;
        }
        if (operation === 'domSelect') {
          const option = extra.option || {};
          const opts = Array.from(el.options || []);
          let match = null;
          if (option.index !== undefined) match = opts[option.index] || null;
          else if (option.label !== undefined) match = opts.find(o => o.textContent.trim() === String(option.label)) || null;
          else if (option.value !== undefined) match = opts.find(o => o.value === String(option.value)) || null;
          else if (typeof extra.option === 'string') match = opts.find(o => o.value === extra.option || o.textContent.trim() === extra.option) || null;
          if (!match) return { ok: false, reason: 'option_not_found', available: opts.slice(0, 12).map(o => o.textContent.trim()) };
          const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set;
          if (setter) setter.call(el, match.value); else el.value = match.value;
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
          return { ok: true, value: el.value, label: match.textContent.trim() };
        }
        if (operation === 'path') {
          const pieces = [];
          for (let node = el; node && node.nodeType === 1; node = node.parentElement) {
            if (node === document.documentElement) {
              pieces.unshift('html');
              break;
            }
            const siblings = [...node.parentElement?.children || []].filter(s => s.tagName === node.tagName);
            pieces.unshift(`${node.tagName.toLowerCase()}:nth-of-type(${siblings.indexOf(node) + 1})`);
          }
          return pieces.join(' > ');
        }
        if (operation === 'visible') {
          const style = getComputedStyle(el);
          const rect = el.getBoundingClientRect();
          return style.display !== 'none' && style.visibility !== 'hidden' && rect.width > 0 && rect.height > 0;
        }
        if (operation === 'disabled') return !!el.disabled;
        if (operation === 'checked') return !!el.checked;
        if (operation === 'value') return el.value ?? '';
        if (operation === 'text') return el.innerText || '';
        if (operation === 'attribute') return el.getAttribute(extra.name);
        return null;
      }, { ...query, operation, extra });
    }
    const path = async () => {
      const found = await inspect('path');
      if (!found) throw new Error(`ego element not found: ${selector}`);
      return `loc=css:${found}`;
    };
    const api = {
      first: () => locator(selector, scope, filterText, 0, exact),
      last: () => locator(selector, scope, filterText, -1, exact),
      nth: n => locator(selector, scope, filterText, n, exact),
      filter: ({ hasText }) => locator(selector, scope, String(hasText), index),
      locator: child => locator(child, query),
      count: () => inspect('count'),
      isVisible: () => inspect('visible').then(Boolean),
      isDisabled: () => inspect('disabled').then(Boolean),
      isChecked: () => inspect('checked').then(Boolean),
      inputValue: () => inspect('value'),
      innerText: () => inspect('text'),
      getAttribute: name => inspect('attribute', { name }),
      click: async () => {
        // 1) 중앙 스크롤 → 2) 오버레이 검사 → 3) 안 덮이면 실제 마우스 클릭, 덮이면 DOM 클릭
        // 좌표 클릭 폴백은 오클릭 원인이므로 쓰지 않는다.
        await dismissBlockingModals();
        await inspect('scroll');
        await sleep(300);
        const hit = await inspect('hitTest');
        if (!hit || !hit.found) throw new Error(`ego element not found: ${selector}`);
        if (hit.clear) {
          await page.click(await path());
        } else {
          await inspect('domClick');
        }
        await sleep(120);
        return { clicked: true, mode: hit.clear ? 'pointer' : 'dom', coveredBy: hit.coveredBy };
      },      fill: async value => {
        await dismissBlockingModals();
        await inspect('scroll');
        await sleep(200);
        const hit = await inspect('hitTest');
        const attempt = async () => {
          const written = await inspect('domSetValue', { value: String(value) });
          const readBack = await inspect('value');
          return { written, readBack };
        };
        let { readBack } = await attempt();
        if (String(readBack) !== String(value) && hit && hit.clear && !hit.disabled) {
          // DOM setter가 Angular 입력에서 리셋되는 경우에만 실제 입력으로 재시도한다.
          try {
            await page.fill(await path(), String(value));
            readBack = await inspect('value');
          } catch { /* 아래 검증에서 실패로 기록 */ }
        }
        if (String(readBack) !== String(value)) {
          const state = await inspect('hitTest');
          throw new Error(
            `ego fill verify failed: ${selector} wrote=${JSON.stringify(value)} read=${JSON.stringify(readBack)}` +
            ` disabled=${state ? state.disabled : '?'} coveredBy=${state ? state.coveredBy : '?'}`
          );
        }
        return readBack;
      },
      press: async key => page.press(await path(), key),
      pressSequentially: async text => {
        const current = await inspect('value');
        await inspect('domSetValue', { value: String(current || '') + String(text) });
        const readBack = await inspect('value');
        if (!String(readBack).endsWith(String(text))) throw new Error(`ego sequential fill failed: ${selector}`);
        return readBack;
      },
      check: async () => {
        await dismissBlockingModals();
        await inspect('scroll');
        await sleep(150);
        const result = await inspect('domToggle');
        if (!result) throw new Error(`ego check failed: ${selector} not checked`);
        return result;
      },
      selectOption: async option => {
        await dismissBlockingModals();
        await inspect('scroll');
        await sleep(150);
        const result = await inspect('domSelect', { option });
        if (!result || !result.ok) throw new Error(`ego selectOption failed: ${selector} ${result ? result.reason : ''} ${result && result.available ? JSON.stringify(result.available) : ''}`);
        return result;
      },
      evaluate: (fn, arg) => inspect('evaluate', { source: fn.toString(), arg }),
      evaluateAll: (fn, arg) => inspect('evaluateAll', { source: fn.toString(), arg })
    };
    return api;
  }
  return {
    ...page,
    locator: selector => locator(selector),
    getByText: (text, opts = {}) => locator('*', null, text, null, opts.exact === true),
    getByRole: (role, { name, exact } = {}) => locator(
      role === 'button' ? 'button, [role="button"]' : `[role="${role}"]`,
      null, name, null, exact === true),
    evaluate: (...args) => page.evaluate(...args),
    keyboard: page.keyboard,
    // 이전 작성 내용 / 중간저장 불러오기 모달은 '취소'로 넘긴다(불러오지 않음).
    dismissBlockingModals
  };
}

module.exports = { egoPageAdapter, openTaskSpace, closeTaskSpace, cleanupStaleTaskSpaces };

/**
 * TaskSpace lifecycle helpers.
 *
 * The ego-browser runtime exposes taskSpace/listTaskSpaces/claimTaskSpace as
 * script-scope globals rather than importable modules, so these helpers must be
 * called from the ego `nodejs` script (not from a normal Node process).
 *
 * Rules enforced here (prevents the black/hidden ego window pile-up):
 *  - one fixed, work-name TaskSpace per job, reused across rounds
 *  - always finish({ keep: [] }) when the job ends
 *  - never touch a task space owned by the user
 */

const USER_OWNED = new Set(['user']);

function requireEgoRuntime(what) {
  if (typeof globalThis.taskSpace !== 'function' || typeof globalThis.listTaskSpaces !== 'function') {
    throw new Error(`${what}: ego-browser runtime helpers are unavailable (run this from an ego nodejs script)`);
  }
}

/**
 * Open (or resume) the single fixed TaskSpace for this job.
 * @param {string} name stable job name, e.g. 'naver-register-p1'
 */
async function openTaskSpace(name) {
  requireEgoRuntime('openTaskSpace');
  if (!name || typeof name !== 'string') throw new Error('openTaskSpace: name is required');
  const task = await globalThis.taskSpace(name);
  return task;
}

/**
 * Finish a TaskSpace, closing every agent-managed page.
 * @param {object} task TaskSpace handle from openTaskSpace()
 * @param {string[]} keep page labels to keep for the user (default: none)
 */
async function closeTaskSpace(task, keep = []) {
  if (!task || typeof task.finish !== 'function') {
    throw new Error('closeTaskSpace: a TaskSpace handle is required');
  }
  return task.finish({ keep });
}

/**
 * Close task spaces left behind by earlier runs.
 *
 * Only `createdBy === 'agent'` spaces whose name starts with `namePrefix` are
 * closed. User-owned or unmanaged pages are never touched.
 *
 * @param {object} options
 * @param {string} [options.namePrefix] close only names starting with this prefix
 * @param {string[]} [options.excludeNames] names to leave alone
 * @param {boolean} [options.dryRun] report without closing
 * @returns {Promise<{closed: object[], skipped: object[], errors: object[]}>}
 */
async function cleanupStaleTaskSpaces({ namePrefix = '', excludeNames = [], dryRun = false } = {}) {
  requireEgoRuntime('cleanupStaleTaskSpaces');
  const exclude = new Set(excludeNames);
  const spaces = await globalThis.listTaskSpaces();
  const closed = [];
  const skipped = [];
  const errors = [];

  for (const entry of spaces || []) {
    const name = entry.name || '';
    const reason =
      entry.createdBy !== 'agent'
        ? 'not agent-created'
        : USER_OWNED.has(entry.ownership)
          ? `owned by ${entry.ownership}`
          : exclude.has(name)
            ? 'excluded by name'
            : namePrefix && !name.startsWith(namePrefix)
              ? 'name prefix mismatch'
              : null;

    if (reason) {
      skipped.push({ id: entry.id, name, ownership: entry.ownership, reason });
      continue;
    }

    if (dryRun) {
      closed.push({ id: entry.id, name, dryRun: true });
      continue;
    }

    try {
      const task = await globalThis.taskSpace(entry.id);
      const result = await task.finish({ keep: [] });
      closed.push({
        id: entry.id,
        name,
        closedSpace: result && result.closedSpace === true,
        closedManagedLabels: (result && result.closedManagedLabels) || [],
        preservedUnmanagedCount: (result && result.preservedUnmanagedCount) || 0,
      });
    } catch (error) {
      errors.push({ id: entry.id, name, error: String(error && error.message ? error.message : error) });
    }
  }

  return { closed, skipped, errors };
}
