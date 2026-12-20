> **PUBLISHED — LIVE ON GITHUB RELEASES (`2026-12-20`)**
>
> - **Release Title**: `Agent Skills Setup v0.14.0`
> - **Tag**: `v0.14.0`
> - **Live URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0
> - **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/61
> - **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup (`0.14.0` submitted)
> - **Immutable Source Commit**: `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52`
> - **Verified Asset SHA-256 Digests** (`scripts/build_release_bundle.py` double-build):
>   - `agent-skills-setup-0.14.0.zip`: `sha256:7f73d0f63721a029d2fd7e3993466fe6464ec21889723a9852b7d535323680d7`
>   - `skills-repo-v0.14.0-bundle.zip`: `sha256:5393cd52be5136f149abfd5e44216a02f4d491485896154e6a70ebc4b60dbb3b`
>   - `SHA256SUMS`: `sha256:94cfff9b8242863be8d19165ad5d3c13c07be182a236c78068766e35b2ba0ccc`

---

Published release for immutable source commit `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52` (PR #60, 13/13 cross-OS CI + CodeQL green). The install ZIP (`agent-skills-setup-0.14.0.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`, 130 files). The release bundle (`skills-repo-v0.14.0-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Two isolated deterministic builds matched byte-for-byte. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.13.0`

- **Defense-in-Depth Import Security Hardening**: Re-enforces non-portable settings stripping (`hooks`, `permissions`, `bypassPermissions`, `apiKeyHelper`, `autoExecutionPolicy`, `toolPermission`, `approval_policy`, `sandbox_mode`, `notify`, `mcp_servers`) during `import-device` / `migrate` apply paths — preventing hand-edited or untrusted bundles from smuggling privilege/hook grants, with structured warnings and deferral on stripped-only payloads.
- **New Read-Only Zero-Leak `doctor` Subcommand**: `migrate_context.py doctor [--workspace .] [--scope all] [--summary] [--fail-on-issues]` (exit `4` on errors) audits Git-tracked secrets, broken symlinks, malformed JSON/JSONC/TOML configs, invalid `SKILL.md` folders, permissive POSIX secret file modes, and multi-IDE drift hints without writing files or exposing secret values.
- **New Top-Level `list-profiles` Subcommand**: `migrate_context.py list-profiles [--search QUERY]` lists all 55 built-in profiles and aliases directly as JSON.
- **ClawScan & Live Official-Link Fixes**: Removed unpinned `npx -y` bridge/installer wording across code and docs; hardened `scripts/check_doc_links.py` and fixed all broken/SSL-mismatched official source URLs (`0` broken links across 116 docs).
- **216 automated tests green across Ubuntu, macOS, Windows, and Python 3.11–3.13 + CodeQL**.

## Verified Install (Pinned SHA)

```bash
git clone --depth 1 --branch v0.14.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.14.0 &&
  test "$(git -C /tmp/skills-repo-v0.14.0 rev-parse HEAD)" = "cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52" &&
  cp -R /tmp/skills-repo-v0.14.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.14.0
```

## Release Assets & Checksums

- `agent-skills-setup-0.14.0.zip`: `sha256:7f73d0f63721a029d2fd7e3993466fe6464ec21889723a9852b7d535323680d7`
- `skills-repo-v0.14.0-bundle.zip`: `sha256:5393cd52be5136f149abfd5e44216a02f4d491485896154e6a70ebc4b60dbb3b`
- `SHA256SUMS`: `sha256:94cfff9b8242863be8d19165ad5d3c13c07be182a236c78068766e35b2ba0ccc`

