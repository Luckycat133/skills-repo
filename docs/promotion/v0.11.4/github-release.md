> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> Target channel: GitHub Release (`Luckycat133/skills-repo` tag `v0.11.4`).
> Fill `<RELEASE_SHA>` and `<ARCHIVE_SHA256>` only after Gate B (squash-merge to `main`) and Gate C (owner tag approval).

# `agent-skills-setup` v0.11.4

Portable [Agent Skill](https://agentskills.io/specification) + zero-dependency Python 3.11+ stdlib helper (`scripts/migrate_context.py`) for migrating AI coding rules, Agent Skills, MCP servers, prompts, commands, workflows, custom agents, hooks, authored memory, and `.env` / MCP secrets across IDEs, CLIs, and computers — **without exposing raw secret values to LLM prompt context**.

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

Copy **only** `skills/agent-skills-setup/` into your client's Skills directory (replace `<RELEASE_SHA>` with the signed/tagged release commit before publishing):

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.4 &&
  test "$(git -C /tmp/skills-repo-v0.11.4 rev-parse HEAD)" = "<RELEASE_SHA>" &&
  cp -R /tmp/skills-repo-v0.11.4/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.4
```

## Release Assets & Checksums

- `agent-skills-setup-0.11.4.zip` — publishable Skill package (`SKILL.md`, `references/`, `assets/`, `LICENSE`, `0755` `scripts/migrate_context.py`)
- `skills-repo-v0.11.4-bundle.zip` — repository archive
- `SHA256SUMS` — SHA-256 digests (`<ARCHIVE_SHA256>`)

## Verification Boundary (Honest Status)

| Check | Status |
| --- | --- |
| Local & CI deterministic suite (`validate-all.sh`: contract, torture, canary zero-leak, E2E CLI, reproducible `package_skill.py`) | Verify green on exact release commit across Ubuntu / macOS / Windows before publishing |
| Built-in profiles (40) & standalone product references (90) | Documented / declarative helper coverage — **not** live native-IDE runtime certification |
| Live native GUI IDE discovery/activation (`evals/client-matrix.json`) | `not-run` (tracked transparently in `docs/validation-status.md`) |

Full changelog: see `CHANGELOG.md` and `docs/validation-status.md`.
