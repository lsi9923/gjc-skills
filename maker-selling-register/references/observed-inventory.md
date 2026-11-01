# Observed UI inventory

## Live verification: 2026-10-14

Normal Naver homepage/search navigation recovered the initial access restriction. Query: 차량용 컵홀더. Six visible tabs were actually clicked: analysis, trend, keywords, categories, trademark and thumbnails. query_analysis was hidden and was not clicked.

Verified controls include keyword simple/detailed views, space separator and hashtag selection, random 10/20 selection, selected/reset/all/Excel copy, category name/ID copy and settings open/close. Random selection demonstrates controls only, not registration relevance.

Analysis showed 47 products, 12 advertisements and 35 ordinary products. Categories showed 생활/건강 > 자동차용품 > 수납용품, ID50000945, 47/100%. The thumbnail UI and live collector returned 40 URLs with unverified rights. Keywords included 컵홀더49회, 차량용32회 and 자동차26회; these are occurrence counts. API-dependent metrics were `-`; F12 terms and dictionary tag proof were unavailable. Exact trademark searches for 차량용 and 컵홀더 displayed no results with class `-`; this is limited exact-search evidence, not legal clearance. The searched-result parser remains unsupported and requires separate evidence.

The live JSON, DOM and screenshot are stored under `.omo/evidence/live-maker/` in the source worktree. No product listing was published.

## Supplied historical DOM

Source: `C:/Users/imda0/.codex/attachments/f43aeb8d-98b3-4ee1-9ad3-43c554fca021/붙여넣은 텍스트.txt`. This is saved HTML, not a live browser capture by this executor. Query: 빨래판. The CLI evidence includes a byte-identical source copy, SHA-256 and machine inventory. Observed source counts: terms 1, intersectionTerms 0, categories 1, volume rows 101, tags 8, images 55. Trademark results were not queried. Live session restriction: 접속 일시 제한 (reported by caller).

All seven tabs use `button.nvs-ns-tab[data-nvs-ns-tab="VALUE"]`; panel selector is `.nvs-ns-VALUE-panel`.

| VALUE | Actual label | Saved panel content |
| --- | --- | --- |
| analysis | 종합 분석 | Active; 1페이지/55상품, 광고15, 가격비교38, 일반2. Detail classes `.nvs-detail-card`, `.nvs-detail-container`, `.nvs-detail-section`, `.nvs-zero-review-item`. |
| trend | 검색어 통계 | Hidden; 빨래판, 최근1년 월별 25.10~26.09; mobile80/PC20%, women70/men30%. Do not invent chart-point values. |
| query_analysis | 검색어 분석 | Hidden; query/nlu/terms lookup, exact terms chip 빨래판, API notice, one volume row. |
| keywords | 연관 키워드/태그 | Hidden; 100 keyword rows, eight tag chips, related chips and selection controls. |
| categories | 카테고리 추출 | Hidden; 생활/건강 > 세탁용품 > 빨래판, ID50002040, 55/100% distribution. |
| trademark | 상표 검색 | Hidden; query buttons and “버튼을 누르면 결과가 표시됩니다” placeholder. |
| thumbnails | 대표 이미지 추출 | Hidden; 55 image links. Rights unverified. |

## Settings actually present

| Selector | Observed function/state |
| --- | --- |
| `#nvs-word-cloud-container-settings-btn` | 설정 |
| `#nvs-word-cloud-container-settings-popover` | Settings popover container |
| `input[name="naver-default-tab"]` | 검색 후 보이는 탭: value analysis checked, keywords unchecked |
| `.nvs-toggle-switch[data-key="naver_show_search_volume_keywords"]` | 추출된 키워드; active |
| `.nvs-toggle-switch[data-key="naver_show_search_volume_tags"]` | 추출된 태그 (마누태그/manuTag); active |
| `.nvs-toggle-switch[data-key="naver_show_search_volume_related"]` | 추출된 연관/함께 많이 찾는 검색어; active |
| `.nvs-toggle-switch[data-key="naver_show_product_card_info"]` | 상품별 정보 표시; active |
| `#nvs-word-cloud-container-accumulate-checkbox` | 페이지 이동 시 데이터 누적; checked |
| `#nvs-word-cloud-container-api-customer-id`, `#nvs-word-cloud-container-api-access-license`, `#nvs-word-cloud-container-api-secret-key` | Password fields; collector records IDs only, never values |
| `.nvs-toggle-password-btn[data-target]` | Password visibility controls; no collection action needed |
| `#nvs-word-cloud-container-api-save-btn` | API 설정 저장; disabled |
| `#nvs-word-cloud-container-api-delete-btn` | API 설정 삭제; disabled |
| `#nvs-word-cloud-container-api-reset-all-btn` | 저장 데이터 전체 삭제; destructive, do not use for collection |
| `.nvs-api-link-btn` | API 발급방법 영상 보기 / API 발급 사이트 이동 |
| `#nvs-word-cloud-container-fold-btn` | 내용 닫기 |
| `.nvs-open-settings-notice-btn` | 이용 유의사항 및 면책고지 |
| `#nvs-word-cloud-container-footer-notice-text`, `.nvs-update-notice-close`, `.nvs-version-badge` | Notice/version UI |

## Observed result and action selectors

- Query: `.nvs-qa-subtab-btn[data-target="input"]` (also nlu, terms), data-query-text=빨래판, 검색량 조회; input button disabled. `.nvs-nlu-chip`, `.nvs-terms-chip`, `.nvs-terms-sub-panel`; results `#nvs-word-cloud-container-qa-results-container`. The chip's first child is its word and following children are exact badge labels. The provided badge is terms only.
- Volume rows: `.nvs-qw-table-row[data-word]`, `.nvs-kw-table-row[data-word]`; `.nvs-cell-total-search`, pc-search, mobile-search, total-click, pc-click, mobile-click, total-ctr, pc-ctr, mobile-ctr, comp-idx, pl-avg-depth (each suffix with `.nvs-cell-`). Provided metrics are `-`; keyword occurrence counts such as 51회 are not search volume. Query selection controls `.nvs-qw-table-checkbox`, `.nvs-qw-table-select-all`, `.nvs-qw-copy-selected-btn` (선택 복사).
- Keywords: `.nvs-kw-table-word-text`, `.nvs-kw-table-checkbox[data-word][data-type="kw"]`; `input#nvs-product-name-input` (상품명 단어 추가), `.nvs-product-name-clear` and `.nvs-product-name-copy` disabled.
- Tags: `.nvs-tag-chip[data-word]`; use data-word because child `.nvs-badge` can contain `!`. Related: `.nvs-related-chip[data-word]`. Tooltip may show usage/API notices; neither proves Naver dictionary selectability.
- View controls: `.nvs-kw-view-mode-btn`, `.nvs-tags-view-mode-btn`, `.nvs-rk-view-mode-btn`; `.nvs-chip-section-heading`, `.nvs-chip-section-toolbar`. Hash/separator selectors `.nvs-kw-hash-opt`, `.nvs-kw-sep-opt`, `.nvs-tags-hash-opt`, `.nvs-tags-sep-opt`, `.nvs-rk-hash-opt`, `.nvs-rk-sep-opt`; `.nvs-rk-remove-spaces` unchecked.
- Keyword/tag/related action IDs use prefixes `nvs-word-cloud-container-kw-`, `nvs-word-cloud-container-`, `nvs-word-cloud-container-rk-` respectively, with suffixes random-10-btn, random-20-btn, select-copy-btn, reset-btn, copy-btn, excel-btn. Actual labels: 🎲10개, 🎲20개, 선택복사, 선택초기화, 전체복사, 엑셀복사. Selection copy/reset disabled in supplied DOM. Random controls do not establish relevant quota proof.
- Categories: `.nvs-category-item-card` and `button.nvs-copy-text-btn[data-copy-text]` carrying the path and numeric ID. Keep distribution separate from relevance.
- Trademark: `.nvs-tm-target-btn[data-target="input"]` (also nlu, terms), data-query-text=빨래판, 상표검색; `#nvs-word-cloud-container-tm-results-container`. Result parser unsupported until an actual searched-result DOM is supplied. KIPRIS exact-match notices are not clearance.
- Thumbnails: `.nvs-thumbnail-link[data-url]` with nested img using the same URL, no alt. Supplied hosts include searchad-phinf.pstatic.net and shopping-phinf.pstatic.net. Do not download or reuse merely because listed.

Legacy helper host IDs `#nvs-word-cloud-container-host` and `#nvs-smartstore-seller-tags-host` were not present in this source; they are not asserted as observed selectors. The collector discovers accessible roots generically.
