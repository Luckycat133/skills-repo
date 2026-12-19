> **PUBLISHED — LIVE ON GITHUB RELEASES (`2026-12-19`)**
>
> - **Release Title**: `Agent Skills Setup v0.12.0`
> - **Tag**: `v0.12.0`
> - **Live URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.12.0
> - **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/54
> - **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup (`0.12.0` submitted)
> - **Immutable Source Commit**: `1eead0dd36ae3c5770471cdd2aa644c84e2a9d0b`
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build):
>   - `agent-skills-setup-0.12.0.zip`: `sha256:879e9132ca6532b52c8b2c6da234a7ae4c9cdb3240a8ca62a6e1905b7c5d803f`
>   - `skills-repo-v0.12.0-bundle.zip`: `sha256:7ff10b3529162812fa66665f809fe60dde580e0bd9fac3d7d5de5830d914ef19`
>   - `SHA256SUMS`: `sha256:50a677c316fc5fe81a3558c24f975a75fe6c5dfc9925bb8d071c03033aa0e7cd`

---

Published release for immutable source commit `1eead0dd36ae3c5770471cdd2aa644c84e2a9d0b` (PR #53, 13/13 cross-OS CI + CodeQL green). The install ZIP (`agent-skills-setup-0.12.0.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`, 130 files). The release bundle (`skills-repo-v0.12.0-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Two isolated deterministic builds matched byte-for-byte. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.11.5`

- **Full 91-product 2026-12-19 documentation audit**: Dedicated per-IDE research and separate independent review across all 90 existing products plus newly added **DeepSeek Harness (`deepseek-harness`)** (`91` standalone product references, `docs/research/catalog-2026-12-19.json`, `91` honest `not-run` rows in `evals/client-matrix.json`).
- **45 built-in declarative profiles (`40 -> 45`)**: Added `gitlab-duo`, `rovodev`, `blackbox`, `replit`, and `zencoder` in `scripts/migrate_context.py`.
- **Profile path refreshes**: Updated built-in discovery/config paths for `qoder-cn`, `copilot-cli`, `warp`, and `windsurf`.
- **202 automated tests green across Ubuntu, macOS, Windows, and Python 3.11–3.13 + CodeQL**.

## Verified Install (Pinned SHA)

```bash
git clone --depth 1 --branch v0.12.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.12.0 &&
  test "$(git -C /tmp/skills-repo-v0.12.0 rev-parse HEAD)" = "1eead0dd36ae3c5770471cdd2aa644c84e2a9d0b" &&
  cp -R /tmp/skills-repo-v0.12.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.12.0
```

## Release Assets & Checksums

- `agent-skills-setup-0.12.0.zip`: `sha256:879e9132ca6532b52c8b2c6da234a7ae4c9cdb3240a8ca62a6e1905b7c5d803f`
- `skills-repo-v0.12.0-bundle.zip`: `sha256:7ff10b3529162812fa66665f809fe60dde580e0bd9fac3d7d5de5830d914ef19`
- `SHA256SUMS`: `sha256:50a677c316fc5fe81a3558c24f975a75fe6c5dfc9925bb8d071c03033aa0e7cd`

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Cross-OS GitHub Actions CI (Ubuntu, macOS-26, Windows, py3.11–3.13) + CodeQL (`PR #53`) | **PASS (13/13 GREEN, 202 tests)** |
| `scripts/build_release_bundle.py` deterministic double-build (`130` Skill files) | **PASS** |
| `skills-ref`, 46 live host-agent evals, and 91-row native GUI matrix (`evals/client-matrix.json`) | **`NOT RUN`** (honestly tracked in `docs/validation-status.md`) |
