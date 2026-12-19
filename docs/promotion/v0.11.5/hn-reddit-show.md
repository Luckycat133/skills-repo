> **REDDIT PUBLISHED LIVE (`2026-12-19`, `r/ChatGPTCoding`) · HACKER NEWS BLOCKED (LOGIN REQUIRED)**
>
> - **Reddit (`r/ChatGPTCoding`) LIVE URL**: https://www.reddit.com/r/ChatGPTCoding/comments/1yolke6/opensource_agent_skill_to_migrate_rules_skills/ (`u/Ink_cat_llm`, flair `Resources And Tips`)
> - **Hacker News (`Show HN`) Status**: `BLOCKED: login required` at `https://news.ycombinator.com/submit` — ready-to-paste copy retained below
> - **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5 (`66290f714dae67766bf13e8b6fb8efe0462c27d0`)
> - **ClawHub (Verified Live `v0.11.5`)**: https://clawhub.ai/luckycat133/skills/agent-skills-setup
> - **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/50
> - **Verified Assets**: `agent-skills-setup-0.11.5.zip` (`sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`), `skills-repo-v0.11.5-bundle.zip` (`sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`), `SHA256SUMS` (`sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`)

# Hacker News & Reddit Technical Post Drafts (`v0.11.5`)

---

## Draft A: Show HN

**Title**: Show HN: Agent-skills-setup – Zero-context-leak AI IDE config & secret migration Skill (stdlib Python)

**Body**:
Hi HN,

If you switch between AI coding tools (Cursor, Claude Code, Codex, VS Code Copilot, Windsurf, Cline, Zed, OpenCode, Gemini CLI, Antigravity, etc.) or move to a new laptop, migrating rules, Agent Skills, MCP server definitions, prompts, commands, custom agents, and `.env` / MCP API keys is messy — and asking an AI agent to "copy my MCP config" normally pulls raw API keys straight into LLM prompt context.

`agent-skills-setup` (`v0.11.5`, MIT) is a portable Agent Skill paired with a single zero-dependency Python 3.11+ standard-library helper (`scripts/migrate_context.py`).

Design choices:
- **Zero LLM secret exposure**: The host agent never reads `.env*` or credential-bearing MCP configs. `migrate_context.py` moves values disk-to-disk (`0700`/`0600` on POSIX; verified private ACLs on Windows refusing shared targets with `unsafe_windows_acl`), blocks silent writes into Git-tracked files, and emits only variable names, `has_secrets`, and 8-char SHA-256 prefixes (`sha256[:8]`) on stdout and in `MIGRATION.md`. Pass `--redact-secrets` for env placeholders instead.
- **No platform bloat**: No background daemon, no SQLite state DB, no telemetry, no auto-installer, no proprietary archive format, and no stray `.migration-review/` or default backup folders (rollback backups are opt-in via `--backup-dir`, previews via `--dry-run`).
- **Atomic writes, selective restores & strict conflict reporting**: Partial OS writes are completed before atomic replacement; `export-device` publishes the transfer folder only after all files and the SHA-256 manifest succeed; `import-device --categories skills,mcp` supports selective restore; mixed-key JSON/TOML settings merges add non-conflicting keys while consistently reporting `conflict` (exit `3` under `--strict-conflicts`); hooks and lossy configs stay inactive as structured `agent_handoff` JSON items unless `--activate-hooks` is explicitly approved. Chat histories, DBs, caches, OAuth cookies, and trust grants are always excluded.
- **Coverage**: 40 built-in declarative profiles (`inspect --list-profiles`), 90 standalone per-product references in `references/products/`, plus 3 generic primitives (`sync-skills`, `patch-mcp`, `copy-files`).

What is *not* claimed (important):
- Built-in profiles and documented product references are **not** live native GUI IDE runtime certification. Our automated test suite (`199` tests covering all 32 CLI flags, canary zero-leak, manifest tamper/backup safety, E2E CLI, and reproducible double-build bundling across Ubuntu, macOS-26, and Windows on Python 3.11–3.13 + CodeQL) passed `13/13`, while the 90-entry live native GUI acceptance queue (`evals/client-matrix.json`) is explicitly tracked as `not-run` in `docs/validation-status.md`.

Release & verified-SHA install (`v0.11.5`, immutable commit `66290f714dae67766bf13e8b6fb8efe0462c27d0`, with `SHA256SUMS` & Windows ZIP): https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
ClawHub listing: https://clawhub.ai/Luckycat133/agent-skills-setup
Release discussion: https://github.com/Luckycat133/skills-repo/discussions/50

Curious which cross-IDE pairs or edge cases (glob rule precedence, MCP `cwd`/env syntax, Windows ACLs) bite you most in practice.

---

## Draft B: Reddit (`r/ClaudeAI`, `r/cursor`, `r/ChatGPTCoding`)

**Title**: Open-source Agent Skill to migrate rules, Skills, MCP servers, and `.env` keys between Cursor / Claude Code / Codex / VS Code — without exposing keys to LLM context

**Body**:
I got tired of manually rewriting rules, copying Skill folders, and carefully moving MCP server tokens every time I bounce between Cursor, Claude Code, Codex, and VS Code (or set up a new machine) — and I didn't want my coding agent reading raw API keys into its context window.

We just released `v0.11.5` of `agent-skills-setup` (MIT, zero external dependencies — just Markdown references + one Python 3.11+ stdlib script).

**What it does in one prompt**:
- *"Migrate all my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."*
- *"Migrate my Cursor MCP servers to VS Code, redacting all secrets into env placeholders."*
- *"Export all my AI coding configs and keys into `~/context-transfer` for a new laptop."* (And restore selectively with `import-device --categories skills,mcp`.)

**Safety boundaries**:
- Secrets move disk-to-disk (`0700`/`0600` on macOS/Linux, private ACL check on Windows); stdout only prints variable names + `sha256[:8]` fingerprints.
- Blocks silent literal secret writes into Git-tracked files.
- Always excludes chat histories, transcripts, SQLite/LevelDB DBs, caches, OAuth cookies, and trust grants.
- Hooks are never auto-activated unless you explicitly pass `--activate-hooks`; preview anything with `--dry-run`.

**Honest status**:
- Includes 40 built-in declarative profiles, 90 standalone per-product references, and 3 generic commands (`sync-skills`, `patch-mcp`, `copy-files`).
- `199` deterministic tests (all 32 CLI flags, canary zero-leak, manifest tamper/backup safety, E2E CLI, and reproducible bundling) passed `13/13` on Ubuntu, macOS, and Windows CI + CodeQL; live GUI-IDE runtime tests in `evals/client-matrix.json` are still `not-run` and tracked openly in `docs/validation-status.md`.

GitHub Release (pinned commit `66290f714dae67766bf13e8b6fb8efe0462c27d0` + `SHA256SUMS` + Windows ZIP): https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
ClawHub: https://clawhub.ai/Luckycat133/agent-skills-setup
Release Discussion: https://github.com/Luckycat133/skills-repo/discussions/50

Feedback welcome — especially which IDE pair (`A -> B`) you'd like tested on real desktop builds first!
