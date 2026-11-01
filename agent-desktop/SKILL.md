---
name: agent-desktop
description: Use the agent-desktop CLI to inspect or operate Windows desktop apps through native UI Automation. Load its bundled desktop and Windows guides before acting.
requirements:
  - agent-desktop
---

# agent-desktop

The CLI is installed globally. This is a desktop-control tool, not an agent or MCP server. It returns JSON envelopes; inspect the result before deciding whether an action landed.

## First use

1. Run `agent-desktop status` and verify the platform and accessibility permission.
2. Read `agent-desktop skills get desktop` and `agent-desktop skills get platform`. These guides match the installed binary.
3. Use `agent-desktop <command> --help` for exact syntax.

## Observe, act, verify

- Use `snapshot` or `find` to locate a semantic UI element. Use only a ref from the latest snapshot.
- Prefer headless semantic actions (`click`, `set-value`, `select`, `check`, `uncheck`). Re-snapshot after a UI change and verify the new state.
- Do not use physical input or `--headed` unless the user explicitly asked for it.
- Refs are snapshot-specific; refresh the snapshot after a delay, navigation, focus change, or UI update.
- Inspect `disposition.delivery` and `disposition.retry`. Retry only when `retry` is `safe`; otherwise read the UI state first to avoid duplicate actions.
- Use `wait` for an observable UI condition rather than fixed sleeps.
- In PowerShell, quote refs such as `'@s8f3k2p9:e1'`.

## Available operations

The CLI can read accessibility trees, find and inspect controls, take screenshots, click and fill controls, navigate menus, scroll, manage windows, launch or close applications, and access the clipboard. It can expose private screen contents, so inspect only the app and data relevant to the task.
