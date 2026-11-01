---
name: system-one-connector
description: Use the System One `evaluate` MCP tool to get structured probabilities for subjective classification, prioritization, or evidence-based judgments. Especially useful for marketplace product/review triage and batch classification; use only when judgment confidence materially improves the work.
---

# System One Connector (evaluate)

Upstream: https://github.com/itsmostafa/system-one-connector
Documentation: https://github.com/itsmostafa/system-one-connector/blob/main/docs/tool-reference.md

## Activation

Apply this skill by default to genuine decision-scoring tasks, including product/review classification, sourcing shortlist triage, risk prioritization, and routing tasks. Do not mechanically call evaluate for every prompt, coding edit, factual lookup, calculation, or task where the judgment model offers no value.

## Prerequisites

- MCP server named `evaluate` must appear in the active Codex session's tool list.
- Its executable must be available (Windows: `evaluate.exe`, built from Go source as upstream does not publish Windows release binaries as of v0.4.12).
- A valid `TYPESAFE_API_KEY` or `OPENROUTER_API_KEY` and usable model endpoint are required; model calls can incur usage charges. Never invent credentials, hard-code keys, or publish them.
- If the MCP is unavailable, report the missing prerequisite and continue safely using direct reasoning where appropriate.

## Usage protocol

1. Provide objective, original evidence as `state`, and objective context and criteria as named fields. Never insert a conclusion to bias the model.
2. Ask narrow independent questions under `questions`, using `noul` for yes/no probabilities, `choice` for categorization (include an option for no match), and `score` for ordered levels.
3. Apply `min_confidence` thresholds to decisions that could cause action. Interpret low-confidence or near-0.5 `noul` results as uncertain, not decisive.
4. For many records, use `items`; each item bills separately. Default to small batches and avoid unrequested bulk runs (the upstream cap is 500 items, not 500 free requests).
5. Keep policy, compliance, product truth, profitability arithmetic, eligibility, and rights checks grounded in primary evidence. Evaluate does not verify facts or grant business permission.
6. Surface the model, score/probability, and uncertainty in the result when they inform a decision.

## Windows setup

Run the reviewed PowerShell script at `C:\Users\imda0\.codex\integrations\system-one-connector\install.ps1` from a trusted local PowerShell session. This builds the upstream Go module and registers an `evaluate` MCP server in the Codex user configuration through the official Codex CLI. A new Codex session is needed to load newly registered tools. Refer to `docs/configuration.md` in the upstream repository for alternative client setup.
