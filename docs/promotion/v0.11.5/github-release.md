> **PUBLISHED — LIVE ON GITHUB RELEASES (`2026-12-19`)**
>
> - **Release Title**: `Agent Skills Setup v0.11.5`
> - **Tag**: `v0.11.5`
> - **Live URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
> - **Immutable Source Commit**: `66290f714dae67766bf13e8b6fb8efe0462c27d0` (squash-merge of PR `#48`, first-shot `13/13` cross-OS CI + CodeQL checks green)
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build matched byte-for-byte):
>   - `agent-skills-setup-0.11.5.zip`: `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
>   - `skills-repo-v0.11.5-bundle.zip`: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
>   - `SHA256SUMS`: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`

---

Release for immutable source commit `66290f714dae67766bf13e8b6fb8efe0462c27d0`. The install ZIP (`agent-skills-setup-0.11.5.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`). The release bundle (`skills-repo-v0.11.5-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Built and double-verified via `scripts/build_release_bundle.py`; two isolated builds matched byte-for-byte. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.11.4`

### Runtime & CLI Reliability
- **Consistent mixed-key JSON/TOML settings conflict reporting**: When restoring settings where some keys are new and others conflict with existing target values, `migrate_context.py` still adds non-conflicting keys while consistently reporting `outcome="conflict"` (exit `3` under `--strict-conflicts`) with explicit notes across `--dry-run`, first apply, and repeat runs.
- **Selective device restore (`import-device --categories`)**: Filter device-transfer restores by category (for example `--categories skills,mcp`) with full CSV validation (exit `2` on empty/comma-only input) and 100% backward-compatible `--categories all` default.

### Security Testing, CI & Onboarding
- **Expanded security & CLI blind-spot test suite**: Dedicated coverage for `--allow-broaden-scope` (including Zed shadow-check handling), `patch-mcp --dst-format`, `import-device` manifest tampering/corruption refusals (`missing_manifest`, `corrupt_manifest`, `duplicate_bundle_path`, `missing_bundle_file`, `path_traversal`), and `BackupManager` symlink/collision/overwrite refusals (closing all 32 CLI flags across `199` tests).
- **Documentation & CI polish**: Added a 5-row Troubleshooting & Safety Refusals quick reference and Windows Release-ZIP + `SHA256SUMS` install instructions across all 4 `README*.md` files and `llms-full.txt`, plus branch-safe CI concurrency cancellation on non-`main` runs.

## Verified Install (Pinned SHA)

Install **only** `skills/agent-skills-setup/` into your host agent's documented Skills directory (for example `.agents/skills/agent-skills-setup`, `.claude/skills/agent-skills-setup`, or `.cursor/skills/agent-skills-setup`):

```bash
git clone --depth 1 --branch v0.11.5 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.5 &&
  test "$(git -C /tmp/skills-repo-v0.11.5 rev-parse HEAD)" = "66290f714dae67766bf13e8b6fb8efe0462c27d0" &&
  cp -R /tmp/skills-repo-v0.11.5/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.5
```

**Windows / Release-ZIP alternative**: Download `agent-skills-setup-0.11.5.zip` and `SHA256SUMS` from https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5, verify the digest with `Get-FileHash -Algorithm SHA256`, and extract `agent-skills-setup/` into your client's Skills directory.

## Release Assets & Checksums

- `agent-skills-setup-0.11.5.zip` — canonical publishable Skill (`SKILL.md`, `references/`, `assets/`, `LICENSE`, `0755` `scripts/migrate_context.py`): `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
- `skills-repo-v0.11.5-bundle.zip` — Skill files + `llms.txt` + source provenance + per-file SHA-256: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
- `SHA256SUMS` — SHA-256 digests covering both ZIP archives: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Automated deterministic suite (`validate-all.sh` + 5-job GitHub CI across Ubuntu / macOS-26 / Windows + CodeQL: `199` tests covering contract, torture, canary zero-leak, security/tamper edge cases, E2E CLI, and reproducible `build_release_bundle.py`) | Passed (`13/13` first-shot CI + CodeQL checks on PR `#48`, squash commit `66290f714dae67766bf13e8b6fb8efe0462c27d0`) |
| Built-in profiles (40) & standalone product references (90) | Documented / declarative helper coverage — **not** live native-IDE runtime certification |
| Live native GUI IDE discovery/activation (`evals/client-matrix.json`) | `not-run` (tracked transparently in `docs/validation-status.md`) |

Full changelog: see `CHANGELOG.md` and `docs/validation-status.md`.
