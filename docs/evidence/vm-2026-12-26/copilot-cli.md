# Native CLI Verification Evidence: `copilot-cli`

- **Date**: `2026-12-26`
- **Client Version**: `GitHub Copilot CLI 1.0.129`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `copilot mcp list ; copilot skill list ; copilot instruction list`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
User servers: demo-echo (local)
Project skills: vm-check-skill - Deterministic VM verification skill for native discovery testing.
Repository instructions: .github/copilot-instructions.md
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
