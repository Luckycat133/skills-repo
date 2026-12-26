# Native CLI Verification Evidence: `cline`

- **Date**: `2026-12-26`
- **Client Version**: `3.0.77`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `CLINE_TRUST_WORKSPACE=1 cline config rules ; CLINE_TRUST_WORKSPACE=1 cline config skills ; CLINE_TRUST_WORKSPACE=1 cline config mcp`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
Enabled rules: style ($WORKSPACE/.cline/rules/style.md), Workspace AGENTS.md
Enabled skills: vm-check-skill ($WORKSPACE/.agents/skills/vm-check-skill/SKILL.md)
Configured MCP servers ($HOME/.cline/data/settings/cline_mcp_settings.json): demo-echo [stdio]
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
