# Validation status — agent-first documentation update

Research date: 2026-11-07 (full 91-product audit & independent review: 2026-12-19). Agent-first baseline:
`2a65abed5cd0e80aeca2413dd1d183c01deabf42`.
Current source version: `0.12.0` (45 built-in profiles, 91 standalone product references including `deepseek-harness`). The checks below are historical evidence snapshots, not a validation run for this version or a native-client certification.

| Level | Status |
| --- | --- |
| Local package/link/contract/catalog checks | PASS in Linux sandbox; 22 unittest checks |
| Example JSON/TOML and scope/content checks | PASS for recorded deterministic fixture expectations |
| Documentation coverage | All 87 historical identifiers routed; 90 profile/category records, 30 family references, 25 additional names/profiles/aliases |
| Primary-source references | 280 unique URLs attached to relevant sections; links are evidence for described subsets, not a complete schema/runtime certification |
| Official Agent Skills validator | Required in CI; not installed in local sandbox |
| Actual host agent runs | NOT RUN; 15 original + 21 additional cases await execution |
| Native IDE discovery/activation | NOT RUN; 90-entry client queue prepared |
| Native Windows, WSL and remote behavior | NOT RUN |
| Marketplace publication/download verification | NOT RUN; not part of this edit |

The documentation snapshot and test scenarios remain historical inputs. Record new
real runs in `evals/client-matrix.json` with installed version, harness, OS, category
results and redacted evidence files. Do not relabel research as a native-client pass.
The queue validation accepts recorded passes/failures only with that evidence;
unavailable environments require a block reason rather than a fabricated success.

See [evaluation](../evals/README.md),
[catalog ledger](research/catalog-2026-11-07.json), and
[developer procedure](../dev/skills/maintain-agent-skills-setup/references/client-tests.md).
A green structural test proves internal consistency, not the behavior of all clients.

## 2026-11-14 workflow-contract review (separate evidence)

The table above records the earlier research snapshot; it is not a fresh local run.
Reviewed main `4f7b343ac0e909119ecc07efe1e98ec219136b11` has no migration runtime.
The user's local 52-check/IDE-mapping/transaction-suite statement is user-reported
until its exact checkout and log are associated with it. No local edits were discarded.

This update adds 10 structural/rubric checks (passed locally on the changed-file set)
and 10 pending host-agent scenarios in `evals/workflow-cases.json`. Full-checkout
validation belongs to the new PR's exact CI head or the user's recorded local run;
no native-client queue entry was promoted. See
[review scope and reproduction](reviews/2026-11-14-workflow-review.md).


## 0.11.0 helper scope

- **Native IDE / GUI runtime loading (`evals/client-matrix.json`)**: `not-run` in this
  headless Linux container. Structural/parser/script tests prove generated file syntax,
  permissions, and zero secret leakage, **not** that a closed-source desktop GUI IDE
  (Cursor GUI, Windsurf Desktop, Xcode 27, Android Studio, JetBrains IDE, Claude
  Desktop, Warp Desktop, TRAE, Qoder, etc.) loaded and activated the object in a live
  UI session.
- **Unverified vendor schemas (`discovery-required`)**: `iflycode`, `raccoon-ai`,
  `vecli`/`ark-cli`, International `trae`, `pearai`, `coder-xum`, and `claude-desktop`
  remain explicitly marked `discovery-required` / `not-run` until inspected on real
  installed builds.
- **Live MCP network handshakes & OAuth re-binding**: Intentionally not executed during
  migration or automated tests.

## 0.11.4 local verification snapshot (2026-12-19)

Branch: `dev/2026-12-15` (Cycle 1 + ported PR `#45` rule-index regression tests on top of `eb6376e68ffc54fe5f2056ea36105dfc7a3f8e05`).
Host: macOS (`Darwin 27.3.0 arm64`), Python `3.12.15` (via `validate-all.sh`).
This records local offline verification of `0.11.4`; it is **not** a native IDE/GUI certification or cross-OS CI pass.

| Check | Status | Evidence / Scope |
| --- | --- | --- |
| `bash validate-all.sh` (unittest + CLI `--help` + `package_skill.py`) | PASS (local macOS) | Exit `0`; 184 offline unittest checks (`0` failures, `0` errors, `1` expected APFS case-insensitivity skip on `test_packaging_cli_stops_before_writing_a_colliding_reference_archive`) |
| Zero-leak secret & security suites (`test_zero_leak_secrets.py`, `test_migrate_torture.py`, `test_migration_review_safety.py`, `test_cycle1_regressions.py`) | PASS (local macOS) | Covers `inspect`, `migrate`, `export-device`, `import-device`, `patch-mcp`, `sync-skills`, `copy-files`; POSIX `0700`/`0600`, Git-tracked secret refusal, `--redact-secrets`, cross-source rule conflict isolation, locked MCP reads, and subset `.env*` restore |
| Reproducible Skill packaging (`scripts/package_skill.py`) | PASS (local macOS) | Back-to-back builds match SHA-256 `d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d` (`129` entries, `168,415` bytes, `0755` script mode, zero `dev/`/`evals/`/`docs/`/`tests/`/`__pycache__`) |
| Repository hygiene & doc/version parity (`test_skill_contract.py`, `test_validation_ci.py`) | PASS (local macOS) | Zero tracked `.agent-context-migration/` or backup artifacts, zero broken symlinks, `100755` script mode, `0.11.4` parity across `SKILL.md`, `migrate_context.py`, `CHANGELOG.md`, `llms*.txt`, 4 `README*.md`, and release/validation docs |
| GitHub Actions 5-job OS/Python CI matrix (`ubuntu-latest` 3.11/3.12/3.13, `macos-26` 3.12, `windows-latest` 3.12) | NOT RUN | Awaits push/PR trigger on exact commit head |
| Official `skills-ref` validator | NOT RUN | Not installed locally and not run in offline suite |
| Live host-agent behavior evals (`evals/cases.json` 15, `evals/catalog-cases.json` 21, `evals/workflow-cases.json` 10) | NOT RUN | All 46 cases remain `behavior-not-run` / `not-run` (only deterministic script-fixture subsets are exercised in `tests/test_e2e_workflows.py`) |
| Native IDE/GUI discovery & activation (`evals/client-matrix.json`, 90 rows) | NOT RUN | All 90 entries remain `not-run` |
| Native Windows, WSL, remote hosts & marketplace publication | NOT RUN | No live Windows/WSL execution or external publication performed |

## v0.11.4 Cross-OS CI & Local CLI Probe Snapshot (2026-12-19)

Published release tag: `v0.11.4` (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`, squash-merged via PR `#46` from verified head `747e5cc`).

| Check | Status | Evidence / Scope |
| --- | --- | --- |
| GitHub Actions 5-job OS/Python CI matrix (`Validate skills` on PR `#46` @ `747e5cc`) | PASS (13/13 checks incl. CodeQL) | `Validate (ubuntu-latest)` (`3.12`), `Validate (macos-26)` (`3.12`), `Validate (windows-latest)` (`3.12`), `Validate python matrix (py3.11)`, `Validate python matrix (py3.13)` + `CodeQL / Analyze (actions, python)` all green (`184` offline checks at release tag; `191` offline checks on Cycle 2 branch including `scripts/build_release_bundle.py`, Windows stamp regression, and pinned-SHA parity tests) |
| GitHub Release `v0.11.4` deterministic 3-asset double-build | PASS | `agent-skills-setup-0.11.4.zip` (`d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`), `skills-repo-v0.11.4-bundle.zip` (`b91227f2ab921726978e402838816dfce2087c0ae2dfc44e7b24ec2e99e935f4`), `SHA256SUMS` (`17af5c0dd20f956c3653cf3a5e5d687c0c3e7a330734327716ba54dc737bc2c1`) matched byte-for-byte across two isolated builds |
| Safe offline CLI probe — `claude-code` (`claude 2.1.346`, macOS arm64) | PARTIAL DISCOVERY PASS (project `.mcp.json` only) | In an isolated empty `HOME` / `CLAUDE_CONFIG_DIR` / untrusted temp workspace, `migrate_context.py` migrated `.cursor/mcp.json` -> `.mcp.json` and `claude mcp list` exited `0`, natively discovering `offline-probe: /usr/bin/false --inert - ⏸ Pending approval` without connecting or executing. Full 11-category / 7-check live activation remains `NOT RUN` |
| Safe offline CLI probe — `trae-cn` (`1.107.1` / `Trae CN 3.4.25`, macOS arm64) | CLI LAUNCHER ONLY (native discovery `NOT RUN`) | `trae-cn --help` exposes VS Code GUI launcher flags (`--diff`, `--merge`, `--user-data-dir`, `--profile`) with no headless skill/rule/MCP inspector; full discovery requires live GUI launch |
| Official `skills-ref` validator | NOT RUN | Not installed locally or in CI |
| Live host-agent behavior evals (`evals/cases.json` 15, `evals/catalog-cases.json` 21, `evals/workflow-cases.json` 10) | NOT RUN | All 46 cases remain `behavior-not-run` / `not-run` |
| Full native IDE/GUI acceptance queue (`evals/client-matrix.json`, 90 rows) | NOT RUN | All 90 rows remain `not-run` until full 11-category / 7-check evidence is recorded |
| Native WSL/remote & external marketplace uploads | NOT RUN | Not executed |

## v0.11.5 Cross-OS CI & Release Verification Snapshot (2026-12-19)

Published release tag: `v0.11.5` (`66290f714dae67766bf13e8b6fb8efe0462c27d0`, squash-merged via PR `#48` from verified head `f061218`).

| Check | Status | Evidence / Scope |
| --- | --- | --- |
| GitHub Actions 5-job OS/Python CI matrix (`Validate skills` on PR `#48` @ `f061218`) | PASS (first-shot 13/13 checks incl. CodeQL) | `Validate (ubuntu-latest)` (`3.12`), `Validate (macos-26)` (`3.12`), `Validate (windows-latest)` (`3.12`), `Validate python matrix (py3.11)`, `Validate python matrix (py3.13)` + `CodeQL / Analyze (actions, python)` all green (`199` offline unittest checks covering all 32 CLI flags, mixed-key JSON/TOML `--strict-conflicts`, `import-device --categories`, manifest tampering matrix, `BackupManager` guards, and `scripts/build_release_bundle.py`) |
| GitHub Release `v0.11.5` deterministic 3-asset double-build (`scripts/build_release_bundle.py`) | PASS | `agent-skills-setup-0.11.5.zip` (`8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`, `168,706` bytes, `129` Skill files, `0755` script mode), `skills-repo-v0.11.5-bundle.zip` (`f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`, `131` inner checksums), `SHA256SUMS` (`3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`) matched byte-for-byte across two isolated builds with zero credential markers |
| Official `skills-ref` validator | NOT RUN | Not installed locally or in CI |
| Live host-agent behavior evals (`evals/cases.json` 15, `evals/catalog-cases.json` 21, `evals/workflow-cases.json` 10) | NOT RUN | All `46` eval cases remain `behavior-not-run` / `not-run` |
| Full native IDE/GUI acceptance queue (`evals/client-matrix.json`, `90` rows) | NOT RUN | All `90` matrix rows remain `not-run` |
| Native Windows/WSL live runs & external marketplace uploads | NOT RUN | Not executed |

### Local Native CLI & GUI Verification Probes (`v0.11.5`, macOS `Darwin 27.3.0 arm64`)

Executed in isolated temporary workspaces with synthetic rules/skills/commands and an inert `/usr/bin/false --qa-inert` MCP entry (zero real user configs read, zero live MCP connections, zero paid API calls; temporary workspaces deleted after inspection). Because none of the probes below completes all 11 categories and 7 checks in `evals/client-matrix.json`, all 90 queue rows remain `not-run`.

| Client | Installed Version | Outcome | Directly Observed Evidence / Boundary |
| --- | --- | --- | --- |
| `claude-code` | `claude 2.1.346 (Claude Code)` | **PARTIAL DISCOVERY PASS** (project `.mcp.json` only) | `migrate_context.py migrate --source cursor --target claude-code --scope project` generated `.claude/rules/py-tests.md`, `.claude/skills/offline-check/SKILL.md`, `.claude/commands/qa-ping.md`, and `.mcp.json` (`migrated=4`). With isolated temp `HOME` and `CLAUDE_CONFIG_DIR`, `claude mcp list` (`rc=0`) and `claude mcp get qa-offline-mcp` (`rc=0`) natively discovered `qa-offline-mcp` (`Scope: Project config (shared via .mcp.json)`, `Type: stdio`, `Command: /usr/bin/false`, `Args: --qa-inert`, `Status: Pending approval`) without connecting or executing. Remaining 10 categories and live session activation remain `NOT RUN`. |
| `trae-cn` | `Trae CN 3.4.25` (CLI `1.107.1`) | **BLOCKED: account login required in GUI** | `migrate_context.py migrate --source claude-code --target trae-cn --scope project` generated `.trae/rules/project-claude-md.md`, `.trae/rules/qa-python.md`, `.trae/skills/qa-offline-skill/SKILL.md`, and `.trae/mcp.json` (`migrated=4`). Opened and trusted the isolated temp folder in a fresh `Trae CN` GUI window via `cua-driver` (zero prior `Trae CN` windows; quit cleanly afterward). Visually confirmed `Trae CN 3.4.25` exposes `规则与记忆`, `技能与命令` (`SKILL.md` + custom slash commands), `MCP`, `智能体`, and `Hooks` in Settings, but all three target panels (`规则与记忆`, `技能与命令`, `MCP`) require signing into a TRAE CN account (`登录` / `Login`) before displaying or loading project entries. |
| `minimax-code` | `MiniMax Code 3.1.27` | **SKIPPED (active user session)** | Existing user window detected on another macOS Space; intentionally untouched to avoid interrupting an active user workspace. |

## 0.12.0 Candidate Audit & Verification Boundary (2026-12-19)

Branch: `dev/2026-12-19-all-90-ide-audit` (91 standalone product references, 45 built-in declarative profiles).

| Check | Status | Evidence / Scope |
| --- | --- | --- |
| Full 91-IDE per-agent research + independent review | COMPLETED (docs/catalog audit) | All 91 product references (including `deepseek-harness`) and 45 built-in profiles (`+gitlab-duo`, `rovodev`, `blackbox`, `replit`, `zencoder`; refreshed `qoder-cn`, `copilot-cli`, `warp`, `windsurf`) reviewed `2026-12-19` |
| `0.12.0` cross-OS GitHub Actions CI matrix | NOT RUN | Awaiting push/PR trigger on exact `0.12.0` candidate commit |
| Official `skills-ref` validator | NOT RUN | Not installed locally or in CI |
| Live host-agent behavior evals (`evals/cases.json` 15, `evals/catalog-cases.json` 21, `evals/workflow-cases.json` 10) | NOT RUN | All `46` cases remain `NOT RUN` |
| Native IDE/GUI discovery & activation (`evals/client-matrix.json`, `91` rows) | NOT RUN | All `91` rows remain `NOT RUN` (`not-run`) |

### `0.12.0` Release Verification (`2026-12-19`, PR `#53`, tag `v0.12.0`)
- **Immutable Release Commit**: `1eead0dd36ae3c5770471cdd2aa644c84e2a9d0b` ([Release `v0.12.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.12.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #53`)**: **13/13 GREEN** (`Validate (ubuntu-latest)`, `Validate (macos-26)`, `Validate (windows-latest)`, `py3.11`, `py3.13` + `CodeQL`; `202` offline tests).
- **Verified Deterministic Release Assets** (`scripts/build_release_bundle.py`, `130` Skill files):
  - `agent-skills-setup-0.12.0.zip`: `sha256:879e9132ca6532b52c8b2c6da234a7ae4c9cdb3240a8ca62a6e1905b7c5d803f`
  - `skills-repo-v0.12.0-bundle.zip`: `sha256:7ff10b3529162812fa66665f809fe60dde580e0bd9fac3d7d5de5830d914ef19`
  - `SHA256SUMS`: `sha256:50a677c316fc5fe81a3558c24f975a75fe6c5dfc9925bb8d071c03033aa0e7cd`
- **Multi-Platform Status**: GitHub Release `v0.12.0` (`Latest`), GitHub Discussion `#54` (`Announcements`), ClawHub `0.12.0` submitted (`https://clawhub.ai/Luckycat133/agent-skills-setup`).
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### Expanded Local Native CLI & GUI Probes (`2026-12-20`, macOS `arm64`, `v0.12.0`)
Executed in isolated temporary workspaces/homes (zero real user secrets read; test-launched GUI apps closed immediately after observation; active user apps untouched):

- **`codex` (`codex-cli 0.179.0-alpha.5.1`) — PARTIAL NATIVE PASS (User + Trusted Project MCP TOML)**:
  - Migrated synthetic Cursor project + user context via `migrate_context.py migrate --source cursor --target codex --scope all`.
  - In isolated `CODEX_HOME`, `codex mcp list` and `codex mcp get` natively parsed and displayed user `~/.codex/config.toml` (`stdio` + `env`), correctly hid untrusted project `.codex/config.toml`, and—once the temp workspace was marked trusted in temp `CODEX_HOME/config.toml`—natively parsed both migrated project `stdio` (`env`) and `streamable_http` (`url`) servers (`rc=0`). Remaining categories stay `NOT RUN`.
- **`claude-code` (`claude 2.1.346`) — PARTIAL NATIVE PASS (User + Project MCP JSON)**:
  - Migrated synthetic Cursor project + user context via `migrate_context.py migrate --source cursor --target claude-code --scope all`.
  - With isolated `HOME`, `claude mcp list` and `claude mcp get` natively discovered both User-scope (`~/.claude.json`, `Scope: User config`, `env` preserved) and Project-scope (`.mcp.json`, `Scope: Project config`, `stdio` & `http`, `Pending approval`) servers (`rc=0`). `claude agents --json` returned `[]` in an untrusted non-interactive directory; remaining categories stay `NOT RUN`.
- **`deepseek-harness` (`dsh 0.2.2-rc.5`) — CLI SCHEMA PROBE PASS**:
  - Verified bundled `dsh --version`, `dsh --help`, and `dsh web --dump-default-config` (`rc=0`) in isolated `DSH_HOME`, confirming Cordis YAML profile layers under `$DSH_HOME/profiles` and `--patch` overlays; full migration round-trip stays `NOT RUN`.
- **`workbuddy` (`WorkBuddy AI 5.12.4`) — GUI ENTRYPOINT PROBE (opened & quit cleanly)**:
  - Launched fresh in a temporary session and inspected via `cua-driver`: confirmed main Electron window exposes `New Task`, `Scheduled`, `Library`, `Experts · Skills · Connectors`, and `Assistant BETA`. Quit cleanly afterward (`pgrep` verified empty); full category loading stays `NOT RUN`.
- **`trae-cn` (`Trae CN 3.4.25` / CLI `1.107.1`) — BLOCKED: account login required in GUI** (recorded above; quit cleanly).
- **Untouched / Not Installed**: User's active `Antigravity` (`2.42.0`) and `MiniMax Code` (`3.1.27`) windows were intentionally untouched; non-installed clients remain `NOT RUN` (`evals/client-matrix.json` retains all 91 rows as `not-run` because no single client completed all 11 categories × 7 checks).
