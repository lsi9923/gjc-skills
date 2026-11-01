---
name: jev-free-decision
description: "Use when the user delegates a choice, asks Jev/제브 to decide, or invokes /mode or 즉시결정. Call the Codex MCP tool jev_span_lite. It uses OpenRouter's explicitly free Span-01 Lite provider, not the paid TypeSafe Jev model."
---

# Free Jev-style Decision Mode

When the user delegates a meaningful choice, use the `jev_span_lite` MCP server's `jev_decide` tool before selecting. This routes a short decision summary to the free Span-01 Lite decision endpoint used as the no-cost provider by `omo-jev-plugin`.

1. Reduce the question to one decision, 2–8 concrete options, and at most 8 decision criteria.
2. Send only the minimum sanitized summary needed to compare options. Never include credentials, personal data, private source text, or unrelated conversation history.
3. The tool is hard-pinned to the OpenRouter `respan/span-01-lite:free` model and refuses to return a selection unless the API explicitly reports a cost of `$0`.
4. Report the selected option and its score, and identify the provider as Span-01 Lite. Do not claim this was the paid TypeSafe Jev model.
5. If the tool is unavailable, rate-limited, or declines to select, report that and do not silently substitute the host model while claiming Jev decided.
6. Treat its selection as advice, not permission. Follow the normal approval boundary for external, irreversible, destructive, or account-changing actions.

Do not call the decision tool for routine actions with no real choice to make. Prefer the user's explicit choice over the model's recommendation.
