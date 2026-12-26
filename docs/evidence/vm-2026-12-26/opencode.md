# Native CLI Verification Evidence: `opencode`

- **Date**: `2026-12-26`
- **Client Version**: `1.19.6`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `opencode debug config ; opencode debug skill ; opencode mcp list`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
opencode debug config -> mcp.demo-echo.command=['/bin/true','--demo'], environment.DEMO_VM_TOKEN='***'
opencode debug skill -> vm-check-skill ($WORKSPACE/.opencode/skills/vm-check-skill/SKILL.md)
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
