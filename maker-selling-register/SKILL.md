---
name: maker-selling-register
description: Use Maker Selling Helper UI evidence as the default Naver registration path. Extract the actual maker_ui.json for Naver keyword chips, category and relevant tags; build the title from verified product facts and supported Maker chips, then continue the live seller workflow with essential-field and final-approval checks.
---

# Maker Selling registration

Use this skill with the canonical `naver-coupang-register` skill. This is the default fast path for Naver: Maker UI evidence is primary and never mislabeled as F12. Do not run full registration-evidence audits before filling the seller form.

1. Check the exact product folder and any existing active duplicate. Read only the product facts needed for title, category, price, images, detail page and tags. Do not invent product claims, options, origin or certifications.
2. Read [UI workflow](references/ui-workflow.md). Open the actual Maker UI, confirm its active product query, and extract `maker_ui.json` with visible keyword chips, categories and tags. Build the title from product facts plus supported Maker chips. Accept only a real UI capture (not `file:` fixtures), a query matching the product, and a capture from the current session. Record source `maker_ui`; do not inspect F12 packets.
3. Choose the matching Maker category and 10 unique relevant Naver tags. Read the extracted tag chips (`.nvs-tag-chip`, source `maker_ui_tag_chip`) displayed under the '연관 키워드/태그' tab as primary tag evidence. The extractor does not output a finished product title; build the title from verified product facts and supported Maker chips, starting with `끄롱마제`. If the extracted `tags` array is empty (e.g. extension switch off or compound query), fall back to visible keyword rows (`searchVolumes.word` with source `keywords`) plus factual product copy. Verify each tag during live SmartStore entry and target 10 valid tags without inventing terms or blocking on missing optional tag chips. Replace only rejected or duplicate tags. Do not treat unauthenticated API metric `-` values as real search volume. Search-volume panels, hidden tabs, optional query analysis and unrelated JSON panels are not prerequisites.
4. For Coupang category, enter the product keyword in Wing's live category search and inspect only the top 1-3 suggestions. Choose the matching selectable terminal ID. If none matches, refine the keyword and search once more, then use a bounded fallback: exact-match seller listing ID, previously recorded official ID, or the exact source product's public Coupang path. Verify each candidate with one official lookup/tree walk and the live form. If none verifies, block only Coupang and continue other requested marketplaces; if verified candidates conflict, show them and ask the user to choose. Never download or compare the complete taxonomy.
5. Fill the essential fields directly in the live form: product title, category, sale price, product images, detail page, and relevant tags/search terms. Use additional optional information only when the form actually requires it or the value is immediately available from the trusted product folder/profile. Do not wait for a complete registration JSON.
6. Coupang's 20-term limit is a maximum, not a minimum gate. Use relevant displayed recommendations and factual expressions already available; under-count, native-query saturation and per-term provenance files do not block submission. Never pad with unrelated or unsupported terms.
7. Preserve seller-required and legally required fields. Stop only for an actual live-form required value that cannot be verified, a material product-fact conflict, an invalid category, or a missing essential asset. Do not stop for optional fields, search-volume metrics, or exhaustive audit warnings. `build_registration_evidence.py` is for optional audit/research work, not the default registration gate.
8. Verify the entered essentials from a fresh seller-form snapshot. Present a short confirmation table for all requested products and obtain explicit approval before the final save/register action. Then re-observe the submit control, submit products sequentially, and verify resulting seller/public status.

API-dependent metrics displayed as `-` are unavailable, not zero, and do not block the default route. Keep Maker evidence labeled `maker_ui`; Coupang native-demand proof and per-term provenance are optional optimization, not registration gates. Never fabricate unsupported fields.

Use only the user's product images or assets verified to depict the exact product. Skip KIPRIS lookup for the user's own brand `끄롱마제`; keep any third-party/competitor brand review separate. Missing essential facts or assets, actual seller-required values, or a product-fact conflict can block submission. Missing native search-volume proof, dictionary metadata, optional category audit fields or a fully populated JSON cannot.

## Local verification

From the containing **source worktree** in Git Bash (Node and Python standard libraries only; the installer includes tests and `.cjs` files):

```sh
node --test maker-selling-register/tests/maker_ui_extract.test.cjs
node maker-selling-register/scripts/collect_fixture.cjs '<saved HTML path>' '<output directory>'
```

Inside an installed skill folder, use `node --test tests/maker_ui_extract.test.cjs` and `node scripts/collect_fixture.cjs '<saved HTML path>' '<new output directory>'`. The fixture command saves a raw source copy, checksum, control inventory and JSON marked `fixture_dom` with a `file:` URL. It never opens a browser, runs HTML scripts, downloads images or supplies live platform proof. See the task evidence report for exact executed commands and limitations.
