> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> - **Release Title**: `Agent Skills Setup v0.11.4`
> - **Tag**: `v0.11.4`
> - **Placeholders to fill after Gate B (squash-merge to `main`) & asset build**:
>   - `<RELEASE_SHA>` — immutable 40-char `main` commit SHA tagged as `v0.11.4`
>   - `<SKILL_ZIP_SHA256>` — SHA-256 of `agent-skills-setup-0.11.4.zip`
>   - `<BUNDLE_ZIP_SHA256>` — SHA-256 of `skills-repo-v0.11.4-bundle.zip`
> - Everything below the `---` divider is ready to publish verbatim as the GitHub Release body (once placeholders are substituted and PR #45 inclusion is confirmed).

---

Release for immutable source commit `<RELEASE_SHA>`. The install ZIP (`agent-skills-setup-0.11.4.zip`) contains only the canonical Skill (`skills/agent-skills-setup/`). The release bundle (`skills-repo-v0.11.4-bundle.zip`) includes the same Skill files, `llms.txt`, source provenance, and per-file SHA-256; the accompanying `SHA256SUMS` covers both ZIPs. Two isolated builds matched. No user configuration or live native IDE acceptance is included.

## Highlights Since `v0.11.1`

### Zero-Context-Leak Security & Reliability
- **Windows private ACL enforcement**: Verifies directory and temporary file ACLs before writing private secrets/configs on Windows; refuses shared targets cleanly with `unsafe_windows_acl` while keeping original permissions intact.
- **Atomic writes & partial-write protection**: Completes partial OS writes before atomic replacement, rejects zero-progress writes, preserves prior targets on failure, and removes temporary files automatically.
- **Atomic device-transfer publishing**: `export-device` exposes the destination transfer folder only after all payloads and the SHA-256 manifest are written cleanly (no partial bundles left behind on write failures).
- **Native rule identity preservation**: Preserves distinct native rules of the same scope and activation type even when their names normalize to the same ID, while using portable filenames for instruction payloads.
- **Cross-source conflict isolation & safety hardening**: Prevents silent partial overwrites across conflicting multi-source rules or `sync-skills --scope all` collisions, locks MCP target reads/writes across JSON and TOML, forwards `--allow-git-tracked-secrets` and `--redact-secrets` consistently, restores workspace `.env*` on `import-device --profiles` subsets, and hardens `package_skill.py` against in-flight mutations, Unicode/case collisions, and trailing spaces/dots.

### Broader Coverage & Ergonomics
- **40 built-in declarative profiles** (`inspect --list-profiles`), including 3-way `Antigravity <-> Claude Code <-> Codex` equivalence, plus **90 standalone per-product references** (+ 25 progressive category sub-files).
- **3 composable generic primitives** (`sync-skills`, `patch-mcp`, `copy-files`) for any client outside the 40 built-in profiles.
- **Zero stray directories by default**: No default `.migration-review/` or `~/.agent-skills-setup-backups/` directories; hooks stay inactive as structured `agent_handoff` items unless `--activate-hooks` is explicitly passed, and rollback backups are opt-in via `--backup-dir`.

## Verified Install (Pinned SHA)

Install **only** `skills/agent-skills-setup/` into your host agent's documented Skills directory (for example `.agents/skills/agent-skills-setup`, `.claude/skills/agent-skills-setup`, or `.cursor/skills/agent-skills-setup`):

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.4 &&
  test "$(git -C /tmp/skills-repo-v0.11.4 rev-parse HEAD)" = "<RELEASE_SHA>" &&
  cp -R /tmp/skills-repo-v0.11.4/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.4
```

## Release Assets & Checksums

- `agent-skills-setup-0.11.4.zip` — canonical publishable Skill (`SKILL.md`, `references/`, `assets/`, `LICENSE`, `0755` `scripts/migrate_context.py`): `sha256:<SKILL_ZIP_SHA256>`
- `skills-repo-v0.11.4-bundle.zip` — Skill files + `llms.txt` + source provenance + per-file SHA-256: `sha256:<BUNDLE_ZIP_SHA256>`
- `SHA256SUMS` — SHA-256 digests covering both ZIP archives

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Automated deterministic suite (`validate-all.sh` + 5-job GitHub CI across Ubuntu / macOS / Windows: contract, torture, canary zero-leak, E2E CLI, reproducible `package_skill.py`) | Passed on exact release commit `<RELEASE_SHA>` |
| Built-in profiles (40) & standalone product references (90) | Documented / declarative helper coverage — **not** live native-IDE runtime certification |
| Live native GUI IDE discovery/activation (`evals/client-matrix.json`) | `not-run` (tracked transparently in `docs/validation-status.md`) |

Full changelog: see `CHANGELOG.md` and `docs/validation-status.md`.
