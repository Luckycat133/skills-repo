> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> - **Release Title**: `Agent Skills Setup v0.11.5`
> - **Tag**: `v0.11.5`
> - **Placeholders to fill after Gate B (squash-merge to `main`) & `scripts/build_release_bundle.py`**:
>   - `<RELEASE_SHA>` — immutable 40-char `main` commit SHA tagged as `v0.11.5`
>   - `<SKILL_ZIP_SHA256>` — SHA-256 of `agent-skills-setup-0.11.5.zip`
>   - `<BUNDLE_ZIP_SHA256>` — SHA-256 of `skills-repo-v0.11.5-bundle.zip`
> - Everything below the `---` divider is ready to publish verbatim as the GitHub Release body once placeholders are substituted.

---

Release for immutable source commit `<RELEASE_SHA>`. The install ZIP (`agent-skills-setup-0.11.5.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`). The release bundle (`skills-repo-v0.11.5-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Built and double-verified via `scripts/build_release_bundle.py`; two isolated builds matched byte-for-byte. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.11.4`

### Runtime & CLI Reliability
- **Consistent mixed-key JSON/TOML settings conflict reporting**: When restoring settings where some keys are new and others conflict with existing target values, `migrate_context.py` still adds non-conflicting keys while consistently reporting `outcome="conflict"` (exit `3` under `--strict-conflicts`) with explicit notes across `--dry-run`, first apply, and repeat runs.
- **Selective device restore (`import-device --categories`)**: Filter device-transfer restores by category (for example `--categories skills,mcp`) with full CSV validation (exit `2` on empty/comma-only input) and 100% backward-compatible `--categories all` default.

### Security Testing, CI & Onboarding
- **Expanded security & CLI blind-spot test suite**: Dedicated coverage for `--allow-broaden-scope` (including Zed shadow-check handling), `patch-mcp --dst-format`, `import-device` manifest tampering/corruption refusals (`missing_manifest`, `corrupt_manifest`, `duplicate_bundle_path`, `missing_bundle_file`, `path_traversal`), and `BackupManager` symlink/collision/overwrite refusals.
- **Documentation & CI polish**: Added a 5-row Troubleshooting & Safety Refusals quick reference and Windows Release-ZIP + `SHA256SUMS` install instructions across all 4 `README*.md` files and `llms-full.txt`, plus branch-safe CI concurrency cancellation on non-`main` runs.

## Verified Install (Pinned SHA)

Install **only** `skills/agent-skills-setup/` into your host agent's documented Skills directory (for example `.agents/skills/agent-skills-setup`, `.claude/skills/agent-skills-setup`, or `.cursor/skills/agent-skills-setup`):

```bash
git clone --depth 1 --branch v0.11.5 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.5 &&
  test "$(git -C /tmp/skills-repo-v0.11.5 rev-parse HEAD)" = "<RELEASE_SHA>" &&
  cp -R /tmp/skills-repo-v0.11.5/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.5
```

**Windows / Release-ZIP alternative**: Download `agent-skills-setup-0.11.5.zip` and `SHA256SUMS` below, verify the digest with `Get-FileHash -Algorithm SHA256`, and extract `agent-skills-setup/` into your client's Skills directory.

## Release Assets & Checksums

- `agent-skills-setup-0.11.5.zip` — canonical publishable Skill (`SKILL.md`, `references/`, `assets/`, `LICENSE`, `0755` `scripts/migrate_context.py`): `sha256:<SKILL_ZIP_SHA256>`
- `skills-repo-v0.11.5-bundle.zip` — Skill files + `llms.txt` + source provenance + per-file SHA-256: `sha256:<BUNDLE_ZIP_SHA256>`
- `SHA256SUMS` — SHA-256 digests covering both ZIP archives

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Automated deterministic suite (`validate-all.sh` + 5-job GitHub CI across Ubuntu / macOS-26 / Windows + CodeQL: contract, torture, canary zero-leak, security/tamper edge cases, E2E CLI, reproducible `build_release_bundle.py`) | Passed on exact release commit `<RELEASE_SHA>` |
| Built-in profiles (40) & standalone product references (90) | Documented / declarative helper coverage — **not** live native-IDE runtime certification |
| Live native GUI IDE discovery/activation (`evals/client-matrix.json`) | `not-run` (tracked transparently in `docs/validation-status.md`) |

Full changelog: see `CHANGELOG.md` and `docs/validation-status.md`.
