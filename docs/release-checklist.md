# Release and publication gate

Latest published release: **`v0.11.5` (`2026-12-19`)** — immutable `main` commit
`66290f714dae67766bf13e8b6fb8efe0462c27d0` (PR `#48`, first-shot `13/13` cross-OS CI +
CodeQL checks passed; built and double-verified live via
`scripts/build_release_bundle.py`; live release at
`https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5`):

- `agent-skills-setup-0.11.5.zip`: `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
- `skills-repo-v0.11.5-bundle.zip`: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
- `SHA256SUMS`: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`

Prior release: `v0.11.4` (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`, PR `#46`,
`13/13` CI green, Draft PR `#45` closed as superseded).

Do not tag, create a GitHub release, upload a marketplace archive, or announce
compatibility for any next version (`v0.11.6+` / `v0.12.0`) until the owner separately
authorizes publication and every gate item below is re-verified on the exact release
commit.

## Repeatable Release Gate (`v0.11.6+`)

Completed checks on earlier revisions are historical evidence only. Re-run validation on
the exact candidate revision before publication. Source version approval is not
authorization to publish.

- [ ] **Repository hygiene**: Zero tracked `.agent-context-migration/` or backup/staging
  artifacts, zero broken symlinks, zero `__pycache__`/`*.pyc` inside
  `skills/agent-skills-setup/`, and clean `git status` on `main` synced to `origin/main`.
- [ ] **Local validation**: `bash validate-all.sh` passes on the exact release commit
  (`0` failures/errors, `>0` tests executed), covering unit, torture, canary zero-leak,
  catalog routing, and deterministic zip packaging.
- [ ] **Reproducible package & 3-asset release bundle (Gate C standard command)**:
  Run `python3 -B scripts/build_release_bundle.py` (which wraps `scripts/package_skill.py`,
  builds `agent-skills-setup-<ver>.zip`, `skills-repo-v<ver>-bundle.zip`, and
  `SHA256SUMS` twice in isolated directories outside the repo, verifies byte-for-byte
  identical SHA-256 digests, `0755` `scripts/migrate_context.py`, version parity,
  `SOURCE.txt` provenance, and zero credential markers or `dev/`/`evals/`/`docs/`/`tests/`/`__pycache__`/`.acb` content).
- [ ] **GitHub CI & PR readiness**: Open PR to `main` passes all required branch-protection
  checks (`Validate (ubuntu-latest)`, `Validate (windows-latest)`, `Validate (macos-26)`),
  Python `3.11`/`3.13` matrix jobs, and CodeQL; parallel PRs are triaged/reconciled and
  `main` linear history is preserved (squash-merge).
- [ ] **Honest verification status**: Cross-OS CI evidence and any real host-agent /
  native IDE verification runs from `evals/client-matrix.json` are recorded honestly in
  [validation-status.md](validation-status.md) (unrun checks explicitly remain `not-run`).
- [ ] **Full version & boundary parity**: Version, security behavior, and verified
  boundary match across [SKILL.md](../skills/agent-skills-setup/SKILL.md),
  `skills/agent-skills-setup/scripts/migrate_context.py`, [CHANGELOG.md](../CHANGELOG.md),
  [README.md](../README.md), [README.zh-CN.md](../README.zh-CN.md),
  [README.ja-JP.md](../README.ja-JP.md), [README.es.md](../README.es.md),
  [llms.txt](../llms.txt), [llms-full.txt](../llms-full.txt), [SECURITY.md](../SECURITY.md),
  [SUPPORT.md](../SUPPORT.md), and [validation-status.md](validation-status.md).
- [ ] **Explicit owner approval (HITL Gates A–D)**: Owner sign-off recorded per
  [team-loop.md](team-loop.md) for (A) push/PR, (B) merge to `main` & branch cleanup,
  (C) Git tag, GitHub Release & optional marketplace upload, and (D) external promotion.
