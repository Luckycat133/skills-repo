# Native CLI Verification Evidence: `amp`

- **Date**: `2026-12-26`
- **Client Version**: `0.0.1798243262-g8aed29`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `amp mcp list`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
Global ~/.config/amp/settings.json
  demo-echo  command  /bin/true --demo
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
