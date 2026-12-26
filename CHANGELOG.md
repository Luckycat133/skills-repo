# Changelog

## [0.19.0] — 2026-12-26

- **Fixed false-positive `CLAUDE.md` export/migration deferral on Markdown code spans**: `rule_deferral` now strips fenced code blocks (` ``` ` / `~~~`) and inline backtick code spans (`` `@AGENTS.md` ``, `` `npm i @scope/pkg` ``) before checking for Claude `@path` imports — matching Claude Code's documented `@import` semantics so real `CLAUDE.md` files mentioning `@` inside code spans export cleanly while genuine unquoted `@docs/policy.md` imports still defer safely.
- **Single-file deterministic archives & OpenSSL PBKDF2 AES-256-CBC encryption (`export-device` / `import-device`)**: Added `--archive <path>`, `--encrypt-passphrase-env <VAR>`, and `--encrypt-passphrase-file <path>` to `export-device` (deterministic `0600` `.tar.gz` or `.tar.gz.enc` encrypted via stdin pipe with zero passphrase exposure in argv/stdout/logs, omitting loose folders when `--output` is unset), and native `.tar.gz`/`.tar.gz.enc` input support with `--expected-sha256`, `--decrypt-passphrase-env`/`--decrypt-passphrase-file`, and strict pre-extraction tar-slip/symlink/hardlink/device/size-limit validation in `import-device`.
- **Automatic zero-data-loss target snapshot before import (`--pre-backup-dir`)**: Added `--pre-backup-dir <dir>` to `import-device` so the destination machine's existing configs for all affected profiles are automatically snapshotted into a `0700`/`0600` verified bundle (`manifest.json` + `MIGRATION.md`) BEFORE modifying any target file.
- **Self-bootstrapping zero-secret handoff descriptor (`--handoff-prompt` / `HANDOFF-PROMPT.md`)**: Added `--handoff-prompt <path>` (and automatic in-bundle `HANDOFF-PROMPT.md`) with zero raw secrets/passphrases, pinned `agent-skills-setup` install commands, exact `archive_sha256`, machine-path portability warnings (item IDs only), and 2-phase `--dry-run` + `--pre-backup-dir` restore instructions.

## [0.18.0] — 2026-12-26

- **Real-VM 10-client native runtime fixes (Ubuntu 24.04 ARM64 Lima lab + live `claude-subagent` eval)**:
  - **Amp (`amp 0.0.1798243262`)**: Fixed `~/.config/amp/settings.json` MCP key path from nested `{"amp": {"mcpServers": ...}}` to native flat dotted key `"/amp.mcpServers"` (`{"amp.mcpServers": ...}`), with legacy nested fallback read so real `amp mcp list` natively discovers migrated servers.
  - **OpenCode (`opencode 1.19.6`)**: Switched redacted MCP `environment`/`headers` placeholders to OpenCode's native `{env:VAR}` syntax (since OpenCode does not substitute shell-style `${VAR}`) and updated placeholder recognition so `{env:VAR}` round-trips without secret misclassification.
  - **Mistral Vibe (`vibe 3.2.9`)**: Implemented native `[[mcp_servers]]` TOML array-of-tables read/write (`mcp_style = "vibe_toml"`, `name`/`transport`/`command`/`args`/`[mcp_servers.env]`/`url`/`[mcp_servers.auth]`) matching `vibe config schema` instead of Codex's `[mcp_servers.<name>]` map.
- **Agent verification UX & real `evals/client-matrix.json` evidence**: Added a verified non-interactive native discovery command cheatsheet in `skills/agent-skills-setup/references/verification.md` (covering `cline config rules|skills|mcp`, `codex` `CODEX_HOME` outside `/tmp`, `gemini` folder trust, `opencode`/`kilocode` `debug config`, `copilot` CLI, `amp`, and `vibe config schema`), and recorded 10 live VM-verified client rows with redacted evidence under `docs/evidence/vm-2026-12-26/` (leaving the remaining 81 desktop GUI / unverified rows honestly `not-run`).
- **Homebrew Tap & PyPI OIDC Trusted Publishing**: Added `.github/workflows/publish.yml` (SHA-pinned OIDC `pypa/gh-action-pypi-publish` with `environment: pypi`), upgraded `pyproject.toml` to PEP 639 (`license = "MIT"`, zero `setuptools` warnings), and documented `brew install luckycat133/tap/agent-skills-setup`.

## [0.17.0] — 2026-12-26

- **Zero-clone 1-command CLI (`pyproject.toml`) & native `pre-commit` hook (`.pre-commit-hooks.yaml`)**: Added zero-dependency PEP 621 packaging (`agent-skills-setup` console script mapped directly to `skills/agent-skills-setup/scripts/migrate_context.py` with zero duplicated code or runtime deps) so teams can run `uvx --from git+https://github.com/Luckycat133/skills-repo@<tag> agent-skills-setup doctor --workspace . --format pretty` or drop `agent-skills-setup-doctor` straight into `.pre-commit-config.yaml`.
- **Remote download-and-execute shell pipe detection (`remote_shell_pipe`)**: Added read-only, zero-secret-echo detection of `curl|sh`, `wget|bash`, PowerShell `iwr|iex`, and `sh -c "$(curl ...)"` / `bash <(curl ...)` patterns across Claude Code/Codex/Antigravity/generic IDE hooks, stdio MCP server commands/args, and workspace `.vscode/tasks.json`.
- **Production CI & incremental adoption controls in `doctor` and `action.yml`**: Added `--fail-on {error,warning}`, repeatable/CSV `--ignore-code`, and deterministic zero-secret SHA-256 baseline workflows (`--write-baseline` / `--baseline`, refusing symlink escapes and path traversal) so existing repos can baseline legacy findings and fail CI only on new regressions; exposed `fail-on`, `ignore-code`, and `baseline` as CodeQL-safe `env:`-bound inputs in `action.yml`.
- **Eliminated `git_tracked_secret` false positives on source/doc files**: Tightened `_doctor_is_secret_bearing_file` so `.py`/`.ts`/`.go`/`.md` source and test files containing words like `auth`, `token`, or `secret` (e.g. `src/auth.ts`, `tests/test_secrets.py`) are no longer misflagged as tracked secret files while `.env*`, private keys (`.pem`/`.key`), and secret-named config/data files remain strictly caught.

## [0.16.0] — 2026-12-26

- **Human-friendly terminal, Markdown & SARIF 2.1.0 output (`--format pretty|markdown|sarif`)**: Kept JSON as the default for agent callers while adding `--format pretty` (aligned ANSI terminal output with real millisecond timing and `--color`/`--no-color`/`NO_COLOR` support), `--format markdown` (ready for PR comments), and `--format sarif` (SARIF 2.1.0 for `doctor` so GitHub Code Scanning ingests findings natively; exits `2` on non-`doctor` subcommands).
- **Supply-chain & invisible prompt-injection audits in `doctor`**: Added read-only `hidden_unicode_text` detection (catches Bidi overrides `U+202A–U+202E`, isolates `U+2066–U+2069`, zero-width stealth chars, and Unicode Tag smuggling `U+E0000–U+E007F` in rules and `SKILL.md` without false-positiving on leading UTF-8 BOM or CJK/emoji) and `unpinned_package_exec` detection (flags unpinned `npx`/`pnpx`/`pnpm dlx`/`bunx`/`uvx`/`pipx run` MCP servers without ever printing env/header secrets).
- **Reusable composite GitHub Action (`action.yml`)**: Added a CodeQL-safe composite GitHub Action (`env:`-bound inputs, SHA-pinned `actions/setup-python`) so repositories can gate PRs on `doctor --fail-on-issues --format sarif` or `diff --fail-on-drift` in 6 lines of YAML.
- **Visual README & live demo asset**: Added badges, CI Action quickstart, and an animated terminal demo (`docs/assets/demo.gif`) captured from real sub-150ms CLI runs.

## [0.15.1] — 2026-12-25

- **`doctor` malformed-config coverage across settings and hooks (`skill-creator` Iteration 3/4)**: `_doctor_check_dangerous_permissions_and_hooks` now emits deduplicated `malformed_config` errors (guarded by `_is_contained_non_symlink`) when parsing broken JSON/JSONC/TOML in Claude Code (`settings.json`, `settings.local.json`), Codex (`config.toml`), Antigravity (`config.json`, `antigravity-cli/settings.json`, plugin `hooks.json`), inline settings hooks (`.gemini/settings.json`), and directory-based hooks (`.github/hooks/*.json`), instead of silently ignoring syntax errors.
- **`plugin_file` JSON secret redaction and `0600` private permissions**: Routed `.json`/`.jsonc` `plugin_file` restores through JSON-aware `_prepare_json_or_resource_bytes` so URL-query API keys and JSON auth headers are redacted under `--redact-secrets`, and propagated `private_mode` through `_write_or_compare_target_bytes` -> `write_managed_file` so secret-origin `plugin_file` and `claude_plugin_registry` files retain `0600`/`0700` POSIX permissions even after redaction while keeping `git_tracked_secret_refusal` keyed on remaining raw secrets.
- **Trigger description optimization (`SKILL.md` <= 1,024 chars)**: Updated frontmatter `description` to cover `doctor` dangerous-permission/credential-helper/lifecycle-hook audits, `--redact-secrets`, target-scoped restore, and the fresh `AGENTS.md`/rules negative boundary (20/20 = 100% precision and 100% recall on blind trigger routing; 233 tests green).

## [0.15.0] — 2026-12-22

- **Per-run ephemeral keyed HMAC-SHA256 secret fingerprints (community security feedback)**: Replaced unkeyed truncated `sha256[:8]` secret fingerprints with process-ephemeral CSPRNG-keyed `HMAC-SHA256[:8]` across `inspect`, `diff` (`"fingerprint_mode": "ephemeral_hmac_sha256"`), `migrate`, and `export-device` so identical secrets still correlate within a run while low-entropy values cannot be offline-guessed from logged stdout or LLM transcripts.
- **Strict subkind-to-profile ownership enforcement (`ClawScan 0.14.3` follow-up)**: Added `SUBKIND_OWNER_PROFILE` enforcement in `cmd_import_device` (`subkind_profile_mismatch`) and `_apply_plugin_or_settings_item` so a crafted bundle claiming one IDE profile (e.g., `codex`) cannot smuggle another IDE's subkind (e.g., `antigravity_config_settings` or `claude_settings`) into another tool's user configuration.
- **Secret scanning, redaction & Git-tracked refusal on manifests and plugin registries**: Routed Antigravity `manifests`, `claude_plugin_registry`, and `antigravity_plugins_registry` restore paths through JSON/text secret detection, `--redact-secrets`, private `0600` POSIX permissions, and Git-tracked secret refusal.
- **Read-only dangerous-permission & hook auditing in `doctor`**: Added `_doctor_check_dangerous_permissions_and_hooks` to flag `bypassPermissions`, external credential helpers, active lifecycle hooks, Codex `approval_policy = "never"` / `danger-full-access`, and Antigravity unrestricted execution policies / plugin `hooks.json` without modifying files or leaking secrets.

## [0.14.3] — 2026-12-20

- **Complete zero-leak MCP & `.env` drift fingerprinting in `diff` (`ClawScan 0.14.2` follow-up)**: Expanded `_inventory_comparable_entries` so `diff` hashes all security- and behavior-relevant MCP fields (`transport`, `command`, `args`, `url`, `cwd`, per-key SHA-256 `env`/`headers` digests, `disabled`, timeouts, `tool_allow`/`tool_deny`, `knob_only`, `stripped_grants`, and secret metadata) plus `.env` content digests without ever printing raw secret values, ensuring changed commands, endpoints, tool restrictions, or rotated credentials always register as `diverged`.

## [0.14.2] — 2026-12-20

- **Strict project-vs-user scope isolation on import (`ClawScan` follow-up hardening)**: Refused tampered bundle manifests that label user-only artifacts (`antigravity_plugins_registry`, `antigravity_config_settings`, `antigravity_cli_settings`, `antigravity_cli_keybindings`, `claude_plugin_registry`, `scripts`, `sidecars`, and non-project `memory`) under `project` scope (`user_scope_entry_marked_project`), added matching defense-in-depth guards in `apply_doc_item_to_target` / `_apply_plugin_or_settings_item`, routed all Antigravity global settings/registry writes through `target_root(dst)`, re-stripped sensitive keys on `antigravity_plugins_registry` import, and enforced filename allowlists for `claude_plugin_registry` (`installed_plugins.json`, `known_marketplaces.json`) and `claude_settings` (`settings.json`, `settings.local.json`).

## [0.14.1] — 2026-12-20

- **Skill trigger description & workflow optimization (`skill-creator` Iteration 1 + 20-query blind eval)**: Expanded `SKILL.md` frontmatter `description` to explicitly cover `doctor` audits, `diff` drift checks, and negative boundaries (20/20 precision & recall on blind trigger eval; 15/15 = 100% pass rate vs 87.8% baseline with 0 LLM secret leaks), and documented running `python3 -B` and running `doctor` first on broken workspaces.
- **ClawScan manifest/plugin hook-bypass & script-secret hardening**: Restricted Antigravity `manifests` imports to the 4 discovery manifests (`skills.json`, `rules.json`, `agents.json`, `plugins.json`), gated plugin `hooks.json` / `hooks/*` behind explicit `--activate-hooks` (`agent_handoff` otherwise), and expanded `_document_text_has_secrets` / `_redact_document_text` to catch custom `export KEY="..."` / `KEY="..."` sensitive assignments in helper scripts so `0700`/`0600` private permissions and `--redact-secrets` always apply.

## [0.14.0] — 2026-12-20

- **Defense-in-depth import settings stripping**: Re-enforced `CLAUDE_STRIP_SETTINGS_KEYS`, `ANTIGRAVITY_STRIP_USER_SETTINGS`, `ANTIGRAVITY_STRIP_CLI_SETTINGS`, and `CODEX_STRIP_SETTINGS_KEYS` during `import-device` / `migrate` apply paths so hand-edited or untrusted bundles cannot smuggle lifecycle `hooks`, `permissions`, `bypassPermissions`, `apiKeyHelper`, `autoExecutionPolicy`, `toolPermission`, `approval_policy`, `sandbox_mode`, `notify`, or `mcp_servers` into target settings (emitting structured warnings and deferring when no portable keys remain).
- **Read-only zero-leak `doctor` & top-level `list-profiles` subcommands**: Added `migrate_context.py doctor` (`--summary`, `--fail-on-issues` exit `4`) to audit Git-tracked secrets, broken symlinks, malformed JSON/JSONC/TOML configs, invalid `SKILL.md` directories, permissive POSIX secret file modes, and multi-IDE drift hints without writing files or exposing secret values; added top-level `list-profiles [--search QUERY]` alongside `inspect --list-profiles`.
- **ClawScan install-mechanism & live official-link fixes**: Replaced unpinned `npx -y` bridge/installer wording in `migrate_context.py`, `references/products/antigravity/mcp.md`, and `references/products/mmx-cli.md` with explicit version-pinned / user-confirmation guidance; hardened `scripts/check_doc_links.py` (skip fenced code blocks and placeholder hosts, fall back to `GET` on `HEAD` `400`/`404`, classify WAF HTTP `567` as `blocked_bot_shield`) and fixed all broken/SSL-mismatched official source links across 7 product references.

## [0.13.0] — 2026-12-20

- **Migration drift preview (`diff`)**: Added the `diff` subcommand (`--summary`, `--fail-on-drift`, zero-context-leak) to preview configuration drift across profiles without exposing secret values.
- **Expanded built-in profiles (`45 -> 55`)**: Added 10 new built-in declarative profiles in `migrate_context.py`.
- **Cross-IDE hook event translation preview**: Added hook event translation previews across `Claude Code`, `Cursor`, `Antigravity`, and `Kiro`.
- **Weekly docs freshness automation**: Added zero-dependency `scripts/check_doc_links.py` (`--offline`, `--live`, `--json`, `--markdown-summary`, `--fail-on-broken`, separating `blocked_bot_shield` 403/429 responses) and `.github/workflows/docs-freshness.yml`.

## [0.12.0] — 2026-12-19

- **Full 91-product documentation refresh & `deepseek-harness`**: Completed a full `2026-12-19` audit across all 91 standalone per-product references (`references/products/<id>.md` + 25 category sub-files) via dedicated per-IDE research and independent review, adding `deepseek-harness` and aligning `evals/client-matrix.json` to 91 honest `not-run` native GUI rows.
- **Expanded built-in declarative profiles (`40 -> 45`)**: Added 5 built-in profiles (`gitlab-duo`, `rovodev`, `blackbox`, `replit`, `zencoder`) in `migrate_context.py`.
- **Profile path & reference updates**: Refreshed built-in profile paths and references for `qoder-cn`, `copilot-cli`, `warp`, and `windsurf`.

## [0.11.5] — 2026-12-19

- **Mixed-key settings conflict consistency (`--strict-conflicts`)**: Re-engineered `_settings_merge_result` for JSON and TOML settings merges so partial restores still add non-conflicting keys while consistently reporting `outcome="conflict"` (exit `3` under `--strict-conflicts`) with clear preview/apply notes across `--dry-run`, initial apply, and repeat runs.
- **Selective device restore (`import-device --categories`)**: Added `--categories` filtering (default `"all"`, validated via `_require_nonempty_csv` and `parse_categories`) to `import-device`, enabling selective restoration of categories (such as `skills,mcp`, `env_secrets`, rules, etc.) from a full-computer transfer folder.
- **Security, tamper & backup test hardening**: Added cross-OS coverage (`tests/test_security_edge_cases.py`) for `--allow-broaden-scope`, `patch-mcp --dst-format`, `import-device` manifest tampering/corruption refusals (`missing_manifest`, `corrupt_manifest`, `duplicate_bundle_path`, `missing_bundle_file`, `path_traversal`), and `BackupManager` symlink/collision/already-exists refusals.
- **Onboarding, CI & release automation**: Added 4-language first-5-minute troubleshooting and Windows Release-ZIP + `SHA256SUMS` install guidance across `README*.md` and `llms-full.txt`; added branch-scoped `concurrency:` cancellation to `.github/workflows/validate.yml`; aligned `SUPPORT.md` and `CONTRIBUTING.md`; dogfooded `scripts/build_release_bundle.py` for Gate C release packaging.

## [0.11.4] — 2026-12-19

> Note: Includes the cumulative changes from `0.11.2` and `0.11.3` (folded into `0.11.4` as the next published release since `v0.11.1`).

- **Native rule identity & atomic device export**: Preserve distinct native rules of the same scope and activation type when their names normalize to the same ID (keeping explicit IDs and coalescing identical copies); use portable filenames for instruction payloads while retaining logical source paths; expose device-transfer directories only after all payloads and the manifest (schema version 1) are written. To recover rules omitted by an older export, re-export the intact source.
- **Migration safety, locking & CLI validation**:
  - Preserve occupied JSON targets in `patch-mcp`, guard `copy-files` against blocked parent paths, deduplicate target aliases (such as `claude` / `Claude-Code`), and prevent repeated quote and backslash escaping during migration.
  - Isolate cross-source rule conflicts (including `model_selected` descriptions) before writing any target file, and restore workspace `.env*` secrets when `import-device --profiles` selects any matching bundle profile.
  - Re-read target MCP configs inside `_locked_target_file` for both TOML and JSON writes, report preserved conflicting keys on partial JSON settings merges, forward `--allow-git-tracked-secrets` in rule writers, and honor `--redact-secrets` on Antigravity JSON settings.
  - Reject whitespace/comma-only CLI selections (`--source`, `--profiles`, `--categories`, `--servers`), emit `deferred` (`server_not_found`) for unknown `patch-mcp --servers`, reject conflicting same-name project+user skills in `sync-skills --scope all` before writing, and include `python3.14` in `_ensure_python_311()`.
- **Packaging & archive hygiene**: Reject case-folding/Unicode-colliding paths and trailing spaces/dots in directory names, abort if source files mutate during zip creation, restore the `0755` executable bit on `migrate_context.py`, and surface a `python3 -B` remediation hint when bytecode caches appear in the Skill tree.
- **Validation, CI & repository governance**:
  - Harden `validate-all.sh` (reject invalid `PYTHON`, fail fast on Skill-tree `__pycache__`, verify non-zero test execution) and run `.github/workflows/validate.yml` on `dev/**` pushes while retiring the obsolete single-branch `codeql-branch.yml` workflow.
  - Remove accidentally tracked `.agent-context-migration/` runtime artifacts and `.claude/skills/` symlinks, ignore `.agent-context-migration/`, align `SECURITY.md` (`agent_handoff` / opt-in `--backup-dir` / Windows ACLs), `SUPPORT.md`, `.github/ISSUE_TEMPLATE/bug_report.yml`, `README*.md`, `llms*.txt`, and `docs/release-checklist.md`, and codify the continuous team operating loop in `docs/team-loop.md`.

## [0.11.3] — Folded into 0.11.4

- Complete partial OS writes before atomically replacing configuration or backup files. Reject zero-progress writes, preserve the previous target on failure, and remove temporary files when replacement fails.

## [0.11.2] — Folded into 0.11.4

- Pin the macOS validation job to the supported macOS 26 image while retaining all five OS/Python combinations and their full checks.

- Scan existing JSON target settings for secrets once per MCP batch, rather than once per added server. Preserve permission checks, unrelated settings, conflicts, redaction and dry-run behavior.

- Windows private writes now verify the directory and temporary file ACLs before writing data. An existing shared target returns `unsafe_windows_acl` and keeps its permissions.

### Antigravity / Claude Code / Codex completeness & 3-way equivalence (2026-11-25)

- The maintainer packager now records Unix permission metadata and orders archive entries consistently across build hosts.
- Updated product discovery in the four READMEs and LLM indexes to use the
  helper's profile list and the per-product catalog. Aligned maintainer guidance
  with the packaging checks for archive contents, reproducibility and size reporting.
- **macOS & CLI ergonomics**: Auto-detect Python 3.11+ or `uv` in `validate-all.sh` and
  add a Python 3.11+ self-bootstrap in `migrate_context.py`; add `inspect --summary`,
  top-level `totals`, optional `--output` on `export-device`, and graceful broken-symlink
  exclusion (using canonical product names without invented shorthand aliases).
- **Complete Antigravity, Claude Code & Codex coverage**:
  - **Antigravity**: Align primary user paths to `~/.gemini/config/` (`AGENTS.md`,
    `rules/*.md`, `skills/`, `agents/`, `workflows/`, `hooks.json`, `mcp_config.json`),
    preserve legacy paths, add plugins + `config.json` registry, discovery manifests,
    scripts, parked sidecars, portable `userSettings`, CLI settings/keybindings,
    `timeoutSeconds`, `enabledTools`, and legacy SSE deferral.
  - **Claude Code**: Add `.claude/settings.local.json` hooks, same-profile `--activate-hooks`
    surgical merge into `settings.json`, portable `settings.json` + `env` out-of-band
    secrets, plugin registries, and workspace-encoded project memory remapping.
  - **Codex**: Add `AGENTS.override.md`, `.codex/agents/` & `$CODEX_HOME/agents/`,
    `hooks.json`, `$CODEX_HOME/scripts/`, parked `.rules` policies, portable `config.toml`
    surgical merge (preserving `approval_policy` & `[mcp_servers]`), and `.system` skip.
- **3-way equivalent migration (`Antigravity <-> Claude Code <-> Codex`)**: Add native
  Antigravity rule `trigger` conversion (`glob`/`model_decision`/`manual`), Antigravity
  `SKILL.md` frontmatter synthesis, workflow <-> command <-> manual Skill mapping, and
  custom agent frontmatter/tool translation across all three IDEs.
- **Standalone 90-IDE references, progressive sub-files & official-doc alignment**:
  - Split all 30 merged family docs into 90 standalone per-IDE reference files
    (`references/products/<id>.md`) plus **25** progressive category sub-files across
    11 major multi-surface IDEs (`references/products/<id>/<topic>.md`) verified against
    official vendor documentation.
  - Aligned `migrate_context.py` with official vendor docs: Antigravity canonical `url`
    (with `serverUrl` read compatibility), Claude Code `CLAUDE_CONFIG_DIR`, VS Code /
    Copilot `.github/hooks` + `.agents/skills`, Windsurf `.devin/` legacy paths, Cline
    `.cline/rules` default + `.clinerules` legacy + `CLINE_MCP_SETTINGS_PATH`, Kiro
    `inclusion: auto` round-trip, Junie `.junie/AGENTS.md` + `.junie/rules` primary &
    `.junie/guidelines.md` legacy, Roo Code unconditional rules without silent glob
    widening, Qoder & Gemini CLI `hooks` in `settings.json`, Augment `.augment/settings.json`,
    Factory Droid `hooks.json` + `.agents/skills`, and OpenCode `.opencode/opencode.json`.
  - Expanded built-in profiles declaratively from 26 to **40** (adding `continue`, `amp`,
    `goose`, `devin`, `warp`, `openhands`, `aider`, `comate`, `minimax-code`,
    `mistral-vibe`, `crush`, `forge`, `codely`, `zcode`), added `inspect --list-profiles`,
    and added the generic out-of-band full-copy `copy-files` primitive alongside
    `sync-skills` and `patch-mcp`.
  - Removed `skills-ref` completely from `validate-all.sh`, `.github/workflows/validate.yml`,
    and active tests/docs, and replaced hardcoded `ALLOWED`/`MAX_PACKAGE_BYTES`/prose-lock
    checks with rule-based package hygiene validation.
- **Zero stray folders, `agent_handoff`, & clean entrypoint**:
  Streamlined `SKILL.md` (<100 lines) and removed default `~/.agent-skills-setup-backups/`
  and `.migration-review/` parking in favor of opt-in `--backup-dir`, `--profiles` filtering
  on `import-device`, and structured `agent_handoff` stdout items for lossy translations.

## [0.11.1]

- Verify the latest stable, reviewed Skill release before use and route credential movements through the pinned migration helper so agents never open raw secret files.
- Keep the Skill descriptor, CLI and documentation entry points on the same version. The device-transfer manifest schema remains 1.

## [0.11.0]

### Workflow, evidence and delivery review (2026-11-14)

- Clarify native CLI use and retired runtime commands without restoring an engine.
- Add Registry v2 interpretation rules: archived policies are evidence to recheck,
  not current write authority; compatibility remains per profile/surface/version.
- Add per-object delivery outcomes and separate syntax/discovery/activation/runtime
  results, preview zero-artifact rules, concurrent-edit checks and private recovery.
- Require checkout/version provenance when reporting local validation; retain older
  logs as user-reported until their source revision and evidence are available.
- Add 10 pending workflow scenarios and 10 structural/rubric regression checks.
  These are not new native-client passes.
- Publish only two additional on-demand Markdown references; no runtime or dependency
  is added and no historical product evidence date is refreshed by this review.

### Agent-First + Zero-Context-Leak Script

- **Agent-First Skill reset**: Retire the standalone `.acb` archive engine, signing/key
  CLI, SQLite transaction store, background sync, and generated compatibility claims;
  preserve historical source in Git history.
- **Zero-context-leak migration helper (`scripts/migrate_context.py`)**: Add a single
  self-contained Python 3.11+ stdlib script (`inspect`, `migrate`, `export-device`,
  `import-device`, `patch-mcp`) that migrates context and `.env`/MCP credentials
  out-of-band on disk (`0700` dirs, `0600` files & private backups, `--redact-secrets`
  option, Git-tracked file protection, zero secret values in `stdout`/`stderr`/`MIGRATION.md`).
- **90-profile progressive catalog**: Route all 87 historical identifiers plus 25 new
  product/profile names across 30 on-demand `references/products/*.md` files with
  concrete paths, container keys, frontmatter fields, and env interpolation guidance.
- **Repository & CI hardening**: Add 44 contract, catalog, torture, canary secret
  zero-leak, E2E workflow, and repo-consistency checks; pin GitHub Actions by SHA;
  enforce `PYTHONUTF8=1` and unmasked single-command CI steps (including separate
  official `skills-ref validate` steps) across Linux, macOS, and Windows.

- Document the lossless OpenCode working-directory migration and explicit deferred
  status for unsupported Zed or unrepresentable entries.

Earlier release history is preserved in
[the historical changelog](docs/history/CHANGELOG-before-agent-first.md).
