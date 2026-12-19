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
- **Gate C (Tag & Publish)**: Create release tag, publish GitHub Release with deterministic Skill zip + bundle zip + `SHA256SUMS`, and optionally upload to marketplaces.
- **Gate D (External Promotion)**: Publish drafted community announcements from `docs/promotion/` only after Gate C is live.

## 6. Cycle Log & Process Optimizations

### Cycle 1 (`2026-12-19`, branch `dev/2026-12-15`, candidate `0.11.4`)
- **KPIs**:
  - **Validation health**: `bash validate-all.sh` PASS (`182` tests run in `44.09s`, `0` failures, `0` errors, `1` expected APFS case-insensitivity skip; up from baseline `171` tests / `11` failures / `5` errors); reproducible Skill zip SHA-256 `d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d` (`129` entries, `168,415` bytes). GitHub 5-job CI awaits Gate A push/PR.
  - **First-pass QA rate**: `100%` (`0` rework loops across `dev`, `ops`, `growth`, `qa`).
  - **Hygiene & zero-leak**: `0` secret or private-path leaks in final diff; `14` stray tracked artifacts/symlinks (`.agent-context-migration/`, `.claude/skills/`) removed and `.agent-context-migration/` ignored; `0` Skill-tree `__pycache__`.
  - **Parity drift**: `0` remaining version or security-contract mismatches across `SKILL.md`, `migrate_context.py`, `CHANGELOG.md`, `SECURITY.md`, `SUPPORT.md`, 4 `README*.md`, `llms*.txt`, `docs/validation-status.md`, and `docs/release-checklist.md`.
- **Cycle 2 Optimizations (<=2 concrete upgrades)**:
  1. **Standardize local targeted test command**: Always run single-suite checks via `PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p 'test_<name>.py' -v` (or via `uv run --no-project --python '>=3.11' ...`), eliminating both Skill-tree `__pycache__` packaging failures and `tests/support.py` `PYTHONPATH` import friction.
  2. **Mandatory preflight before automated/cloud sync commits**: Require `bash validate-all.sh` and `git status --short` review before any automated or cloud-sync commit (backed by `.github/workflows/validate.yml` `dev/**` push triggers and `test_repo_hygiene_no_backup_artifacts_broken_symlinks_or_lost_exec_bit`), preventing accidental blanket commits of runtime artifacts or broken symlinks.

