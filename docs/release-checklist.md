# Release and publication gate

Target release version: **`0.11.5`** (dogfooding `scripts/build_release_bundle.py` as
the standard Gate C double-build pipeline).

Prior published release: **`v0.11.4` (`2026-12-19`)** — immutable `main` commit
`c9e6bfd93f58baf9275afd354c3fe6d2ec482476` (PR `#46`, `13/13` cross-OS CI + CodeQL
checks passed; Draft PR `#45` closed as superseded; live release at
`https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4`):

- `agent-skills-setup-0.11.4.zip`: `sha256:d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`
- `skills-repo-v0.11.4-bundle.zip`: `sha256:b91227f2ab921726978e402838816dfce2087c0ae2dfc44e7b24ec2e99e935f4`
- `SHA256SUMS`: `sha256:17af5c0dd20f956c3653cf3a5e5d687c0c3e7a330734327716ba54dc737bc2c1`

Do not tag, create a GitHub release, upload a marketplace archive, or announce
compatibility for `v0.11.5` (or any subsequent version) until the owner separately
authorizes publication and every gate item below is re-verified on the exact release
commit.

## Repeatable Release Gate (`v0.11.5+`)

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
