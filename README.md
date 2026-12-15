# Agent Skills Setup

[中文](README.zh-CN.md) · [日本語](README.ja-JP.md) · [Español](README.es.md)

`agent-skills-setup` is a portable [Agent Skill](https://agentskills.io/specification)
for existing AI coding agents. It helps an agent migrate, convert, sync, or transfer
rules/instructions, Agent Skills, MCP server definitions, prompts, slash commands,
custom agents, hooks, workflows, authored memory, and API keys / `.env` secrets across
AI coding IDEs, CLIs, and computers — **without exposing raw secret values to LLM
prompt context**.

## Architecture & Zero-Context-Leak Design

- **Agent-First + Self-Contained Stdlib Helper**: Ships concise instructions
  (`SKILL.md`), progressive references (`references/`), templates (`assets/`), and a
  single zero-dependency Python 3.11+ stdlib script
  (`skills/agent-skills-setup/scripts/migrate_context.py` with PEP 723 metadata). No
  proprietary `.acb` archive engine, signing service, SQLite store, background sync
  daemon, auto-installer, or telemetry.
- **Out-of-Band `0700`/`0600` Secret Transfer**: By default, `migrate_context.py` moves
  API keys, MCP `env`/`headers`, and `.env*` files disk-to-disk in `0600` mode (`0700`
  private directories and backups), guards Git-tracked files against silent secret
  leaks, and prints **only** variable names, `has_secrets`, and 8-char SHA-256 prefixes
  (`sha256[:8]`) on `stdout`. Pass `--redact-secrets` whenever you want placeholders
  instead of copying keys.
- **Profiles and product references**: Run `inspect --list-profiles` for the helper's
  built-in profiles. The [product index](skills/agent-skills-setup/references/products.md)
  routes the source and target to their own references, including category guides
  for rules, hooks and MCP. Native client checks are tracked separately.
- **Full Copy Default & Zero Stray Dirs**: Copies complete files/folders by value (never
  creates symlinks unless requested), enforces strict `--source`/`--target`/`--profiles`
  boundaries, creates no default backup or `.migration-review/` folders, and emits
  structured `agent_handoff` items when lossy config files need semantic adaptation.

## Install

Copy `skills/agent-skills-setup/` into your agent's documented Skills directory
(for example `.agents/skills/agent-skills-setup`, `.claude/skills/agent-skills-setup`,
or `.cursor/skills/agent-skills-setup`):

The example installs the reviewed v0.11.1 release. Check its full commit SHA against the official release record before copying the Skill.

```bash
git clone --depth 1 --branch v0.11.1 https://github.com/Luckycat133/skills-repo.git &&
  test "$(git -C skills-repo rev-parse HEAD)" = "0d8449810fe0fd857598840258aecc73e7c604f6" &&
  cp -R skills-repo/skills/agent-skills-setup /path/to/your-skills-dir/agent-skills-setup
```

Only `skills/agent-skills-setup/` is distributed to end users (`dev/`, `evals/`,
`docs/`, and `tests/` stay repository-only).

## Single-Sentence Usage Examples

Ask your host agent in natural language:

- *"Migrate all my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."*
- *"Migrate my Cursor MCP servers to VS Code, but redact all secrets into env placeholders."*
- *"I'm changing computers — export all my AI coding configs and keys into `~/context-transfer`."*
- *"Restore `~/context-transfer` onto this new computer."*

Or run the deterministic helper directly (`--dry-run` previews with zero writes):

```bash
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --workspace . --profiles antigravity,claude-code,codex --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source antigravity --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
```

## Validation & Current Status

```bash
bash validate-all.sh
```

See [docs/validation-status.md](docs/validation-status.md) for what has been verified
locally (unit, torture, canary zero-leak, end-to-end CLI workflows, and `package_skill.py`)
versus pending live native-IDE runtime checks (`evals/client-matrix.json`). Candidate version
`0.11.4` is unpublished. Transfers preserve distinct native rules that share a normalized name,
use portable bundle names, and leave no partial bundle at the destination on a write failure.

The refactor-branch CodeQL workflow saves Python and Actions SARIF as run artifacts
for explicit findings review; a successful run does not mean zero findings or a
Security-tab upload. GitHub default setup continues to cover `main` independently.

## License

[MIT](LICENSE)
