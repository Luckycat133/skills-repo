# Native CLI Verification Evidence: `codex`

- **Date**: `2026-12-26`
- **Client Version**: `codex-cli 0.180.0`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `codex mcp list ; codex mcp get demo-echo`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
Name       Command    Args    Env                  Cwd  Status   Auth
demo-echo  /bin/true  --demo  DEMO_VM_TOKEN=*****  -    enabled  Unsupported
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
