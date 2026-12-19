> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> - **Release Title**: `Agent Skills Setup v0.12.0`
> - **Tag**: `v0.12.0`
> - **Live URL**: pending publication (current published release: `https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5`)
> - **Immutable Source Commit**: `<RELEASE_SHA>`
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build):
>   - `agent-skills-setup-0.12.0.zip`: `sha256:<SKILL_ZIP_SHA256>`
>   - `skills-repo-v0.12.0-bundle.zip`: `sha256:<BUNDLE_ZIP_SHA256>`
>   - `SHA256SUMS`: `sha256:<SHA256SUMS_SHA256>`

---

Draft release for immutable source commit `<RELEASE_SHA>`. The install ZIP (`agent-skills-setup-0.12.0.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`). The release bundle (`skills-repo-v0.12.0-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.11.5`

### Catalog & Profile Expansion
- **Full 91-product audit (`2026-12-19`)**: Completed dedicated per-IDE research and independent review across all 91 standalone product references (including `deepseek-harness`), with 91 honest `not-run` native GUI rows in `evals/client-matrix.json`.
- **45 built-in declarative profiles (`40 -> 45`)**: Added `gitlab-duo`, `rovodev`, `blackbox`, `replit`, and `zencoder` in `migrate_context.py`.
- **Profile path refreshes**: Updated built-in profile paths and references for `qoder-cn`, `copilot-cli`, `warp`, and `windsurf`.

## Verified Install (Pinned SHA)

Install **only** `skills/agent-skills-setup/` into your host agent's documented Skills directory (for example `.agents/skills/agent-skills-setup`, `.claude/skills/agent-skills-setup`, or `.cursor/skills/agent-skills-setup`):

```bash
git clone --depth 1 --branch v0.11.5 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.5 &&
  test "$(git -C /tmp/skills-repo-v0.11.5 rev-parse HEAD)" = "66290f714dae67766bf13e8b6fb8efe0462c27d0" &&
  cp -R /tmp/skills-repo-v0.11.5/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.5
```

**Windows / Release-ZIP alternative**: After `v0.12.0` is published, download `agent-skills-setup-0.12.0.zip` and `SHA256SUMS` from GitHub Releases, verify the digest with `Get-FileHash -Algorithm SHA256`, and extract `agent-skills-setup/` into your client's Skills directory.

## Release Assets & Checksums

- `agent-skills-setup-0.12.0.zip` — canonical publishable Skill (`SKILL.md`, `references/`, `assets/`, `LICENSE`, `0755` `scripts/migrate_context.py`): `sha256:<SKILL_ZIP_SHA256>`
- `skills-repo-v0.12.0-bundle.zip` — Skill files + `llms.txt` + source provenance + per-file SHA-256: `sha256:<BUNDLE_ZIP_SHA256>`
- `SHA256SUMS` — SHA-256 digests covering both ZIP archives: `sha256:<SHA256SUMS_SHA256>`

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| `0.12.0` cross-OS GitHub Actions CI & `skills-ref` | `NOT RUN` (pending exact release commit CI run) |
| Built-in profiles (45) & standalone product references (91) | Documented / declarative helper coverage — **not** live native-IDE runtime certification |
| Live host-agent evals (46 cases) & native GUI IDE matrix (`evals/client-matrix.json`, 91 rows) | `not-run` (tracked transparently in `docs/validation-status.md`) |

Full changelog: see `CHANGELOG.md` and `docs/validation-status.md`.
