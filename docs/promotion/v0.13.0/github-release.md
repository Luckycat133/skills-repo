> **PUBLISHED — LIVE ON GITHUB RELEASES (`2026-12-20`)**
>
> - **Release Title**: `Agent Skills Setup v0.13.0`
> - **Tag**: `v0.13.0`
> - **Live URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.13.0
> - **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/58
> - **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup (`0.13.0` submitted)
> - **Immutable Source Commit**: `61955bb7f788de7d99537c2cfe86f594da2a9d60`
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build):
>   - `agent-skills-setup-0.13.0.zip`: `sha256:0630a2c02675b1b6e0fa32488a40e88e9f7392aa38e0d31cafb874b26e5395db`
>   - `skills-repo-v0.13.0-bundle.zip`: `sha256:25fadc34707db48324c0876010c323bc571337ea02dd5bb99064b9cf0e827448`
>   - `SHA256SUMS`: `sha256:c46bb95d3b458874b4e1ab1a51c6bc4bddb87b1eb2b78cfba7038d5f4ffbab4c`

---

Published release for immutable source commit `61955bb7f788de7d99537c2cfe86f594da2a9d60` (PR #57, 13/13 cross-OS CI + CodeQL green). The install ZIP (`agent-skills-setup-0.13.0.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`, 130 files). The release bundle (`skills-repo-v0.13.0-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Two isolated deterministic builds matched byte-for-byte. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.12.0`

- **New read-only `diff` subcommand**: Zero-write, zero-context-leak cross-IDE drift detection (`migrate_context.py diff --source <p> --target <p1,p2> [--summary] [--fail-on-drift]`, exit `3` on drift).
- **55 built-in declarative profiles (`45 -> 55`)**: Added `openclaw`, `hermes`, `trae-work`, `jetbrains-ai`, `ona` (`gitpod`), `codebuff` (`freebuff`), `amazon-q`, `firebase-studio`, `ibm-bob`, and `letta-code`.
- **Cross-IDE Hook Event Mapping Preview**: Structured `mapped_hook_events` preview on `agent_handoff` for `claude-code`, `cursor`, `antigravity`, and `kiro` (strictly inactive unless `--activate-hooks` is approved).
- **Weekly Official-Link Freshness Automation**: Added `scripts/check_doc_links.py` and `.github/workflows/docs-freshness.yml`.
- **210 automated tests green across Ubuntu, macOS, Windows, and Python 3.11–3.13 + CodeQL**.

## Verified Install (Pinned SHA)

```bash
git clone --depth 1 --branch v0.13.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.13.0 &&
  test "$(git -C /tmp/skills-repo-v0.13.0 rev-parse HEAD)" = "61955bb7f788de7d99537c2cfe86f594da2a9d60" &&
  cp -R /tmp/skills-repo-v0.13.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.13.0
```

## Release Assets & Checksums

- `agent-skills-setup-0.13.0.zip`: `sha256:0630a2c02675b1b6e0fa32488a40e88e9f7392aa38e0d31cafb874b26e5395db`
- `skills-repo-v0.13.0-bundle.zip`: `sha256:25fadc34707db48324c0876010c323bc571337ea02dd5bb99064b9cf0e827448`
- `SHA256SUMS`: `sha256:c46bb95d3b458874b4e1ab1a51c6bc4bddb87b1eb2b78cfba7038d5f4ffbab4c`

