# X / Twitter Launch Post (`v0.14.0`)

- **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0 (commit `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52`)
- **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup
- **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/61

## Post 1 (Main)
Just shipped `agent-skills-setup` v0.14.0 — a zero-dependency stdlib Python Agent Skill to audit, diff, and migrate rules, Skills, MCP servers, hooks, and `.env` keys across 55 built-in AI coding IDE/CLI profiles (91 audited products) without ever exposing secrets to LLM context.

New in v0.14.0:
- `doctor`: read-only security & config health audit (Git-tracked secrets, broken symlinks, malformed JSON/TOML, permissive POSIX secret modes, multi-IDE drift hints)
- `diff`: zero-leak cross-IDE drift comparison (`--fail-on-drift`)
- Defense-in-depth import stripping: blocks tampered bundles from smuggling `hooks`, `permissions`, `bypassPermissions`, or `apiKeyHelper` into target settings
- 216 tests green 13/13 across Ubuntu / macOS / Windows + CodeQL

Release (pinned SHA `cb8035d4dd37`): https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0
ClawHub: https://clawhub.ai/Luckycat133/agent-skills-setup
