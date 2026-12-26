# Native CLI Verification Evidence: `kilocode`

- **Date**: `2026-12-26`
- **Client Version**: `7.11.3`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `kilocode debug config ; kilocode debug skill`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
kilocode debug config -> mcp.demo-echo.command=['/bin/true','--demo']
kilocode debug skill -> vm-check-skill ($WORKSPACE/.kilo/skills/vm-check-skill/SKILL.md)
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
