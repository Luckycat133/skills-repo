> **DRAFT — PENDING RELEASE (`0.13.0`)**
>
> - **Release Title**: `Agent Skills Setup v0.13.0`
> - **Tag**: `v0.13.0`
> - **Live URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.13.0
> - **Immutable Source Commit**: `<RELEASE_SHA>`
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build):
>   - `agent-skills-setup-0.13.0.zip`: `sha256:<SKILL_ZIP_SHA256>`
>   - `skills-repo-v0.13.0-bundle.zip`: `sha256:<BUNDLE_ZIP_SHA256>`
>   - `SHA256SUMS`: `sha256:<SHA256SUMS_SHA256>`

---

Release notes draft for immutable source commit `<RELEASE_SHA>`. The install ZIP (`agent-skills-setup-0.13.0.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`). The release bundle (`skills-repo-v0.13.0-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.12.0`

- **55 built-in declarative profiles (`45 -> 55`)**: Added `openclaw`, `hermes`, `trae-work`, `jetbrains-ai`, `ona`, `codebuff`, `amazon-q`, `firebase-studio`, `ibm-bob`, and `letta-code` in `scripts/migrate_context.py`.
- **8 CLI subcommands (`+diff`)**: Added zero-write, zero-context-leak `diff --source <p> --target <p1,p2> [--summary] [--fail-on-drift]` for daily multi-IDE drift checks.
- **Cross-IDE hook event mapping preview**: Structured mapping preview for `Claude Code`, `Cursor`, `Antigravity`, and `Kiro`, strictly inactive by default unless `--activate-hooks` is approved.
- **Weekly official-link freshness workflow**: Added `docs-freshness.yml` and `scripts/check_doc_links.py` on top of the `2026-12-19` 91-product audit.

## Verified Install (Pinned SHA)

```bash
git clone --depth 1 --branch v0.13.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.13.0 &&
  test "$(git -C /tmp/skills-repo-v0.13.0 rev-parse HEAD)" = "<RELEASE_SHA>" &&
  cp -R /tmp/skills-repo-v0.13.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.13.0
```

## Release Assets & Checksums

- `agent-skills-setup-0.13.0.zip`: `sha256:<SKILL_ZIP_SHA256>`
- `skills-repo-v0.13.0-bundle.zip`: `sha256:<BUNDLE_ZIP_SHA256>`
- `SHA256SUMS`: `sha256:<SHA256SUMS_SHA256>`

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Cross-OS GitHub Actions CI (Ubuntu, macOS-26, Windows, py3.11-3.13) + CodeQL | **Pending release tag run** |
| `scripts/build_release_bundle.py` deterministic double-build | **Pending release tag run** |
| `skills-ref`, live host-agent evals, and 91-row native GUI matrix (`evals/client-matrix.json`) | **`NOT RUN`** (honestly tracked in `docs/validation-status.md`) |
