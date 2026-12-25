# Continuous Team Operating Loop

This document defines the lean 5-stage operating loop for maintaining and releasing
`skills/agent-skills-setup/` with clear ownership, zero concurrent Git collisions,
repeatable verification, and one-click owner approval gates. See
[AGENTS.md](../AGENTS.md) for repository invariants and
[release-checklist.md](release-checklist.md) for publication gates.

## 1. Roles & Exclusive Write Domains

| Role | Primary Focus | Exclusive Write Domain |
| --- | --- | --- |
| `dev` | Migration helper, Skill docs, packaging | `skills/agent-skills-setup/`, `scripts/`, `dev/skills/` |
| `qa` | Automated tests, evals, validation gate | `tests/`, `evals/`, `validate-all.sh`, `docs/validation-status.md` |
| `ops` | CI, release governance, repo hygiene, loop ops | `.github/`, `.gitignore`, `CHANGELOG.md`, `docs/release-checklist.md`, `CONTRIBUTING.md`, `SUPPORT.md`, `SECURITY.md`, `docs/team-loop.md` |
| `growth` | 4-language READMEs, `llms*.txt`, release drafts | `README.md`, `README.zh-CN.md`, `README.ja-JP.md`, `README.es.md`, `llms.txt`, `llms-full.txt`, `docs/promotion/` |
| `coordinator` | Scope lock, single-committer staging, owner gates | Shared root files (`AGENTS.md`, `SKILL.md`, `.gitattributes`) & Git commits |

Cross-domain changes must be requested from the owning role rather than edited across boundaries.

## 2. Five-Stage Continuous Loop

```text
1. Audit (read-only) -> 2. Plan (scope lock) -> 3. Execute (disjoint parallel)
                     -> 4. Verify (QA + Ops gate) -> 5. Retro & Optimize (<=2 upgrades)
```

1. **Audit (Read-Only)**: All four roles inspect `HEAD` vs `origin/main` in parallel without modifying files and report P0/P1/P2 findings to the coordinator. *Exit gate*: all 4 reports delivered, working tree clean.
2. **Plan (Scope Lock)**: Coordinator freezes a lean cycle scope (1–2 P0/P1 priorities per role), confirms the base commit SHA and disjoint write boundaries, and posts the Cycle Plan.
3. **Execute (Parallel Disjoint Writes)**: `dev`, `ops`, and `growth` implement within their domains while `qa` prepares/expands test harnesses. Always run Python checks with `-B` (`PYTHONDONTWRITEBYTECODE=1`) so no `__pycache__` lands inside `skills/agent-skills-setup/`.
4. **Verify (Peer-to-Peer Gate)**:
   - Authors hand off directly to `qa` with exact changed files and acceptance checks.
   - `qa` runs `bash validate-all.sh`, back-to-back deterministic `scripts/package_skill.py` SHA-256 verification, and zero-leak/hygiene diff checks. Defects route directly back to the owning author (`qa -> dev/ops/growth -> qa`) until green.
   - Once green, `qa` updates [validation-status.md](validation-status.md) honestly and confirms with `ops` that [CHANGELOG.md](../CHANGELOG.md), [release-checklist.md](release-checklist.md), and repo hygiene are aligned, then delivers the unified Readiness Pack to the coordinator.
5. **Retro & Optimize (Compounding Rule)**:
   - Each role reports 1 KPI observation and 1 friction item (<=3 lines).
   - `ops` distills **at most 2 concrete process, CI, or check improvements** into the next cycle's Plan (or updates this document) so the loop improves without ceremony bloat.

## 3. Single-Committer & Branch Safety Protocol

- Active development stays on a working branch (e.g., `dev/*` or `feat/*`); `main` remains protected (`required_linear_history`, 3 required OS checks, `enforce_admins`, no force-push).
- Workers **never** switch branches, stash, commit, push, merge `main`, or touch remote refs concurrently.
- Only the coordinator (or a single explicitly designated commit turn after `qa` passes and peers are parked) performs logical `git commit`s on the working branch.

## 4. Cycle KPIs

Track per cycle in the Retro summary:
1. **Validation health**: `bash validate-all.sh` pass rate, runtime, and 5-job GitHub Actions matrix green rate.
2. **First-pass QA rate**: Number of defect rework loops between `qa` and authors (target: declining toward `0`).
3. **Hygiene & zero-leak incidents**: Tracked backup/staging artifacts, broken symlinks, Skill-tree `__pycache__`, or secret/private-path leaks (target: `0`).
4. **Parity drift**: Version, security-contract, or 4-language README/`llms*.txt` mismatches caught at gate (target: `0`).
5. **Cycle lead time**: Time from Stage 1 Audit start to Owner Decision Card delivery.

## 5. Human-in-the-Loop (HITL) Approval Gates

All irreversible, remote, or external actions are bundled into a single numbered **Owner Decision Card** after Stage 4 so the owner can approve selectively in one reply:

- **Gate A (Remote Push & PR)**: `git push` working branch and open/update PR targeting `main` (runs required Ubuntu/macOS/Windows CI + CodeQL).
- **Gate B (Merge & Branch Cleanup)**: Squash-merge green PR into `main`, fast-forward local `main`, and prune merged branches.
- **Gate C1 (GitHub Tag & Release)**: Create annotated release tag on clean `main`, build & double-verify the 3 deterministic assets (`agent-skills-setup-<ver>.zip`, `skills-repo-<tag>-bundle.zip`, `SHA256SUMS`) via `python3 -B scripts/build_release_bundle.py`, and publish the GitHub Release.
- **Gate C2 (Multi-Platform Publish)**: Never stop at GitHub alone — publish the exact tagged `git archive <tag> skills/agent-skills-setup` payload to **ClawHub** (`npx -y clawhub@latest --no-input skill publish ...` with source repo/commit/ref/path provenance, then verify async scan promotion via `clawhub skill publication agent-skills-setup --version <ver>` -> `latest`), post a release announcement in **GitHub Discussions** (`Announcements`), and check **`skills.sh`** (`https://www.skills.sh/luckycat133/skills-repo/agent-skills-setup`) by inspecting rendered **body content** (not just HTTP `200` / `<title>`, to avoid counting Next.js soft-404s as live).
- **Gate D (External Promotion)**: Publish drafted community announcements from `docs/promotion/` only after Gates C1 and C2 are live.

## 6. Cycle Log & Process Optimizations

### Cycle 1 (`2026-12-19`, branch `dev/2026-12-15` -> `main` `c9e6bfd`, release `v0.11.4`)
- **KPIs**:
  - **Validation health**: Local `bash validate-all.sh` PASS (`184` tests run, `0` failures/errors, `1` expected APFS skip; up from baseline `171` tests / `11` failures / `5` errors). PR `#46` caught `18` pre-existing Windows-only failures on first push (`scripts/package_skill.py` CRT `_fstat64` stamp mismatch + 3 LF/path-separator test bugs); `dev` + `qa` resolved and re-verified all 4 root causes in **~2.5 minutes**, and re-push (`747e5cc`) passed **13/13 GitHub CI + CodeQL checks** (Ubuntu, macOS-26, Windows, py3.11, py3.13, CodeQL).
  - **Gates A–C delivery**: PR `#46` squash-merged to `main` (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`), superseded Draft PR `#45` closed, remote/local `dev/2026-12-15` pruned, annotated tag `v0.11.4` pushed, and GitHub Release `v0.11.4` published live with byte-for-byte matched 3-asset double-build (`agent-skills-setup-0.11.4.zip`, `skills-repo-v0.11.4-bundle.zip`, `SHA256SUMS`).
  - **First-pass QA rate**: `100%` on local Stage 4 gate (`0` local rework loops; `1` fast cross-OS CI remediation loop caught before merge by Windows runner).
  - **Hygiene & zero-leak**: `0` secret or private-path leaks in final diff; `14` stray tracked artifacts/symlinks (`.agent-context-migration/`, `.claude/skills/`) removed and `.agent-context-migration/` ignored; `0` Skill-tree `__pycache__`.
  - **Parity drift**: `0` remaining version or security-contract mismatches across `SKILL.md`, `migrate_context.py`, `CHANGELOG.md`, `SECURITY.md`, `SUPPORT.md`, 4 `README*.md`, `llms*.txt`, `docs/validation-status.md`, and `docs/release-checklist.md`.
- **Cycle 2 Optimizations (<=2 concrete upgrades)**:
  1. **Standardize local targeted test command**: Always run single-suite checks via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p 'test_<name>.py' -v` (or via `uv run --no-project --python '>=3.11' ...`), eliminating both Skill-tree `__pycache__` packaging failures and `tests/support.py` `PYTHONPATH` import friction.
  2. **Mandatory preflight before automated/cloud sync commits**: Require `bash validate-all.sh` and `git status --short` review before any automated or cloud-sync commit (backed by `.github/workflows/validate.yml` `dev/**` push triggers and `test_repo_hygiene_no_backup_artifacts_broken_symlinks_or_lost_exec_bit`), preventing accidental blanket commits of runtime artifacts or broken symlinks.

### Cycle 2 (`2026-12-19`, branch `dev/2026-12-19-cycle2`, post-`v0.11.4` hardening)
- **Focus**:
  1. Pin live `v0.11.4` tag & immutable SHA (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`) across all 4 `README*.md`, `llms*.txt`, and local `docs/promotion/v0.11.4/` drafts.
  2. Extract reusable deterministic 3-asset Gate C bundler into `scripts/build_release_bundle.py` with unit tests for `v0.11.5+` releases.
  3. Sync verified `13/13` cross-OS CI evidence into [validation-status.md](validation-status.md), add Windows `package_skill.py` stamp regression coverage, run safe isolated local native-client probes (`claude`, `trae-cn`), and audit GitHub metadata & branch hygiene.
- **KPIs**:
  - **Validation health**: Local `bash validate-all.sh` PASS (`191` tests run in `38.22s`, `0` failures/errors, `1` expected APFS skip; up from `184` at `v0.11.4`); `scripts/build_release_bundle.py` reproduced published `v0.11.4` Skill ZIP SHA-256 (`d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`) byte-for-byte.
  - **First-pass QA rate**: `100%` across all 4 domains (`0` rework loops).
  - **Incident containment**: External background `dots cloud refactor` commit `f109266` on local `main` was caught in `<2` minutes by ops/qa/dev cross-checks and cleanly dropped via rebase onto `origin/main` (`c9e6bfd`), preserving all 6 Cycle 1 `migrate_context.py` fixes (`6/6` `test_cycle1_regressions.py` PASS).
  - **Parity drift**: `0` remaining `<PLACEHOLDER>` markers across `docs/promotion/v0.11.4/*.md`; live `v0.11.4` tag & SHA pinned identically across all 11 release/discovery docs (`4 READMEs + 2 llms*.txt + 5 promotion drafts`) and enforced by automated contract tests.
- **Cycle 3 Optimizations (<=2 concrete upgrades)**:
  1. **Branch-cut origin parity guard**: Assert `git rev-parse HEAD == origin/main` (and keep external auto-syncs targeted away from `main`) before cutting any new cycle branch, preventing background commits on local `main` from polluting a cycle's base.
  2. **Automated release & post-release parity gate**: Use `scripts/build_release_bundle.py` for Gate C (`v0.11.5+`) and enforce `test_pinned_install_release_tag_and_sha_match_across_readmes_and_llms` in Stage 4 to eliminate manual 11-file SHA/URL/placeholder drift.

### Cycle 3 (`2026-12-19`, branch `dev/2026-12-19-cycle3` -> `main` `66290f7`, release `v0.11.5`)
- **Focus**:
  1. Fix mixed-key JSON/TOML settings `--strict-conflicts` reporting (`_settings_merge_result`) and add `--categories` filtering to `import-device` (`0.11.4 -> 0.11.5`).
  2. Close remaining security/CLI test blind spots (`tests/test_security_edge_cases.py`: `--allow-broaden-scope`, `patch-mcp --dst-format`, `import-device` manifest tampering/corruption matrix, and `BackupManager` safety refusals).
  3. Add 4-language first-5-minute troubleshooting + Windows Release-ZIP install guidance (`README*.md`, `llms-full.txt`), add branch-scoped `concurrency:` to `.github/workflows/validate.yml`, align `SUPPORT.md`/`CONTRIBUTING.md`/`CHANGELOG.md`/`docs/release-checklist.md`, and dogfood `scripts/build_release_bundle.py` live for Gate C `v0.11.5`.
- **KPIs**:
  - **Validation health**: Local `bash validate-all.sh` PASS (`199` tests run, `0` failures/errors, `1` expected APFS skip; all `32/32` CLI flags in `migrate_context.py` covered); PR `#48` passed **first-shot `13/13` cross-OS CI + CodeQL checks** (Ubuntu, macOS-26, Windows, py3.11, py3.13, CodeQL).
  - **First-pass QA & CI rate**: `100%` (`0` local rework loops, `0` CI retries).
  - **Gates A–C1 delivery (dogfooded)**: PR `#48` squash-merged to `main` (`66290f714dae67766bf13e8b6fb8efe0462c27d0`), `dev/2026-12-19-cycle3` + 2 local `[gone]` historical branches pruned, annotated tag `v0.11.5` pushed, and GitHub Release `v0.11.5` published live using `scripts/build_release_bundle.py` (`reproducible_double_build: true`, `129` Skill files, `131` inner checksums, `0` credential markers).
  - **Gate C2 multi-platform sync (`2026-12-19`)**: Submitted `agent-skills-setup@0.11.5` (`129/129` files from `git archive v0.11.5`, fingerprint `76da12bfc5e232da628dd373115a391b53d7d48e7938cd836acdb57f0780d6b6`) to **ClawHub** (pending async ClawHub security scans before public promotion from `0.10.2` -> `0.11.5`), published **GitHub Discussion #50** (`Announcements`), recorded **`skills.sh`** honest status (`soft-404` / not yet indexed directly; downstream `clawhub.ai` mirror indexed), and codified Gate C2 permanently into the loop.
  - **Parity & closure**: Live `v0.11.5` SHA pinned across all 4 `README*.md`, `llms.txt`, `llms-full.txt`, and `docs/promotion/v0.11.5/` (`0` placeholders).
- **Loop Status (Parked Cleanly)**:
  - Engineering, cross-OS verification, GitHub + multi-platform release automation (Gates C1 + C2), and 4-language onboarding are complete on `v0.11.5`. Loop is **parked cleanly awaiting real user adoption & Gate D launch feedback** (`docs/promotion/v0.11.5/feedback-loop.md`) to drive Cycle 4 / `v0.12.0` priorities.

### Cycle 4 (`2026-12-19`, branch `dev/2026-12-19-all-90-ide-audit`, candidate `0.12.0`)
- **Focus**:
  1. Full 91-IDE per-agent research + independent review audit across all standalone product references (`references/products/*.md`), adding `deepseek-harness` and aligning `evals/client-matrix.json` to 91 honest `not-run` native GUI rows.
  2. Expand built-in declarative profiles in `migrate_context.py` from `40` to `45` (`gitlab-duo`, `rovodev`, `blackbox`, `replit`, `zencoder`) and refresh profile paths for `qoder-cn`, `copilot-cli`, `warp`, and `windsurf`.
  3. Sync 4-language `README*.md`, `llms.txt`, `llms-full.txt`, `CHANGELOG.md`, release/validation docs, and draft `docs/promotion/v0.12.0/github-release.md` while keeping pinned install commands on `v0.11.5` until post-tag pin.

### Cycle 5 (`2026-12-20`, branch `dev/2026-12-20-v0130` -> `main` `61955bb`, release `v0.13.0`)
- **Focus**:
  1. Add `diff` subcommand (`--summary`, `--fail-on-drift`, zero-context-leak), expand built-in profiles (`45 -> 55`), and add cross-IDE hook event translation preview (`Claude Code`/`Cursor`/`Antigravity`/`Kiro`).
  2. Add weekly `scripts/check_doc_links.py` (`--offline`/`--live`/`--json`/`--markdown-summary`/`--fail-on-broken`, `blocked_bot_shield` classification) and `.github/workflows/docs-freshness.yml`.
  3. Shipped `v0.13.0` (PR `#57`, Pin PR `#59`, 13/13 CI + CodeQL, GitHub Release, Discussion `#58`, ClawHub `0.13.0` `Published`).

### Cycle 6 (`2026-12-20`, branch `dev/2026-12-20-v0140`, candidate `0.14.0`)
- **Focus**:
  1. Defense-in-depth import-side stripping of non-portable hook/permission/helper settings keys (resolving ClawScan `Persistence & Privilege` finding) and removing unpinned `npx -y` wording (`Install Mechanism`).
  2. Add read-only zero-leak `doctor` subcommand (`--summary`, `--fail-on-issues` exit `4`) and top-level `list-profiles [--search QUERY]`.
  3. Dogfood `scripts/check_doc_links.py --live` across all 116 docs, fix HEAD-404/fenced-example/WAF-567 false positives, and repair all broken official product URLs to `0` broken live links.
  4. Execute Gate C1 + C2 + Gate D live multi-platform promotion wave (GitHub Release, Discussion, ClawHub `0.14.0`, X, Reddit).





