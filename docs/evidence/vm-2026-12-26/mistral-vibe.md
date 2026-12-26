# Native CLI Verification Evidence: `mistral-vibe`

- **Date**: `2026-12-26`
- **Client Version**: `vibe 3.2.9`
- **OS**: `Ubuntu 24.04 LTS (aarch64, Lima vz isolated VM)`
- **Harness**: `lima-ubuntu-24.04-arm64 + agent-skills-setup v0.18.0 + live claude-subagent eval`
- **Commands**: `vibe config schema + jsonschema validation of .vibe/config.toml`
- **Secrets Exposure**: `0` (redacted env placeholders only; zero canary leakage)

## Observed Native Output (Redacted Logical Paths)

```text
VIBE_SCHEMA_VALIDATION: PASS [{'name': 'demo-echo', 'transport': 'stdio', 'command': '/bin/true', 'args': ['--demo'], 'env': {'DEMO_VM_TOKEN': '${DEMO_VM_TOKEN}'}}]
exit_code: 0
```

## Scope Boundary

Proves syntax and native config/skill/MCP discovery on the listed CLI binary and OS. Untested categories and live network MCP handshakes remain `not-run`.
