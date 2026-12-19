# Validation status — agent-first documentation update

Research date: 2026-11-07. Agent-first baseline:
`2a65abed5cd0e80aeca2413dd1d183c01deabf42`.
Current source candidate: `0.11.4` (unreleased). The checks below are historical evidence snapshots, not a validation run for this candidate or a native-client certification.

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

## 0.11.4 candidate verification snapshot (2026-12-19)

Branch: `dev/2026-12-15` (base commit `8b97cd3bfdca6b5332c07a7f9de6efca53d99c12`, dirty Cycle 1 working tree prior to commit).
Host: macOS (`Darwin 27.3.0 arm64`), Python `3.12.15` (via `validate-all.sh`).
This records local offline verification of the `0.11.4` candidate; it is **not** a native IDE/GUI certification or cross-OS CI pass.

| Check | Status | Evidence / Scope |
| --- | --- | --- |
| `bash validate-all.sh` (unittest + CLI `--help` + `package_skill.py`) | PASS (local macOS) | Exit `0`; 182 offline unittest checks (`0` failures, `0` errors, `1` expected APFS case-insensitivity skip on `test_packaging_cli_stops_before_writing_a_colliding_reference_archive`) |
| Zero-leak secret & security suites (`test_zero_leak_secrets.py`, `test_migrate_torture.py`, `test_migration_review_safety.py`, `test_cycle1_regressions.py`) | PASS (local macOS) | Covers `inspect`, `migrate`, `export-device`, `import-device`, `patch-mcp`, `sync-skills`, `copy-files`; POSIX `0700`/`0600`, Git-tracked secret refusal, `--redact-secrets`, cross-source rule conflict isolation, locked MCP reads, and subset `.env*` restore |
| Reproducible Skill packaging (`scripts/package_skill.py`) | PASS (local macOS) | Back-to-back builds match SHA-256 `d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d` (`129` entries, `168,415` bytes, `0755` script mode, zero `dev/`/`evals/`/`docs/`/`tests/`/`__pycache__`) |
| Repository hygiene & doc/version parity (`test_skill_contract.py`, `test_validation_ci.py`) | PASS (local macOS) | Zero tracked `.agent-context-migration/` or backup artifacts, zero broken symlinks, `100755` script mode, `0.11.4` parity across `SKILL.md`, `migrate_context.py`, `CHANGELOG.md`, `llms*.txt`, 4 `README*.md`, and release/validation docs |
| GitHub Actions 5-job OS/Python CI matrix (`ubuntu-latest` 3.11/3.12/3.13, `macos-26` 3.12, `windows-latest` 3.12) | NOT RUN | Awaits push/PR trigger on exact commit head |
| Official `skills-ref` validator | NOT RUN | Not installed locally and not run in offline suite |
| Live host-agent behavior evals (`evals/cases.json` 15, `evals/catalog-cases.json` 21, `evals/workflow-cases.json` 10) | NOT RUN | All 46 cases remain `behavior-not-run` / `not-run` (only deterministic script-fixture subsets are exercised in `tests/test_e2e_workflows.py`) |
| Native IDE/GUI discovery & activation (`evals/client-matrix.json`, 90 rows) | NOT RUN | All 90 entries remain `not-run` |
| Native Windows, WSL, remote hosts & marketplace publication | NOT RUN | No live Windows/WSL execution or external publication performed |
