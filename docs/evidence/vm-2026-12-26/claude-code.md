# Native CLI Verification Evidence: `claude-code`

- **Date**: `2026-12-26`
- **Client Version**: `2.1.358 (Claude Code)`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `claude mcp list`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
demo-echo: /bin/true --demo - Pending approval (run `claude` here and approve when asked)
[Warning] [demo-echo] mcpServers.demo-echo: Missing environment variables: DEMO_VM_TOKEN
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
