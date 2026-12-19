# Release and publication gate

Target release version: **`0.11.4`**. Do not tag, create a GitHub release,
upload a marketplace archive, or announce compatibility until the owner separately
authorizes publication and the items below are reviewed.

## Gate

Completed checks on earlier revisions are historical evidence only. Re-run validation on
the exact candidate revision before publication. Source version approval is not
authorization to publish.

- [ ] **Repository hygiene**: Zero tracked `.agent-context-migration/` or backup/staging
  artifacts, zero broken symlinks, zero `__pycache__`/`*.pyc` inside
  `skills/agent-skills-setup/`, and clean `git status`.
- [ ] **Local validation**: `bash validate-all.sh` passes on the exact release commit
  (`0` failures/errors, `>0` tests executed), covering unit, torture, canary zero-leak,
  catalog routing, and deterministic zip packaging.
- [ ] **Reproducible package & release assets**:
  `python3 -B scripts/package_skill.py --output <outside-repo>/agent-skills-setup-<ver>.zip`
  builds reproducibly (identical SHA-256 on back-to-back runs) with `SKILL.md`,
  `references/`, `assets/`, `LICENSE`, and `0755` `scripts/migrate_context.py`, and zero
  `dev/`, `evals/`, `docs/`, `tests/`, `__pycache__/`, or `.acb` content. Match the
  established GitHub Release asset set (`agent-skills-setup-<ver>.zip`,
  `skills-repo-v<ver>-bundle.zip`, and `SHA256SUMS`).
- [ ] **GitHub CI & PR readiness**: Open PR to `main` passes all required branch-protection
  checks (`Validate (ubuntu-latest)`, `Validate (windows-latest)`, `Validate (macos-26)`),
  Python `3.11`/`3.13` matrix jobs, and CodeQL; parallel PR triage complete (Draft PR `#45`
  already integrated via `20f8fb3` — close as superseded after Gate B squash-merge) and
  `main` linear history is preserved (squash-merge).
- [ ] **Honest verification status**: Real host-agent / native GUI IDE verification runs
  from `evals/client-matrix.json` are recorded honestly in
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
