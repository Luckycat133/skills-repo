# Native CLI Verification Evidence: `qwen-code`

- **Date**: `2026-12-26`
- **Client Version**: `0.31.1`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `qwen mcp list`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
Configured MCP servers:
  demo-echo: /bin/true --demo (stdio) - Pending approval
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
