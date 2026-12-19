# Agent Skills Setup

[中文](README.zh-CN.md) · [日本語](README.ja-JP.md) · [Español](README.es.md)

`agent-skills-setup` is a portable [Agent Skill](https://agentskills.io/specification)
for existing AI coding agents. It helps an agent migrate, convert, sync, or transfer
rules/instructions, Agent Skills, MCP server definitions, prompts, slash commands,
workflows, custom agents, hooks, authored memory, and API keys / `.env` secrets across
AI coding IDEs, CLIs, and computers — **without exposing raw secret values to LLM
prompt context**.

## What It Migrates vs. What It Never Touches

| Migrates / Transfers (Scoped & Explicit) | Always Excluded (Never Copied) |
| --- | --- |
| Rules & instructions (`AGENTS.md`, `CLAUDE.md`, `.cursor/rules`, etc.), Agent Skills (`SKILL.md` folders), MCP server definitions (`JSON`/`JSONC`/`TOML`), prompts, slash commands, workflows, custom agents, hooks (inactive `agent_handoff` by default), authored memory, portable settings, and `.env*` / MCP secrets (out-of-band or `--redact-secrets`) | Chat histories & session transcripts, SQLite/LevelDB databases, vector indexes, caches, OAuth/session cookies, approval & trust grants, and broken symlinks |

## Architecture & Zero-Context-Leak Design

- **Agent-First + Self-Contained Stdlib Helper**: Ships concise instructions
  (`SKILL.md`), progressive references (`references/`), templates (`assets/`), and a
  single zero-dependency Python 3.11+ stdlib script
  (`skills/agent-skills-setup/scripts/migrate_context.py` with PEP 723 metadata). No
  proprietary `.acb` archive engine, signing service, SQLite store, background sync
  daemon, auto-installer, or telemetry.
- **Out-of-Band Secret Transfer (`0700`/`0600` POSIX & Windows Private ACLs)**: By
  default, `migrate_context.py` moves API keys, MCP `env`/`headers`, and `.env*` files
  disk-to-disk using private `0700` directories and `0600` files on POSIX, and verifies
  private ACLs on Windows (refusing shared targets with `unsafe_windows_acl`). It blocks
  silent writes of literal secrets into Git-tracked files, prints **only** variable
  names, `has_secrets`, and 8-char SHA-256 prefixes (`sha256[:8]`) on `stdout` /
  `MIGRATION.md`, and supports `--redact-secrets` to write env placeholders instead.
- **40 Built-In Profiles, 90 Product References & 3 Generic Primitives**: Run
  `inspect --list-profiles` to see the 40 declarative built-in profiles (including
  Claude Code, Cursor, Codex, VS Code, Copilot CLI, Gemini CLI, Antigravity, Windsurf,
  Cline, Kilo Code, Zed, OpenCode, Kiro, Junie, TRAE, Qoder, CodeBuddy, and more). The
  [product catalog](skills/agent-skills-setup/references/products.md) routes 90
  standalone per-product references (+ 25 progressive category sub-files), and
  `sync-skills`, `patch-mcp`, and `copy-files` cover every other cataloged or unlisted
  tool. **Cataloged or built-in does not mean live native-IDE runtime certification.**
- **Full Copy Default & Zero Stray Directories**: Copies complete files and folders by
  value (never creates symlinks unless explicitly requested), enforces strict
  `--source`/`--target`/`--profiles` isolation, creates no default backup or
  `.migration-review/` folders (pass `--backup-dir <dir>` to opt in to private rollback
  backups), and returns structured `agent_handoff` items in `stdout` JSON for hooks and
  lossy configs (compatible hooks activate only with explicit `--activate-hooks`).

## Install

Install **only** `skills/agent-skills-setup/` into your host agent's documented Skills
directory (for example `.claude/skills/agent-skills-setup`,
`.cursor/skills/agent-skills-setup`, or `.agents/skills/agent-skills-setup`). Repository
directories `dev/`, `evals/`, `docs/`, and `tests/` stay repository-only.

The pinned example below installs verified release
([**`v0.11.4`**](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4); check
[GitHub Releases](https://github.com/Luckycat133/skills-repo/releases) for the latest tag
and commit SHA, and always verify the full SHA before copying the Skill):

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.4 &&
  test "$(git -C /tmp/skills-repo-v0.11.4 rev-parse HEAD)" = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476" &&
  cp -R /tmp/skills-repo-v0.11.4/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.4
```

**Windows / Release-ZIP alternative**: Download `agent-skills-setup-<ver>.zip` and
`SHA256SUMS` from [GitHub Releases](https://github.com/Luckycat133/skills-repo/releases),
verify the digest with `Get-FileHash -Algorithm SHA256` (PowerShell) or `sha256sum -c`,
and extract `agent-skills-setup/` into your client's Skills directory.

Replace `.agents/skills/agent-skills-setup` with your client's Skills directory (such as
`~/.claude/skills/agent-skills-setup` or `.cursor/skills/agent-skills-setup`).

## Usage

### Single-Sentence Prompts (via Your Host Agent)

- *"Migrate all my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."*
- *"Migrate my Cursor MCP servers to VS Code, but redact all secrets into env placeholders."*
- *"I'm changing computers — export all my AI coding configs and keys into `~/context-transfer`."*
- *"Restore `~/context-transfer` onto this new computer."*

### Direct CLI (`migrate_context.py`)

Use `--dry-run` to preview any operation with zero filesystem writes:

```bash
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --list-profiles
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --workspace . --profiles cursor,claude-code,codex --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same --categories skills,mcp --dry-run
```

For clients outside the 40 built-in profiles, compose the 3 generic primitives directly:
`sync-skills`, `patch-mcp`, and `copy-files` (run `migrate_context.py --help` for full
syntax and exit codes `0`/`2`/`3`).

## Troubleshooting & Safety Refusals

| Symptom / Code | Cause & Safe Fix |
| --- | --- |
| Exit `2`: Git-tracked secret refusal | Target file is tracked in Git. Pass `--redact-secrets`, migrate to `--scope user`, or untrack + add it to `.gitignore` (`--allow-git-tracked-secrets` only if intentional). |
| Exit `2`: `unsafe_windows_acl` | Windows target directory or file allows non-owner/shared access. Use a private user directory or restrict ACLs (`icacls <dir> /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"`). |
| Hooks listed as `agent_handoff` | Executable hooks stay inactive by default for safety. Review the source hooks first, then re-run with `--activate-hooks` for compatible targets. |
| Python `< 3.11` (e.g., macOS `/usr/bin/python3` 3.9) | `migrate_context.py` requires Python 3.11+ stdlib (`tomllib`). Run via `uv run --python 3.12 python ...` or install Homebrew `python@3.12`. |
| Want only specific items from a device backup | Pass `--categories skills,mcp` (or `rules`, `agents`, `commands`, `workflows`, `hooks`, `memory`, `settings`, `secrets`) on `import-device`. |

## Validation & Current Status

```bash
bash validate-all.sh
```

- **Source version**: `0.11.5` (pinned install example above references verified
  [`v0.11.4`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4), commit
  `c9e6bfd93f58baf9275afd354c3fe6d2ec482476`; check
  [GitHub Releases](https://github.com/Luckycat133/skills-repo/releases) for the latest
  tag, commit SHA, and `SHA256SUMS` before installing).
- **What `0.11.5` adds**: Consistent `conflict` reporting (and exit `3` under
  `--strict-conflicts`) on mixed-key JSON/TOML settings restores across preview, apply,
  and repeat runs, plus `--categories` selective filtering on `import-device`, on top of
  `0.11.4`'s 40 built-in profiles, 90 standalone references, Windows private ACL
  verification, atomic config/bundle writes, and native rule identity preservation.
- **Evidence boundary**: See [docs/validation-status.md](docs/validation-status.md) for
  verified cross-OS GitHub CI (Ubuntu, macOS-26, Windows + CodeQL) and local deterministic
  results (contract, torture, canary zero-leak, E2E CLI, and reproducible packaging)
  versus pending live native-IDE GUI runtime checks (`evals/client-matrix.json`,
  currently `not-run`).

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md) · [License (MIT)](LICENSE)
