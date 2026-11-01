# Maker UI evidence and B adapter contract

## Scope

This is the strict optional audit contract for `build_registration_evidence.py`, not the default registration path. Use it only when the user explicitly requests a full Maker evidence audit. Its all-panel, native-evidence and marketplace-validation gates must not block the default workflow described in `SKILL.md`.

The collector returns schemaVersion 1, provider `maker_ui`, pageUrl, capturedAt (UTC ISO), query, queryStatus, panels, raw, tabs, settings and issues. It does not return F12 evidence.

For each of `terms`, `intersectionTerms`, `unknownChips`, `categories`, `searchVolumes`, `tags`, `trademarkChecks`, `imageCandidates`, the top-level value is an array and `panels[field].data` must equal it exactly. B's `build_registration_evidence.py` requires `state: observed` for **every** field. Never change unknown to observed merely to pass validation.

| State / availability | Meaning |
| --- | --- |
| observed / available | Supported DOM shape supplied rows; individual values still require review. |
| observed / empty | Supported region was observed with no rows for this field, e.g. no intersectionTerms in the observed terms region. |
| unknown / unsupported | Missing panel, unqueried result, or result shape not yet supported. This blocks analysis promotion. |
| unknown with retained availability | Blocked access or conflicting context invalidates otherwise parsed rows. Raw data is retained for diagnosis. |

An unvisited tab is not automatically empty. A populated hidden panel can supply DOM observations without a click; `tabs[].hidden` records this and does not prove live interaction. Absent/unpopulated result regions remain unknown. Closed shadow roots and iframe documents are not traversed. Open shadow roots are traversed recursively.

Terms are strings. Exact badge text `terms` and `intersectionTerms` are independent: a dual badge contributes to both arrays. Partial labels, unknown labels and malformed chips remain in unknownChips with raw text/badges. B blocks nonempty unknownChips. Query disagreement, duplicate panels and access restriction invalidate all panel states.

Categories contain id, path string and rawText. A displayed 100% distribution is not semantic relevance. Search-volume rows contain word, source, rawText and values keyed by observed metric. Each metric contains raw and state (available/empty/unsupported); `-` is empty, never zero. Tags contain term, source, rawText and tooltip; Maker chips never set dictionarySelectable. Image candidates contain URL and rights=unverified; HTTP(S) only, credentials rejected. Trademark placeholders yield unknown/unsupported with reason `not_checked`; actual trademark result markup has not been supplied, so the collector cannot certify a search or clearance.

## B validation handoff

Use `python scripts/build_registration_evidence.py --help` from this skill folder for the current CLI. Required arguments are `--evidence`, `--facts`, `--expected-query`, `--expected-source-url`, `--out`; optional `--coupang-evidence`, `--validations`, `--max-age-hours`, `--patch-out`, `--plan-out`. Choose new output paths. Do not replace raw inputs with enriched claims. Preserve the original JSON, source and provenance.

The separate validations file uses `{schemaVersion:1, markets:{naver:..., coupang:...}}`. Each market has its own current live envelope (provider `naver_seller_ui` or `coupang_seller_ui`, pageUrl, capturedAt, query equal to the exact candidate title). In each market, `panels` requires these observed data shapes:

| Panel | Data required by B |
| --- | --- |
| finalName | Object: productName exactly candidate title; accepted=true from actual form observation. |
| tags | Ordered array exactly matching candidates; each term selectable=true only after native UI observation. |
| category | Object: nonempty id; path array of at least two nonempty parts; selectable=true, official=true, taxonomyVersion, fullLeafComparison=true supported by recorded comparison. |
| trademarkReview | Object: status=no_observed_conflict, attributed reviewedBy, checkedTerms covering the title and every selected tag; no legal clearance inferred. |

Only after genuine Naver seller dictionary observation and successful validation does B promote dictionarySelectable=true. Keep Naver 10 and Coupang 20 unique relevant terms with platform-native evidence, actual query, artifact path and relevance reason. Naver evidence is only a query seed for Coupang.

B returns blocked or validated_candidate, promotionReady and blockers. registrationReady remains false; publication.not_authorized is intentional. Successful candidate validation is followed by canonical prepare/apply/verify and seller approval, not automatic publication. A fixture with a file URL, eight Maker tags and unqueried trademarks is intentionally insufficient. Consult B's own tests for its validation rules; collector tests do not certify B or live registration.
