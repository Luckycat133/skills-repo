> **READY FOR OWNER PUBLISH — NOT POSTED AUTOMATICALLY**
>
> - **Target channels**: Hacker News (`Show HN`) and Reddit (`r/ClaudeAI`, `r/cursor`, `r/ChatGPTCoding`)
> - **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4 (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`)
> - **Verified Assets**: `agent-skills-setup-0.11.4.zip` (`sha256:d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`), `skills-repo-v0.11.4-bundle.zip` (`sha256:b91227f2ab921726978e402838816dfce2087c0ae2dfc44e7b24ec2e99e935f4`), `SHA256SUMS` (`sha256:17af5c0dd20f956c3653cf3a5e5d687c0c3e7a330734327716ba54dc737bc2c1`)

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
- Built-in profiles and documented product references are **not** live native GUI IDE runtime certification. Our automated test suite (184 tests across Ubuntu, macOS-26, and Windows on Python 3.11–3.13 + CodeQL) covers contract, torture, canary zero-leak, end-to-end CLI workflows, and reproducible packaging, while the 90-entry live native GUI acceptance queue (`evals/client-matrix.json`) is explicitly tracked as `not-run` in `docs/validation-status.md`.

Release & verified-SHA install (`v0.11.4`, immutable commit `c9e6bfd93f58baf9275afd354c3fe6d2ec482476`, with `SHA256SUMS`): https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4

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
- Deterministic contract, torture, canary zero-leak, E2E CLI, and reproducible packaging tests passed on Ubuntu, macOS, and Windows CI (`184` tests + CodeQL); live GUI-IDE runtime tests in `evals/client-matrix.json` are still `not-run` and tracked openly in `docs/validation-status.md`.

GitHub Release (pinned commit `c9e6bfd93f58baf9275afd354c3fe6d2ec482476` + `SHA256SUMS`): https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4

Feedback welcome — especially which IDE pair (`A -> B`) you'd like tested on real desktop builds first!
