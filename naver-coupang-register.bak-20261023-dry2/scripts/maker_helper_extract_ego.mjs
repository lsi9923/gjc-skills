import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import path from 'node:path';

/**
 * Reads the Maker Selling Helper's already-rendered UI in an Ego Page.
 *
 * Two paths, in order:
 *   1. the original DOM collector (`maker_helper_extract.js`) — used whenever the
 *      Maker extension actually rendered its UI in this Ego profile
 *   2. the maker-helper generator (`maker-helper/src/pipeline`) — used when the
 *      extension is absent, producing the SAME maker_ui.json v1 schema from a
 *      captured Naver shopping search response instead
 *
 * Caller compatibility (design-v2 §8 order 5): the returned object always keeps
 * the legacy keys `available`, `count`, `tags`, `query`, `pageUrl`. Path 2 adds
 * `document`, `generated`, and `verdict` — it never removes or renames anything.
 *
 * Path 2 requires an already-captured response body. This function never
 * re-requests the Naver search (design-v2 §1: 재요청 금지); the caller supplies
 * `options.capture` from the CDP listener.
 */

/** Default location of the maker-helper project, relative to the user home. */
const DEFAULT_GENERATOR_ROOT = 'C:/Users/imda0/maker-helper';

/**
 * Load the maker-helper generator lazily so the extension path has no extra
 * dependency and a missing project does not break extraction.
 */
function loadGenerator(root) {
  const require = createRequire(import.meta.url);
  const projectRoot = root || DEFAULT_GENERATOR_ROOT;
  return {
    projectRoot,
    pipeline: require(path.join(projectRoot, 'src', 'pipeline', 'index.js')),
    register: require(path.join(projectRoot, 'src', 'register', 'registration-adapter.js')),
  };
}

/**
 * Build a maker_ui.json document from a captured Naver search response.
 *
 * @param {Object} capture
 * @param {string} capture.body       raw response text received by the browser
 * @param {string} [capture.query]
 * @param {string} [capture.pageUrl]
 * @param {string} [capture.capturedAt]
 * @param {Object} [options]
 * @param {string} [options.generatorRoot] maker-helper project path
 * @returns {Promise<Object>}
 */
export async function generateMakerUiFromCapture(capture, options = {}) {
  if (!capture || typeof capture.body !== 'string' || !capture.body) {
    throw new Error('generateMakerUiFromCapture requires capture.body');
  }
  const generator = loadGenerator(options.generatorRoot);
  const result = await generator.pipeline.runPipeline({
    capture: { ...capture, tool: 'maker_helper_extract_ego.mjs#generator' },
    options: {
      includeEnrichment: options.includeEnrichment !== false,
      searchAdScriptPath: options.searchAdScriptPath,
    },
  });
  const document = result.document;
  const payload = generator.register.toRegistrationPayload(document);
  const assessment = generator.register.assessEvidence(document);

  return {
    // legacy caller keys — unchanged shape
    available: payload.available,
    count: payload.count,
    tags: payload.tags,
    query: payload.query,
    pageUrl: payload.pageUrl,
    // additions
    generated: true,
    verdict: assessment.verdict,
    evidenceUsable: assessment.usable,
    reason: assessment.reason || '',
    categories: payload.categories,
    terms: payload.terms,
    document,
    json: result.json,
    enrichment: result.enrichment,
    tool: 'maker_helper_extract_ego.mjs',
    role: 'maker_ui',
    note: 'Maker 확장 UI 없이 수신 응답과 maker-helper 계산기로 생성한 maker_ui.json',
  };
}

/**
 * @param {Object} page Ego Page
 * @param {Object} [options]
 * @param {Object} [options.capture] pre-captured Naver search response
 * @param {boolean} [options.generateWhenUnavailable] default true
 * @param {string} [options.generatorRoot]
 * @param {boolean} [options.includeEnrichment]
 * @param {string} [options.searchAdScriptPath]
 */
export async function extractMakerUiEgo(page, options = {}) {
  if (!page) throw new Error('Ego Page is required');
  const source = await readFile(new URL('./maker_helper_extract.js', import.meta.url), 'utf8');
  const result = await page.evaluate(source);

  const hasExtension = Boolean(result && result.available);

  if (hasExtension) {
    return {
      ...result,
      available: true,
      count: typeof result.count === 'number' ? result.count : (result.tags || []).length,
      generated: false,
      verdict: 'extension',
      tool: 'maker_helper_extract_ego.mjs',
      role: 'maker_ui',
      note: 'ego 페이지에 설치된 Maker 확장이 실제 렌더한 값만 수집함(Shadow DOM 포함).'
    };
  }

  // Path 2: no extension in this Ego profile.
  const generateWhenUnavailable = options.generateWhenUnavailable !== false;
  const capture = options.capture;

  if (generateWhenUnavailable && capture && typeof capture.body === 'string' && capture.body) {
    try {
      const generated = await generateMakerUiFromCapture(capture, options);
      return {
        ...generated,
        note: 'ego 프로필에 Maker 확장 UI가 없어 수신 응답으로 새 수집기가 생성함(확장 미사용).',
      };
    } catch (error) {
      return {
        ...(result || {}),
        available: false,
        count: 0,
        tags: typeof result?.tags === 'object' && Array.isArray(result.tags) ? result.tags : [],
        query: typeof result?.query === 'string' ? result.query : '',
        pageUrl: typeof result?.pageUrl === 'string' ? result.pageUrl : '',
        generated: false,
        verdict: 'missing',
        reason: 'generator_failed',
        generatorError: String(error && error.message ? error.message : error),
        tool: 'maker_helper_extract_ego.mjs',
        role: 'maker_ui',
        note: 'Maker 확장 UI 없음 + 수신 응답 생성 실패. maker_ui.json을 만들지 못했다.',
      };
    }
  }

  return {
    ...(result || {}),
    available: false,
    count: 0,
    tags: typeof result?.tags === 'object' && Array.isArray(result.tags) ? result.tags : [],
    query: typeof result?.query === 'string' ? result.query : '',
    pageUrl: typeof result?.pageUrl === 'string' ? result.pageUrl : '',
    generated: false,
    verdict: 'missing',
    reason: capture ? 'generation_disabled' : 'no_capture_supplied',
    tool: 'maker_helper_extract_ego.mjs',
    role: 'maker_ui',
    note: 'ego 프로필에서 Maker 확장 UI가 확인되지 않음. 실제 maker_ui.json을 재사용하거나 확장을 설치한 뒤 다시 추출할 것.'
  };
}
