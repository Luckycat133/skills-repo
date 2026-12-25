# Reddit & Hacker News Launch Copy (`v0.14.0`)

- **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0 (commit `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52`)
- **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup
- **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/61

## Title
Agent Skills Setup v0.14.0: zero-context-leak CLI & Agent Skill to audit (`doctor`), `diff`, and migrate rules, Skills, MCP servers, and `.env` keys across 55 AI coding IDEs/CLIs

## Body
Following up with a major update to `agent-skills-setup` (MIT, single zero-dependency Python 3.11+ stdlib script + 91 audited per-IDE references):

**What changed in v0.12 -> v0.14**:
- **New `doctor` subcommand** (`migrate_context.py doctor --workspace . --fail-on-issues`): read-only, zero-secret-leak audit that catches Git-tracked secrets (excluding `.env.example` templates), broken symlinks, malformed JSON/JSONC/TOML configs, invalid `SKILL.md` folders, overly permissive POSIX `.env` modes (`0644`), and multi-IDE drift hints — never printing raw secret values.
- **New `diff` subcommand** (`--summary`, `--fail-on-drift` exit `3`): zero-write cross-IDE drift comparison using `sha256[:8]` fingerprints and secret variable names only.
- **55 built-in declarative profiles** (+ `list-profiles --search`) covering Claude Code, Cursor, Codex, VS Code, Windsurf, Cline, Antigravity, Kiro, Zed, OpenCode, Gemini CLI, OpenClaw, Hermes, JetBrains AI, Amazon Q, Trae, Qoder, CodeBuddy, and more — backed by a 91-product 2026-12-19 primary-doc audit with `0` broken live links across 116 reference files.
- **Defense-in-depth import security**: `import-device` / `migrate` now re-strip non-portable `hooks`, `permissions`, `bypassPermissions`, `apiKeyHelper`, `autoExecutionPolicy`, `toolPermission`, `approval_policy`, `sandbox_mode`, and `notify` keys on apply so tampered bundles cannot smuggle privilege grants or lifecycle commands.

**Honest verification boundary**:
- `216` deterministic tests passed `13/13` across Ubuntu, macOS-26, Windows (Python 3.11–3.13) + CodeQL, plus isolated real CLI smoke checks (`claude`, `codex`, `dsh`), while the 91-row live native GUI matrix (`evals/client-matrix.json`) remains explicitly marked `not-run`.

GitHub Release (pinned commit `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52` + `SHA256SUMS`): https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0
ClawHub: https://clawhub.ai/Luckycat133/agent-skills-setup
Discussion: https://github.com/Luckycat133/skills-repo/discussions/61
