'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {makeNode, parseHTML, collect} = require('../scripts/fixture_dom.cjs');
const fields = ['terms', 'intersectionTerms', 'unknownChips', 'categories', 'searchVolumes', 'tags', 'trademarkChecks', 'imageCandidates'];
const element = (tag, attrs = {}, children = []) => ({tag, attrs, children});
const text = value => ({text: value});
const span = value => element('span', {}, [text(value)]);
const chip = (word, ...badges) => element('span', {class: 'nvs-terms-chip'}, [span(word), ...badges.map(span)]);
const panel = (key, children = [], attrs = {}) => element('div', {class: `nvs-ns-${key}-panel`, ...attrs}, children);
const queryButton = query => element('button', {class: 'nvs-qa-subtab-btn', 'data-query-text': query});
const query = children => panel('query_analysis', [queryButton('빨래판'), ...children]);
const doc = children => makeNode(element('#document', {}, children));
function contract(result) {
  assert.equal(result.schemaVersion, 1);
  assert.equal(result.provider, 'maker_ui');
  assert.ok(Number.isFinite(Date.parse(result.capturedAt)));
  for (const field of fields) {
    assert.ok(Array.isArray(result[field]), field);
    assert.deepEqual(result.panels[field].data, result[field], field);
    assert.notStrictEqual(result.panels[field].data, result[field], field);
    assert.ok(['observed', 'unknown'].includes(result.panels[field].state));
  }
}

test('exact dual badges populate both fields; substring and malformed badges stay unknown', () => {
  const result = collect(doc([query([
    chip('빨래판', 'terms', 'intersectionTerms'), chip('빨래판', 'terms'),
    chip('거짓', 'notterms'), chip('모호', 'terms', 'other'),
    element('span', {class: 'nvs-terms-chip'}, [text('terms')])
  ])]));
  contract(result);
  assert.deepEqual(result.terms, ['빨래판', '모호']);
  assert.deepEqual(result.intersectionTerms, ['빨래판']);
  assert.equal(result.unknownChips.length, 3);
  assert.equal(result.raw.chips.length, 5);
  assert.equal(result.unknownChips[0].badges[0], 'notterms');
});

test('observed empty terms region differs from missing panel and unsupported trademark', () => {
  const result = collect(doc([query([element('div', {class: 'nvs-terms-sub-panel'})]),
    panel('trademark', [text('버튼을 누르면 결과가 표시됩니다')])]));
  contract(result);
  for (const field of ['terms', 'intersectionTerms', 'unknownChips']) {
    assert.equal(result.panels[field].state, 'observed');
    assert.equal(result.panels[field].availability, 'empty');
  }
  assert.equal(result.panels.tags.state, 'unknown');
  assert.equal(result.panels.tags.availability, 'unsupported');
  assert.equal(result.panels.trademarkChecks.state, 'unknown');
  assert.equal(result.panels.trademarkChecks.reason, 'not_checked');
});

test('recursively reads nested open shadow roots without a host ID', () => {
  const data = element('#document', {}, [element('custom-host')]);
  data.children[0].shadow = element('#document', {}, [element('nested-host')]);
  data.children[0].shadow.children[0].shadow = element('#document', {}, [query([chip('빨래판', 'terms')])]);
  const result = collect(makeNode(data));
  assert.deepEqual(result.terms, ['빨래판']);
  assert.equal(result.panels.terms.state, 'observed');
});

test('hidden populated panel is collected without claiming it was opened', () => {
  const p = query([chip('빨래판', 'terms')]);
  p.attrs.hidden = '';
  const result = collect(doc([p]));
  assert.equal(result.panels.terms.state, 'observed');
  assert.deepEqual(result.tabs.find(row => row.key === 'query_analysis').hidden, [true]);
  assert.equal(result.tabs.find(row => row.key === 'query_analysis').observed, false);
});

test('conflicting URL query or multiple query candidates invalidate all states', () => {
  for (const result of [
    collect(doc([query([chip('빨래판', 'terms')])]), 'https://search.shopping.naver.com/search/all?query=other'),
    collect(doc([query([chip('빨래판', 'terms'), queryButton('다른상품')])]))
  ]) {
    contract(result);
    assert.equal(result.queryStatus, 'unknown');
    assert.ok(fields.every(field => result.panels[field].state === 'unknown'));
    assert.deepEqual(result.terms, ['빨래판']);
  }
});

test('duplicate result panels and blocked page preserve raw data but reject proof', () => {
  for (const children of [
    [query([chip('빨래판', 'terms')]), query([])],
    [query([chip('빨래판', 'terms')]), element('h1', {}, [text('접속 일시 제한')])]
  ]) {
    const result = collect(doc(children));
    assert.ok(fields.every(field => result.panels[field].state === 'unknown'));
    assert.ok(result.raw.panels.query_analysis.length);
    assert.ok(result.issues.some(issue => issue.code === 'evidence_not_ready'));
  }
});

test('volume placeholders are not zero; category distribution is not relevance; tags are not dictionary proof', () => {
  const result = collect(doc([
    query([chip('빨래판', 'terms'), element('div', {class: 'nvs-qw-table-row', 'data-word': '빨래판'}, [
      element('span', {class: 'nvs-cell-total-search'}, [text('-')]),
      element('span', {class: 'nvs-cell-pc-search'}, [text('<10')])])]),
    panel('categories', [element('div', {class: 'nvs-category-item-card'}, [
      element('button', {class: 'nvs-copy-text-btn', 'data-copy-text': '생활 > 빨래판'}),
      element('button', {class: 'nvs-copy-text-btn', 'data-copy-text': '50002040'}), text('100%')])]),
    panel('keywords', [element('span', {class: 'nvs-tag-chip', 'data-word': '속옷빨래'}, [text('속옷빨래'), span('!')])])
  ]));
  contract(result);
  assert.deepEqual(result.searchVolumes[0].values['total-search'], {raw: '-', state: 'empty'});
  assert.equal(result.searchVolumes[0].values['pc-search'].raw, '<10');
  assert.equal(result.searchVolumes[0].values['mobile-search'].state, 'unsupported');
  assert.equal(result.categories[0].id, '50002040');
  assert.equal(Object.hasOwn(result.categories[0], 'relevance'), false);
  assert.equal(result.tags[0].term, '속옷빨래');
  assert.equal(Object.hasOwn(result.tags[0], 'dictionarySelectable'), false);
});

test('unsafe image URLs rejected, valid URLs retain unverified rights', () => {
  const urls = ['javascript:alert(1)', 'data:image/png;base64,AAAA', 'https://u:p@example.com/a', '/relative.jpg', 'https://example.com/a.jpg'];
  const result = collect(doc([query([]), panel('thumbnails', urls.map(url => element('div', {class: 'nvs-thumbnail-link', 'data-url': url})))]));
  assert.equal(result.raw.rejectedImages.length, 4);
  assert.equal(result.imageCandidates.length, 1);
  assert.equal(result.imageCandidates[0].rights, 'unverified');
});

test('real HTML parser does not execute scripts/handlers or expose form secrets', () => {
  const html = `<script>throw new Error('EXECUTED')</script><style>captcha secret_style</style>
    <div class="nvs-ns-query_analysis-panel"><button class="nvs-qa-subtab-btn" data-query-text="빨래판" onclick="throw 1">lookup</button>
    <div class="nvs-terms-sub-panel"><span class="nvs-terms-chip"><span>빨래판</span><span>terms</span></span></div>
    <input type="password" id="api" value="DO_NOT_LEAK"><textarea>DO_NOT_LEAK</textarea></div>`;
  const document = parseHTML(html);
  const before = document.textContent;
  const result = collect(document);
  contract(result);
  assert.equal(result.access, 'not_detected');
  assert.equal(JSON.stringify(result).includes('DO_NOT_LEAK'), false);
  assert.equal(JSON.stringify(result).includes('EXECUTED'), false);
  assert.deepEqual(result.settings.credentialFields, [{id: 'api', valueCollected: false}]);
  assert.equal(document.textContent, before);
  assert.ok(Object.isFrozen(document));
  assert.equal(document.querySelectorAll('button')[0].click, undefined);
});

test('malformed HTML remains data and absent query cannot become accepted evidence', () => {
  const result = collect(parseHTML('<div class="nvs-ns-query_analysis-panel"><span class="nvs-terms-chip"><span>x</span><span>terms</span></span></oops>'));
  assert.deepEqual(result.terms, ['x']);
  assert.equal(result.panels.terms.state, 'unknown');
});

test('credential settings record only IDs and observed radio/switch state', () => {
  const result = collect(doc([query([]),
    element('input', {name: 'naver-default-tab', value: 'analysis', checked: ''}),
    element('div', {class: 'nvs-toggle-switch active', 'data-key': 'naver_show_product_card_info'}),
    element('input', {id: 'nvs-word-cloud-container-accumulate-checkbox', checked: ''})]));
  assert.deepEqual(result.settings.defaultTabOptions, [{value: 'analysis', checked: true}]);
  assert.deepEqual(result.settings.switches, [{key: 'naver_show_product_card_info', active: true}]);
  assert.ok(result.issues.some(issue => issue.code === 'accumulated_data_requires_review'));
});

test('public shopping query binds visible extension panels and deduplicates nested containers', () => {
  const result = collect(doc([
    element('input', {name: 'query', type: 'text', value: '차량용 컵홀더'}),
    panel('analysis', [panel('analysis', [text('분석 상품 47개')])]),
    panel('keywords', [element('div', {class: 'nvs-kw-table-row', 'data-word': '컵홀더'}, [
      element('span', {class: 'nvs-cell-total-search'}, [text('-')])])])
  ]), 'https://search.shopping.naver.com/ns/search?query=차량용%20컵홀더');
  contract(result);
  assert.equal(result.queryStatus, 'observed');
  assert.equal(result.query, '차량용 컵홀더');
  assert.equal(result.raw.panels.analysis.length, 1);
  assert.equal(result.panels.searchVolumes.state, 'observed');
  assert.equal(result.searchVolumes[0].values['total-search'].state, 'empty');
  assert.deepEqual(result.terms, []);
});

test('URL alone, conflicting public query, and public query without extension cannot bind evidence', () => {
  const url = 'https://search.shopping.naver.com/ns/search?query=컵홀더';
  for (const children of [
    [panel('analysis', [])],
    [element('input', {name: 'query', value: '빨래판'}), panel('analysis', [])],
    [element('input', {name: 'query', value: '컵홀더'})]
  ]) {
    const result = collect(doc(children), url);
    assert.equal(result.queryStatus, 'unknown');
    assert.ok(result.issues.some(issue => issue.code === 'evidence_not_ready'));
  }
});
