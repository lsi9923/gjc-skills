(() => {
  'use strict';
  const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
  const roots = [];
  const visited = new Set();
  function visit(root) {
    if (!root || visited.has(root)) return;
    visited.add(root);
    roots.push(root);
    for (const element of root.querySelectorAll('*')) {
      if (element.shadowRoot) visit(element.shadowRoot);
    }
  }
  visit(document);
  const all = selector => roots.flatMap(root => Array.from(root.querySelectorAll(selector)));
  // Exclude executable/style content and all form values, particularly API secrets.
  function text(node) {
    if (node.nodeType === 3) return node.textContent || '';
    if (['SCRIPT', 'STYLE', 'INPUT', 'TEXTAREA', 'SELECT', 'NOSCRIPT'].includes(node.tagName)) return '';
    return Array.from(node.childNodes || []).map(text).join(' ');
  }
  const content = node => clean(text(node));
  const attr = (node, key) => node.getAttribute(key);
  const unique = values => [...new Set(values)];
  const result = {
    schemaVersion: 1, provider: 'maker_ui', pageUrl: location.href,
    capturedAt: new Date().toISOString(), query: '', queryStatus: 'unknown',
    panels: {}, tabs: [], settings: {}, issues: [],
    terms: [], intersectionTerms: [], unknownChips: [], categories: [],
    searchVolumes: [], tags: [], trademarkChecks: [], imageCandidates: [],
    raw: {panels: {}, chips: [], rejectedImages: [], queryCandidates: []}
  };
  const tabKeys = ['analysis', 'trend', 'query_analysis', 'keywords', 'categories', 'trademark', 'thumbnails'];
  const panelNodes = {};
  for (const key of tabKeys) {
    const buttons = all('button.nvs-ns-tab').filter(el => attr(el, 'data-nvs-ns-tab') === key);
    const selector = '.nvs-ns-' + key + '-panel';
    const matches = all(selector);
    const nodes = matches.filter(node => !matches.some(other => other !== node && Array.from(other.querySelectorAll(selector)).includes(node)));
    panelNodes[key] = nodes;
    result.tabs.push({key, labels: buttons.map(content), observed: buttons.length > 0,
      selected: buttons.map(el => attr(el, 'aria-selected')), panelCount: nodes.length,
      hidden: nodes.map(el => el.hasAttribute('hidden'))});
    result.raw.panels[key] = nodes.map(content);
    if (nodes.length > 1) result.issues.push({code: 'duplicate_panel', panel: key});
  }
  const scoped = (key, selector) => panelNodes[key].flatMap(node => Array.from(node.querySelectorAll(selector)));
  function panel(field, tab, supported, reason = '') {
    const present = panelNodes[tab].length === 1;
    const data = result[field];
    result.panels[field] = {
      state: present && supported ? 'observed' : 'unknown',
      availability: present && supported ? (data.length ? 'available' : 'empty') : 'unsupported',
      reason: !present ? 'panel_not_uniquely_observed' : reason,
      tab, data
    };
  }
  const candidates = unique(scoped('query_analysis', '.nvs-qa-subtab-btn')
    .map(el => clean(attr(el, 'data-query-text'))).filter(Boolean));
  result.raw.queryCandidates = candidates;
  let urlQuery = '';
  try { urlQuery = clean(new URL(location.href).searchParams.get('query')); } catch (_) {}
  const publicQueries = unique(all('input[name="query"]')
    .filter(el => attr(el, 'type') !== 'password')
    .map(el => clean(el.value || attr(el, 'value'))).filter(Boolean));
  result.raw.publicQueryCandidates = publicQueries;
  const resolved = candidates.length ? candidates : publicQueries;
  const extensionPresent = Object.values(panelNodes).some(nodes => nodes.length === 1);
  if (resolved.length === 1 && (!urlQuery || urlQuery === resolved[0]) &&
      publicQueries.every(value => value === resolved[0]) &&
      (candidates.length || (extensionPresent && urlQuery))) {
    result.query = resolved[0]; result.queryStatus = 'observed';
  } else result.issues.push({code: 'query_missing_or_conflicting', urlQuery});

  for (const chip of scoped('query_analysis', '.nvs-terms-chip')) {
    const children = Array.from(chip.children);
    const word = children.length ? content(children[0]) : '';
    const badges = children.slice(1).map(content);
    const raw = {text: content(chip), keyword: word, badges};
    result.raw.chips.push(raw);
    const known = badges.filter(label => label === 'terms' || label === 'intersectionTerms');
    // Exact labels only. Color, substring matches and position never imply a badge.
    if (!word || !known.length || badges.some(label => !['terms', 'intersectionTerms'].includes(label))) {
      result.unknownChips.push({...raw, reason: 'unrecognized_chip_shape_or_badge'});
    }
    if (word && known.includes('terms')) result.terms.push(word);
    if (word && known.includes('intersectionTerms')) result.intersectionTerms.push(word);
  }
  result.terms = unique(result.terms);
  result.intersectionTerms = unique(result.intersectionTerms);
  const termsSupported = scoped('query_analysis', '.nvs-terms-chip').length > 0 ||
    scoped('query_analysis', '.nvs-terms-sub-panel').length > 0;
  for (const field of ['terms', 'intersectionTerms', 'unknownChips']) panel(field, 'query_analysis', termsSupported, termsSupported ? '' : 'terms_markup_not_observed');

  for (const card of scoped('categories', '.nvs-category-item-card')) {
    const copies = Array.from(card.querySelectorAll('button.nvs-copy-text-btn'));
    const values = copies.map(el => clean(attr(el, 'data-copy-text'))).filter(Boolean);
    const paths = unique(values.filter(value => value.includes('>')));
    const ids = unique(values.filter(value => /^\d+$/.test(value)));
    if (paths.length === 1 && ids.length === 1) result.categories.push({path: paths[0], id: ids[0], rawText: content(card)});
    else result.issues.push({code: 'unrecognized_category', rawText: content(card)});
  }
  panel('categories', 'categories', scoped('categories', '.nvs-category-item-card').length > 0 &&
    !result.issues.some(issue => issue.code === 'unrecognized_category'), 'category_card_parser');

  const metrics = ['total-search', 'pc-search', 'mobile-search', 'total-click', 'pc-click',
    'mobile-click', 'total-ctr', 'pc-ctr', 'mobile-ctr', 'comp-idx', 'pl-avg-depth'];
  for (const [tab, selector] of [['query_analysis', '.nvs-qw-table-row'], ['keywords', '.nvs-kw-table-row']]) {
    for (const row of scoped(tab, selector)) {
      const word = clean(attr(row, 'data-word'));
      if (!word) continue;
      const values = {};
      for (const metric of metrics) {
        const cells = Array.from(row.querySelectorAll('.nvs-cell-' + metric));
        const raw = cells.map(content).join(' | ');
        // Keep units/ranges verbatim. '-' is unavailable, never zero.
        values[metric] = {raw, state: !cells.length ? 'unsupported' : (!raw || raw === '-' ? 'empty' : 'available')};
      }
      result.searchVolumes.push({word, source: tab, values, rawText: content(row)});
    }
  }
  const volumeTab = result.searchVolumes.some(row => row.source === 'query_analysis')
    ? 'query_analysis' : 'keywords';
  panel('searchVolumes', volumeTab, result.searchVolumes.length > 0, 'per_metric_states_required');
  result.tags = scoped('keywords', '.nvs-tag-chip').map(chip => ({
    term: clean(attr(chip, 'data-word')), source: 'maker_ui_tag_chip',
    rawText: content(chip), tooltip: attr(chip, 'data-tooltip') || ''
  })).filter(row => row.term);
  panel('tags', 'keywords', scoped('keywords', '.nvs-tag-chip').length > 0, 'dictionary_selection_not_observed');
  // No actual trademark result DOM has been supplied. Never turn the prompt into clearance.
  panel('trademarkChecks', 'trademark', false,
    result.raw.panels.trademark.some(value => value.includes('버튼을 누르면')) ? 'not_checked' : 'result_schema_not_observed');
  for (const link of scoped('thumbnails', '.nvs-thumbnail-link')) {
    const rawUrl = attr(link, 'data-url') || '';
    try {
      const url = new URL(rawUrl);
      if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) throw new Error('unsafe URL');
      result.imageCandidates.push({url: url.href, source: 'maker_ui_thumbnail', rights: 'unverified'});
    } catch (_) { result.raw.rejectedImages.push({rawUrl, reason: 'unsupported_image_url'}); }
  }
  panel('imageCandidates', 'thumbnails', scoped('thumbnails', '.nvs-thumbnail-link').length > 0, 'rights_not_verified');

  result.settings.defaultTabOptions = all('input[name="naver-default-tab"]').map(el => ({
    value: attr(el, 'value'), checked: Boolean(el.checked)
  }));
  result.settings.switches = all('.nvs-toggle-switch').map(el => ({key: attr(el, 'data-key'),
    active: String(attr(el, 'class') || '').split(/\s+/).includes('active')}));
  result.settings.accumulate = all('#nvs-word-cloud-container-accumulate-checkbox').map(el => Boolean(el.checked));
  result.settings.credentialFields = all('input[type="password"]').map(el => ({id: attr(el, 'id'), valueCollected: false}));
  if (result.settings.accumulate.includes(true)) result.issues.push({code: 'accumulated_data_requires_review'});
  const pageText = roots.map(content).join(' ');
  result.access = /접속\s*일시\s*제한|비정상적인\s*접근|captcha/i.test(pageText) ? 'blocked' : 'not_detected';
  if (result.access === 'blocked' || result.queryStatus !== 'observed' ||
      result.issues.some(issue => issue.code === 'duplicate_panel')) {
    result.issues.push({code: 'evidence_not_ready'});
    for (const field of Object.keys(result.panels)) {
      // Preserve parsed data for diagnosis; state prevents it becoming accepted proof.
      result.panels[field].state = 'unknown';
      result.panels[field].reason = 'blocked_or_ambiguous_context';
    }
  }
  return JSON.parse(JSON.stringify(result));
})()
