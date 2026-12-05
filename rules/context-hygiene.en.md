## Context Hygiene (Zero Quality Loss)

- **Clean task boundaries**: When starting an unrelated task or moving across phases (design -> build -> verify), write key decisions, changed files, and next steps to a short handoff note and start a fresh session instead of forcing mid-task compaction.
- **Minimize call count (N)**: Read related files in parallel and batch build, lint, and test commands together where practical.
- **Targeted reads & log isolation**: Search (`rg`) first, read only the needed line range, and redirect long test/build output to `/tmp/*.log` to inspect only error summaries.
- **Subagent discipline**: Delegate only for parallel work, broad exploration, or independent verification; return only concise conclusions, file paths, and line ranges.
- **Protect the cache prefix**: Never change rules, MCP servers, tools, or model tier mid-session.
- **Quality first**: Never skip verification, downgrade models, reduce reasoning effort, or omit details to save tokens.
