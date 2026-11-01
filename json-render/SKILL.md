---
name: json-render
description: Build schema-validated generative user interfaces with vercel-labs/json-render. Apply to dashboard, admin console, data-rich React/Vue/Svelte/Solid apps and MCP Apps when appropriate.
---

# json-render

Read the project framework, existing UI patterns, AGENTS.md, and package versions first. Use json-render when creating or enhancing dynamic, schema-driven UI; do not replace unrelated static UI solely to use this skill.

Official project: https://github.com/vercel-labs/json-render
Official MCP integration: https://github.com/vercel-labs/json-render/tree/main/packages/mcp

1. Define a restricted catalog with typed component props and permitted actions using `@json-render/core` plus the matching renderer schema.
2. Implement corresponding components in a renderer registry, reusing the host project's visual design system and accessibility conventions.
3. Validate and render the flat `{ root, elements }` spec; reject unknown components or actions.
4. For React, prefer `@json-render/react` and optionally `@json-render/shadcn` when it matches the project's stack. For other frameworks use their matching supported packages.
5. To expose an interactive MCP App, use `@json-render/mcp` and `@modelcontextprotocol/sdk`; serve a bundled single-file HTML UI resource and connect the server via stdio.
6. Respect the current host project's dependencies and Node engine requirements; upstream monorepo requires Node >=24 and pnpm >=11 as of October 2026.
7. Verify that the spec validates, renders, and the MCP server can be listed and invoked by its host. Never claim that a client can display MCP Apps without checking support.

For examples consult the upstream README and package-specific README files before implementation.
