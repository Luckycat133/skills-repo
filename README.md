# Agent Skills Setup

[![CI](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml)
[![CodeQL](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/Luckycat133/skills-repo)](https://github.com/Luckycat133/skills-repo/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+ stdlib](https://img.shields.io/badge/Python-3.11%2B%20stdlib%20only-3776ab.svg)](skills/agent-skills-setup/scripts/migrate_context.py)
[![ClawHub](https://img.shields.io/badge/ClawHub-agent--skills--setup-0ea5e9.svg)](https://clawhub.ai/luckycat133/agent-skills-setup)

[中文](README.zh-CN.md) · [日本語](README.ja-JP.md) · [Español](README.es.md)

<p align="center">
  <img src="docs/assets/demo.gif" alt="agent-skills-setup v0.17.0 live terminal demo: read-only security doctor, zero-leak HMAC diff, and redacted full-file migration in under 300ms total" width="880" />
</p>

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
  (`skills/agent-skills-setup/scripts/migrate_context.py` with PEP 723 metadata and
  sibling `mc_*.py` modules: `mc_fs_safety.py`, `mc_parsers.py`, `mc_mcp_serialize.py`,
  `mc_discovery.py`, `mc_writers.py`, `mc_writers_targets.py`, `mc_writers_sync.py`,
  `mc_workflows.py`, `mc_workflows_ops.py`, `mc_workflows_bundle.py`,
  `mc_rt_bundle_crypto.py`, `mc_rt_bundle_io.py`, `mc_rt_cli.py`,
  `mc_rt_constants.py`, `mc_rt_doc_apply.py`, `mc_rt_doctor.py`,
  `mc_rt_fs_locks.py`, `mc_rt_inventory.py`, `mc_rt_mcp_apply.py`,
  `mc_rt_profiles.py`, `mc_rt_redaction.py`, `mc_rt_rule_apply.py`, and
  `mc_rt_rules_scan.py`). No
  proprietary `.acb` archive engine, signing service, SQLite store, background sync
  daemon, auto-installer, or telemetry.
- **Out-of-Band Secret Transfer (`0700`/`0600` POSIX & Windows Private ACLs)**: By
  default, `migrate_context.py` moves API keys, MCP `env`/`headers`, and `.env*` files
  disk-to-disk using private `0700` directories and `0600` files on POSIX, and verifies
  private ACLs on Windows (refusing shared targets with `unsafe_windows_acl`). It blocks
  silent writes of literal secrets into Git-tracked files, prints **only** variable
  names, `has_secrets`, and 8-char SHA-256 prefixes (`sha256[:8]`) on `stdout` /
  `MIGRATION.md`, and supports `--redact-secrets` to write env placeholders instead.
- **55 Built-In Profiles, 91 Product References & 3 Generic Primitives**: Run
  `inspect --list-profiles` to see the 55 declarative built-in profiles (including
  Claude Code, Cursor, Codex, VS Code, Copilot CLI, Gemini CLI, Antigravity, Windsurf,
  Cline, Kilo Code, Zed, OpenCode, Kiro, Junie, TRAE, Qoder, CodeBuddy, GitLab Duo,
  Rovo Dev, Blackbox, Replit, Zencoder, OpenClaw, Hermes, TRAE Work, JetBrains AI,
  Ona, Codebuff, Amazon Q, Firebase Studio, IBM Bob, Letta Code, and more). The
  [product catalog](skills/agent-skills-setup/references/products.md) routes 91
  standalone per-product references (+ 25 progressive category sub-files, all 91
  reviewed `2026-12-19` via dedicated per-IDE research + independent review,
  including `deepseek-harness`), and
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

The example below installs the latest published stable release
([GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0)). Always
verify the full commit SHA against the official GitHub Releases record before copying the Skill:

```bash
git clone --depth 1 --branch v0.19.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.19.0 &&
  test "$(git -C /tmp/skills-repo-v0.19.0 rev-parse HEAD)" = "11dcc5e576e63d260fd4e77d3419ab606e7bd017" &&
  cp -R /tmp/skills-repo-v0.19.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.19.0
```

**Windows / Release-ZIP alternative**: Download `agent-skills-setup-0.19.0.zip` and
`SHA256SUMS` from [GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0),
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
python3 skills/agent-skills-setup/scripts/migrate_context.py diff --source cursor --target claude-code,codex --workspace . --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same --categories skills,mcp --dry-run
```

10 CLI subcommands are available (`inspect`, `list-profiles`, `diff`, `doctor`, `migrate`, `export-device`,
`import-device`, `patch-mcp`, `sync-skills`, `copy-files`). For clients outside the 55
built-in profiles, compose the 3 generic primitives directly: `sync-skills`,
`patch-mcp`, and `copy-files` (run `migrate_context.py --help` for full syntax and
exit codes `0`/`2`/`3`).

## CI Gate, Pre-Commit, Homebrew & 1-Command `uvx`

Install via Homebrew Tap (macOS / Linux):

```bash
brew install luckycat133/tap/agent-skills-setup
agent-skills-setup doctor --workspace . --scope project --format pretty
```

Or run in 1 command with zero clone or dependencies (`uvx`, available in `v0.17.0+`):

```bash
uvx --from git+https://github.com/Luckycat133/skills-repo@v0.17.0 agent-skills-setup doctor --workspace . --scope project --format pretty
```

Or add the native [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) hook (`v0.17.0+`) to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/Luckycat133/skills-repo
    rev: v0.17.0
    hooks:
      - id: agent-skills-setup-doctor
```

Drop [`action.yml`](action.yml) into any GitHub Actions workflow to fail PRs on dangerous AI IDE configs (`bypassPermissions`, `danger-full-access`, `apiKeyHelper`, unreviewed hooks, hidden Unicode injections, unpinned `npx`/`uvx` MCP servers, `curl|sh` remote shell pipes, or Git-tracked `.env` secrets) and upload SARIF 2.1.0 findings directly to GitHub Code Scanning (`fail-on`, `ignore-code`, and `baseline` inputs require `v0.17.0+`):

```yaml
- uses: Luckycat133/skills-repo@v0.17.0
  with:
    command: doctor
    scope: project
    format: sarif
    output-file: agent-skills-doctor.sarif
    fail-on: error
    # optional: baseline: .agent-skills-baseline.json
```

Human-friendly terminal and PR views are built in (`--format pretty` with millisecond timing, `--format markdown` for PR tables), and `--write-baseline` / `--baseline` / `--ignore-code` let existing repos adopt `doctor` incrementally with zero-secret SHA-256 fingerprints while keeping JSON as the default for agents.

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

- **What `0.17.0` added**: Adds zero-dependency `pyproject.toml` (`uvx` 1-command CLI) and native [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml), read-only `remote_shell_pipe` detection (`curl|sh`, `wget|bash`, `iwr|iex`) across IDE hooks/MCP/`.vscode/tasks.json`, `--fail-on {error,warning}` / `--ignore-code` / zero-secret `--write-baseline` & `--baseline` (and matching `action.yml` inputs), and tighter `_doctor_is_secret_bearing_file` precision so source/doc files like `src/auth.ts` or `tests/test_secrets.py` never false-positive.
- **What `0.19.0` adds**: Fixes false-positive `CLAUDE.md` `@import` deferrals on Markdown code spans/fenced blocks via a linear-time CommonMark scanner, adds deterministic `0600` single-file `.tar.gz` and OpenSSL PBKDF2 AES-256-CBC `.tar.gz.enc` encrypted archives (`--archive`, `--encrypt-passphrase-env`/`--encrypt-passphrase-file`) with anti-tar-slip/anti-gzip-bomb extraction (`--expected-sha256`, `--decrypt-passphrase-*`), adds zero-data-loss automatic pre-import target snapshots (`--pre-backup-dir`), and adds zero-secret self-bootstrapping `HANDOFF-PROMPT.md` descriptors (`--handoff-prompt`).
- **What `0.18.0` adds**: Fixes 3 real client schema mismatches discovered via live Ubuntu VM testing across 10 installed 2026-12-26 AI coding CLIs (Amp flat `"amp.mcpServers"` key, OpenCode `{env:VAR}` redaction syntax, Mistral Vibe `[[mcp_servers]]` TOML array-of-tables), adds verified non-interactive discovery commands to `verification.md`, records 10 real VM-verified client rows in `evals/client-matrix.json` (81 rows remain `not-run`), adds Homebrew Tap install (`brew install luckycat133/tap/agent-skills-setup`), and adds SHA-pinned PyPI OIDC Trusted Publishing (`.github/workflows/publish.yml`) with PEP 639 `pyproject.toml`.
- **Published version**: `0.19.0` ([GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0),
  commit `11dcc5e576e63d260fd4e77d3419ab606e7bd017`). Verify the tag, commit SHA, and
  `SHA256SUMS` on GitHub Releases before installing.
- **What `0.16.0` added**: Human-friendly `--format pretty` (colored terminal output with millisecond timing), `--format markdown` (PR comment tables), and `--format sarif` (SARIF 2.1.0 for GitHub Code Scanning); read-only `doctor` supply-chain & injection checks (`hidden_unicode_text` for Bidi/zero-width/Unicode Tag smuggling in rules/`SKILL.md` and `unpinned_package_exec` for unpinned `npx`/`uvx`/`bunx` MCP servers); reusable composite GitHub Action ([`action.yml`](action.yml)); and live terminal demo (`docs/assets/demo.gif`).
- **What `0.15.1` added**: Deduplicated `malformed_config` detection on audited settings/hook files in `doctor`, JSON-aware URL-query/header secret redaction and `0600`/`0700` private permissions on `plugin_file` and `claude_plugin_registry` restores under `--redact-secrets`, and optimized `SKILL.md` trigger description (`100%` precision & recall across 20 blind trigger queries).
- **What `0.15.0` added**: Process-ephemeral keyed `HMAC-SHA256[:8]` secret fingerprints (resisting offline guessing against low-entropy secrets in stdout/transcripts), strict `SUBKIND_OWNER_PROFILE` enforcement blocking cross-IDE subkind smuggling on import, full secret detection, `--redact-secrets`, `0600` mode, and Git-tracked refusal on Antigravity manifests and plugin registries, plus read-only `doctor` privilege-escalation and lifecycle-hook auditing.
- **What `0.14.3` added**: Full zero-leak MCP & `.env` drift fingerprinting in `diff` (hashes `command`, `args`, `url`, `cwd`, per-key `env`/`headers` digests, `disabled`, timeouts, `tool_allow`/`tool_deny`, and `.env` content digests so endpoint, command, or tool-restriction changes are never missed).
- **What `0.14.2` added**: Strict project-vs-user scope isolation on import (blocks crafted project-scoped bundles from writing global Antigravity settings/plugin registries, Claude plugin registries, scripts, sidecars, or user memory), filename allowlists on Claude settings/plugin registries, and import-side secret stripping on Antigravity plugin registries.
- **What `0.14.1` added**: Optimized `SKILL.md` trigger description (`doctor`/`diff` coverage + negative boundaries, validated via 20-query blind trigger eval & 15/15 behavioral benchmark), strict allowlist on Antigravity `manifests` imports, `--activate-hooks` gate on plugin `hooks.json`, and custom `KEY=...` secret detection + private `0700` enforcement on helper scripts.
- **What `0.14.0` adds**: Defense-in-depth import-side stripping of non-portable hook,
  permission, and helper settings keys (`import-device` / `migrate`), read-only zero-leak
  `doctor` subcommand (`--summary`, `--fail-on-issues` exit `4`), top-level `list-profiles`
  (`[--search]`), removal of unpinned `npx -y` bridge examples, and live official-link
  fixes (`0` broken links across 116 docs).
- **What `0.13.0` added**: 55 built-in declarative profiles (`45 -> 55`: `openclaw`,
  `hermes`, `trae-work`, `jetbrains-ai`, `ona`, `codebuff`, `amazon-q`,
  `firebase-studio`, `ibm-bob`, `letta-code`), 8 CLI subcommands including zero-write,
  zero-context-leak `diff --source <p> --target <p1,p2> [--summary] [--fail-on-drift]`,
  structured cross-IDE hook event mapping preview (`Claude Code` / `Cursor` /
  `Antigravity` / `Kiro`, still strictly inactive by default unless `--activate-hooks`
  is approved), and weekly official-link freshness workflow (`docs-freshness.yml` +
  `scripts/check_doc_links.py`), on top of `0.12.0`'s 91-product `2026-12-19` audit.
- **Evidence boundary**: See [docs/validation-status.md](docs/validation-status.md) for
  verified cross-OS GitHub CI (Ubuntu, macOS-26, Windows + CodeQL) and local deterministic
  results (contract, torture, canary zero-leak, E2E CLI, and reproducible packaging)
  versus pending live native-IDE GUI runtime checks (`evals/client-matrix.json`,
  91 rows currently `not-run`).

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Support](SUPPORT.md) · [Changelog](CHANGELOG.md) · [License (MIT)](LICENSE)
