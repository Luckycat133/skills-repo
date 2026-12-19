> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> Target channels: Hacker News (`Show HN`) and Reddit (`r/ClaudeAI`, `r/cursor`, `r/ChatGPTCoding`).
> Only publish after Gate C (`v0.11.4` GitHub Release is live) and fill `<RELEASE_URL>` / `<RELEASE_SHA>`.

# Hacker News & Reddit Technical Post Drafts (`v0.11.4`)

---

## Draft A: Show HN

**Title**: Show HN: Agent-skills-setup – Zero-context-leak AI IDE config & secret migration Skill (stdlib Python)

**Body**:
Hi HN,

If you switch between AI coding tools (Cursor, Claude Code, Codex, VS Code Copilot, Windsurf, Cline, Zed, OpenCode, Gemini CLI, Antigravity, etc.) or move to a new laptop, migrating rules, Agent Skills, MCP server definitions, prompts, commands, custom agents, and `.env` / MCP API keys is messy — and asking an AI agent to "copy my MCP config" normally pulls raw API keys straight into LLM prompt context.

`agent-skills-setup` (`v0.11.4`, MIT) is a portable Agent Skill paired with a single zero-dependency Python 3.11+ standard-library helper (`scripts/migrate_context.py`).

Design choices:
- **Zero LLM secret exposure**: The host agent never reads `.env*` or credential-bearing MCP configs. `migrate_context.py` moves values disk-to-disk (`0700`/`0600` on POSIX; verified private ACLs on Windows refusing shared targets with `unsafe_windows_acl`), blocks silent writes into Git-tracked files, and emits only variable names, `has_secrets`, and 8-char SHA-256 prefixes (`sha256[:8]`) on stdout and in `MIGRATION.md`. Pass `--redact-secrets` for env placeholders instead.
- **No platform bloat**: No background daemon, no SQLite state DB, no telemetry, no auto-installer, no proprietary archive format, and no stray `.migration-review/` or default backup folders (rollback backups are opt-in via `--backup-dir`, previews via `--dry-run`).
- **Atomic writes & handoff boundaries**: Partial OS writes are completed before atomic replacement; `export-device` publishes the transfer folder only after all files and the SHA-256 manifest succeed; hooks and lossy configs stay inactive as structured `agent_handoff` JSON items unless `--activate-hooks` is explicitly approved. Chat histories, DBs, caches, OAuth cookies, and trust grants are always excluded.
- **Coverage**: 40 built-in declarative profiles (`inspect --list-profiles`), 90 standalone per-product references in `references/products/`, plus 3 generic primitives (`sync-skills`, `patch-mcp`, `copy-files`).

What is *not* claimed (important):
- Built-in profiles and documented product references are **not** live native GUI IDE runtime certification. Our automated test suite covers contract, torture, canary zero-leak, end-to-end CLI workflows, and reproducible packaging across Linux/macOS/Windows, while the 90-entry live native GUI acceptance queue (`evals/client-matrix.json`) is explicitly tracked as `not-run` in `docs/validation-status.md`.

Repo & verified-SHA install (`v0.11.4`, commit `<RELEASE_SHA>`): <RELEASE_URL>

Curious which cross-IDE pairs or edge cases (glob rule precedence, MCP `cwd`/env syntax, Windows ACLs) bite you most in practice.

---

## Draft B: Reddit (`r/ClaudeAI`, `r/cursor`, `r/ChatGPTCoding`)

**Title**: Open-source Agent Skill to migrate rules, Skills, MCP servers, and `.env` keys between Cursor / Claude Code / Codex / VS Code — without exposing keys to LLM context

**Body**:
I got tired of manually rewriting rules, copying Skill folders, and carefully moving MCP server tokens every time I bounce between Cursor, Claude Code, Codex, and VS Code (or set up a new machine) — and I didn't want my coding agent reading raw API keys into its context window.

We just released `v0.11.4` of `agent-skills-setup` (MIT, zero external dependencies — just Markdown references + one Python 3.11+ stdlib script).

**What it does in one prompt**:
- *"Migrate all my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."*
- *"Migrate my Cursor MCP servers to VS Code, redacting all secrets into env placeholders."*
- *"Export all my AI coding configs and keys into `~/context-transfer` for a new laptop."*

**Safety boundaries**:
- Secrets move disk-to-disk (`0700`/`0600` on macOS/Linux, private ACL check on Windows); stdout only prints variable names + `sha256[:8]` fingerprints.
- Blocks silent literal secret writes into Git-tracked files.
- Always excludes chat histories, transcripts, SQLite/LevelDB DBs, caches, OAuth cookies, and trust grants.
- Hooks are never auto-activated unless you explicitly pass `--activate-hooks`; preview anything with `--dry-run`.

**Honest status**:
- Includes 40 built-in declarative profiles, 90 standalone per-product references, and 3 generic commands (`sync-skills`, `patch-mcp`, `copy-files`).
- Deterministic contract, torture, canary zero-leak, E2E CLI, and packaging tests are automated; live GUI-IDE runtime tests in `evals/client-matrix.json` are still `not-run` and tracked openly in `docs/validation-status.md`.

GitHub Release (pinned commit `<RELEASE_SHA>`): <RELEASE_URL>

Feedback welcome — especially which IDE pair (`A -> B`) you'd like tested on real desktop builds first!
