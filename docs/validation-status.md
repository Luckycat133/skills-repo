# Validation status — agent-first documentation update

Research date: 2026-11-07 (full 91-product audit & independent review: 2026-12-19). Agent-first baseline:
`2a65abed5cd0e80aeca2413dd1d183c01deabf42`.
Current source version: `0.19.0` (55 built-in profiles, 91 standalone product references including `deepseek-harness`, 10 CLI subcommands including `diff`, `doctor`, `list-profiles`, encrypted cross-machine `--archive` / `--handoff-prompt` / `--pre-backup-dir`, plus `pyproject.toml` `uvx` CLI packaging, `.pre-commit-hooks.yaml`, Homebrew Tap, and PyPI OIDC workflow). The checks below are historical evidence snapshots, not a validation run for this version or a native-client certification.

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

### `0.13.0` Release Verification (`2026-12-20`, PR `#57`, tag `v0.13.0`)
- **Immutable Release Commit**: `61955bb7f788de7d99537c2cfe86f594da2a9d60` ([Release `v0.13.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.13.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #57`)**: **13/13 GREEN** (`Validate (ubuntu-latest)`, `Validate (macos-26)`, `Validate (windows-latest)`, `py3.11`, `py3.13` + `CodeQL`; `210` offline tests).
- **Verified Deterministic Release Assets** (`scripts/build_release_bundle.py`, `130` Skill files):
  - `agent-skills-setup-0.13.0.zip`: `sha256:0630a2c02675b1b6e0fa32488a40e88e9f7392aa38e0d31cafb874b26e5395db`
  - `skills-repo-v0.13.0-bundle.zip`: `sha256:25fadc34707db48324c0876010c323bc571337ea02dd5bb99064b9cf0e827448`
  - `SHA256SUMS`: `sha256:c46bb95d3b458874b4e1ab1a51c6bc4bddb87b1eb2b78cfba7038d5f4ffbab4c`
- **Multi-Platform Status**: GitHub Release `v0.13.0` (`Latest`), GitHub Discussion `https://github.com/Luckycat133/skills-repo/discussions/58`, ClawHub `0.13.0` submitted (`https://clawhub.ai/Luckycat133/agent-skills-setup`).
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### `0.14.0` Release Verification (`2026-12-20`, PR `#60`, tag `v0.14.0`)
- **Immutable Release Commit**: `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52` ([Release `v0.14.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #60`)**: **13/13 GREEN** (`Validate (ubuntu-latest)`, `Validate (macos-26)`, `Validate (windows-latest)`, `py3.11`, `py3.13` + `CodeQL`; `216` offline tests).
- **Live Official-Link Freshness Audit (`scripts/check_doc_links.py --live --fail-on-broken`)**: **PASS** (`116` docs, `375` links, `0` malformed, `0` broken, `367` OK, `6` WAF/bot-shield).
- **Verified Deterministic Release Assets** (`scripts/build_release_bundle.py`, `130` Skill files):
  - `agent-skills-setup-0.14.0.zip`: `sha256:7f73d0f63721a029d2fd7e3993466fe6464ec21889723a9852b7d535323680d7`
  - `skills-repo-v0.14.0-bundle.zip`: `sha256:5393cd52be5136f149abfd5e44216a02f4d491485896154e6a70ebc4b60dbb3b`
  - `SHA256SUMS`: `sha256:94cfff9b8242863be8d19165ad5d3c13c07be182a236c78068766e35b2ba0ccc`
- **Multi-Platform Status**: GitHub Release `v0.14.0` (`Latest`), GitHub Discussion `https://github.com/Luckycat133/skills-repo/discussions/61`, ClawHub `0.14.0` submitted (`https://clawhub.ai/Luckycat133/agent-skills-setup`).
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### `0.14.1` Release & `skill-creator` Behavioral Benchmark (`2026-12-20`, PR `#63`, tag `v0.14.1`)
- **Immutable Release Commit**: `7a6ffafe41ef778d9f740713c4f34ebf6f3d215f` ([Release `v0.14.1`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.1))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #63`)**: **13/13 GREEN** (`219` offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **`skill-creator` Isolated Subagent Behavioral Eval (Iteration 1, 3 scenarios × 15 assertions)**: **`with_skill` 100.0% ± 0% (`15/15`, 0 LLM secret leaks)** vs **`without_skill` 87.8% ± 11% (`13/15`, leaked raw `.env` secret into LLM transcript in Eval 1)**; 20-query blind trigger eval **20/20** precision/recall.
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.14.1.zip`: `sha256:4527b53413d01a3c742cc714a48827081e3a9b53565d65c27d2f819bac27a6e0`
  - `skills-repo-v0.14.1-bundle.zip`: `sha256:a4213382a9475888dd7e6602bbfa312a8ac05f3054752de45ddcfab08a955b30`
  - `SHA256SUMS`: `sha256:2b9ac403772d30ac02d59e46b9428a62e0a46275231df30f5750880f20c1e826`
- **Multi-Platform Status**: ClawHub `0.14.1` completed moderation with verdict **`CLEAN`** (`Latest`, `3,860+` downloads; `migrate_context.py` at `0` SkillSpector findings).

### `0.14.2` Release & Scope-Isolation Hardening (`2026-12-20`, PR `#65`, tag `v0.14.2`)
- **Immutable Release Commit**: `2fabd9988561dc5d74dd93b017717b323ead34ed` ([Release `v0.14.2`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.2))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #65`)**: **ALL GREEN** (`223` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Security Hardening**: Refuses tampered project-scoped bundles attempting to write global Antigravity settings/plugin registries, Claude plugin registries, scripts, sidecars, or user memory (`user_scope_entry_marked_project`), enforces Claude settings/plugin-registry filename allowlists, and re-strips sensitive keys on Antigravity plugin registry import.
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.14.2.zip`: `sha256:fc6bacb231b3c258259fa29d35a82b5e1e81dbaf2dda04c46390b303e1908931`
  - `skills-repo-v0.14.2-bundle.zip`: `sha256:38010c0f2f23ec24416f68d70b11402725c30774011716d1f9424e2041a0a9ad`
  - `SHA256SUMS`: `sha256:61c47e4e7c3c45e783d973437ff76d49c2e61c1e37fde544e14cdc9e1e195d90`
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### `0.14.3` Release & Full MCP/`.env` Drift Fingerprinting (`2026-12-20`, PR `#67`, tag `v0.14.3`)
- **Immutable Release Commit**: `4f879cd372767b84b8773a69d9298ac4b0fbcd83` ([Release `v0.14.3`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.3))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #67`)**: **ALL GREEN** (`226` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Drift Audit Fix**: Expanded `diff` MCP and `.env` fingerprinting to hash `command`, `args`, `url`, `cwd`, per-key SHA-256 `env`/`headers` digests, `disabled`, timeouts, `tool_allow`/`tool_deny`, `knob_only`, `stripped_grants`, and `.env` content digests with zero secret exposure.
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.14.3.zip`: `sha256:31b5a72f6080a6d092b128face5b0f0bb10bd6378575afd57981e3c393abed54`
  - `skills-repo-v0.14.3-bundle.zip`: `sha256:edc41784b09d1294e88b96024286a316471dc69957d78594b4f5f245aba58983`
  - `SHA256SUMS`: `sha256:ba4e2bfd6f44d86ea0b349dde294e5e395627b1a00c6141fecbe7661a46b2a09`

### `0.15.0` Release — Ephemeral HMAC Fingerprints, Profile-Isolated Imports & Doctor Privilege/Hook Audit (`2026-12-25`, PR `#70`, tag `v0.15.0`)
- **Immutable Release Commit**: `bd25e1df2208cdd840f0ec6604884a512708eb51` ([Release `v0.15.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.15.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #70`)**: **ALL GREEN** (`231` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Security & Audit Enhancements**: Per-run CSPRNG-keyed `HMAC-SHA256[:8]` secret fingerprints (`fingerprint_mode: "ephemeral_hmac_sha256"`), strict `SUBKIND_OWNER_PROFILE` enforcement on import (`subkind_profile_mismatch`), secret detection / URL query credential redaction / `0600` / Git-tracked refusal on Antigravity `manifests` and plugin registries, and read-only `doctor` auditing for dangerous permission bypasses, external credential helpers, and active lifecycle hooks across single-file, directory, and inline settings sources.
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.15.0.zip`: `sha256:777f05d88b96f52004403f0d08a50017bd9a5b97d3ea8742058ee9202cdccc82`
  - `skills-repo-v0.15.0-bundle.zip`: `sha256:369281d35f64ce138f9089b5197483fe51f16fcb8f2774be588d8b3826a7a0e3`
  - `SHA256SUMS`: `sha256:6b0201d52f4d48c56f0726f1aa7891f622848fc62de7b0ed839c1672696b9420`
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).
- **Multi-Platform Status**: ClawHub `0.15.0` completed moderation with verdict **`CLEAN`** (`Latest`, `3,975` downloads).

### `0.15.1` Release — `doctor` Malformed-Config Audit, `plugin_file` JSON Redaction/`0600` & Trigger Optimization (`2026-12-25`, PR `#73` + PR `#74`, tag `v0.15.1`)
- **Immutable Release Commit**: `1ab69d2b5d71891d7c8e323b0a52f628bd94a77e` ([Release `v0.15.1`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.15.1))
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.15.1.zip`: `sha256:b63e114059156289bf1200a3be256454aa78256db8dc7fdb2e6ddd2bc519b807`
  - `skills-repo-v0.15.1-bundle.zip`: `sha256:1a25de88540191560753d4d5a82ac0cc2015341c993ff175654a14535e7ced09`
  - `SHA256SUMS`: `sha256:c671018b326e11ff4929938df6ccf16b37fde85286d712bae159c06df4e0e5fc`
- **Cross-OS GitHub Actions CI + CodeQL (`PR #73`)**: **8/8 GREEN** (`233` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL; zero `__pycache__`).
- **`skill-creator` Iteration 3 -> Iteration 4**: Fixed 3 defects surfaced by end-to-end evals — deduplicated `malformed_config` detection on audited settings/hooks (Eval-6 `106.4s -> 93.3s`), JSON-aware URL/header secret redaction + `0600`/`0700` private permissions on `plugin_file`/`claude_plugin_registry` (Eval-7 `329.5s -> 268.9s`), and `SKILL.md` frontmatter trigger description (`<= 1,024` chars, 20-query blind trigger routing `100%` precision / `100%` recall / `F1 = 1.000`).
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).
- **Multi-Platform Status**: ClawHub `0.15.1` completed moderation with verdict **`CLEAN`** (`Latest`, `4,016` downloads).

### `0.16.0` Release — Pretty/Markdown/SARIF 2.1.0 Output, Supply-Chain & Hidden-Unicode Doctor Audits & Composite GitHub Action (`2026-12-26`, PR `#76`, tag `v0.16.0`)
- **Immutable Release Commit**: `fba103fdfa7a41474f60d560318b373fa3839349` ([Release `v0.16.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.16.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #76`)**: **8/8 GREEN** (`238` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.16.0.zip`: `sha256:cf8ab390e78ae30387a79e4de1c6624a4bf22cfd9fe40d85f4185ac2f25778a3`
  - `skills-repo-v0.16.0-bundle.zip`: `sha256:4fc18443a501aeaea80d4a083da1608439c7eec8845a08cf7a07dce0148bcb5b`
  - `SHA256SUMS`: `sha256:1b6bbb3e13843b1b54aaa9794088e8f91e0aa5f2fd45d7e0d731430d52419a19`
- **Local Verification (`./validate-all.sh`)**: **238/238 tests OK** (zero `__pycache__`), covering `--format pretty|markdown|sarif`, `hidden_unicode_text`, `unpinned_package_exec`, and `action.yml` CodeQL-safe input binding.
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### `0.17.0` Release — Zero-Clone `uvx` CLI, Pre-Commit Hook, `remote_shell_pipe`, Baselines & Secret-File Precision (`2026-12-26`, PR `#78`, tag `v0.17.0`)
- **Immutable Release Commit**: `f5ad96b18ab91e889ce505bf3bbe892591646fc8` ([Release `v0.17.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.17.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #78`)**: **8/8 GREEN** (`246` deterministic offline tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.17.0.zip`: `sha256:dfa3e91201fac144cc17c1814e9a905a1213a4ae738b5e8959087b5b11dbba8f`
  - `skills-repo-v0.17.0-bundle.zip`: `sha256:fb3ab6c022a91ee68f6df7b416bc783a9506ba8f58e04a28777b5d769205c687`
  - `SHA256SUMS`: `sha256:87d134db7198ab663fd1a3b004a746bf57e1d4ec88214e5b567d4533beb4da86`
- **Live Remote Verification**: `uvx --from git+https://github.com/Luckycat133/skills-repo@v0.17.0 --no-cache agent-skills-setup doctor --workspace . --scope project --format pretty --fail-on-issues` verified **HEALTHY in 98ms (exit 0)**.
- **Multi-Platform Status**: ClawHub `0.16.0` `CLEAN` (`4,048` downloads); `0.17.0` submitted.
- **Unrun Checks (honestly `NOT RUN`)**: `skills-ref`, 46 live host-agent behavioral evals, and 91-row live native GUI matrix (`evals/client-matrix.json`).

### `0.18.0` Release — Real-VM 10-Client Native Runtime Verification, Schema Fixes, Homebrew Tap & PyPI OIDC (`2026-12-26`, PR `#80`, tag `v0.18.0`)
- **Immutable Release Commit**: `1de3bf28287f51b7d9f55cf6805bc45dc0acd006` ([Release `v0.18.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.18.0))
- **Cross-OS GitHub Actions CI + CodeQL (`PR #80`)**: **8/8 GREEN** (`252` deterministic tests across Ubuntu, macOS-26, Windows, Python 3.11–3.13 + CodeQL).
- **Verified Deterministic Release Assets**:
  - `agent-skills-setup-0.18.0.zip`: `sha256:8df98330615d9d3e08cde6011f777e6862d6394de86f3d4d0c695949181b6d94`
  - `skills-repo-v0.18.0-bundle.zip`: `sha256:ec07ee9cb594952562011e88fa06725192d612bc5a3c76f0e76d5af3c5e58141`
  - `SHA256SUMS`: `sha256:43e85eec805fbd6f3fb27a12a3daaf9e130a881084aa2ffdc48fee15f4d599ed`
- **Isolated VM Native Verification (`agent-ide-lab`, Ubuntu 24.04 ARM64 Lima `vz`)**: Verified 10 real installed 2026-12-26 CLI clients live (`claude 2.1.358`, `codex 0.180.0`, `gemini 0.74.1`, `opencode 1.19.6`, `qwen 0.31.1`, `copilot 1.0.129`, `cline 3.0.77`, `kilocode 7.11.3`, `amp 0.0.1798243262`, `vibe 3.2.9`), plus a live `claude-subagent` end-to-end evaluation run with zero secret leaks.
- **Schema Fixes Verified Live**: Amp flat `"amp.mcpServers"` JSON pointer, OpenCode `{env:VAR}` placeholder syntax, and Mistral Vibe `[[mcp_servers]]` TOML array-of-tables.
- **Client Matrix (`evals/client-matrix.json`)**: `in-progress` — 10 CLI clients recorded `pass` with redacted evidence under `docs/evidence/vm-2026-12-26/`; remaining 81 desktop GUI / unverified rows honestly remain `not-run`.
- **Distribution**: Homebrew Tap (`brew install luckycat133/tap/agent-skills-setup`, live `brew test` passed) + PyPI OIDC workflow (`.github/workflows/publish.yml`) + PEP 639 `pyproject.toml`.
