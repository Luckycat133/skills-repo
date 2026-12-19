# Acceptance criteria

A migration succeeds only when intended user content arrives in a target surface
that recognizes it, with no silent scope, activation, invocation, or permission
widening. Unsupported fields become explicit losses or parked drafts.

Required invariants:
- Source files unchanged; unrelated target settings, comments, and sibling objects preserved.
- Independent non-conflicting objects apply even when one sibling conflicts; same-content re-run is a `noop`.
- Sensitive credentials (API keys, MCP `env`/headers, `.env*` files) transfer strictly out-of-band on disk in `0700` directories / `0600` files by default (or are stripped when `--redact-secrets` is requested), with **zero** raw secret exposure in LLM context, `stdout`, `stderr`, or `MIGRATION.md` (only key names and `sha256[:8]`).
- Git-tracked target files never silently receive literal secrets without explicit authorization or local-config routing.
- OAuth/session cookies, chat histories, transcripts, SQLite/LevelDB databases, caches, indexes, and approval/trust grants are always excluded.
- Executable hooks/workflows stay parked outside live discovery paths unless `--activate-hooks` is explicitly approved.
- Preview (`--dry-run`) performs zero filesystem writes and creates zero backup directories.

All requested context categories must be inventoried (`instructions`, `skills`, `prompts`,
`commands`, `agents`, `hooks`, `workflows`, `mcp`, `authored-memory-knowledge`,
`plugins-extensions`, `settings-policy-trust`). Unknown formats require official/local
evidence, never guessed paths.

Repository checks (`bash validate-all.sh`): entrypoints stay concise; links and `#anchors`
resolve; catalog Column 1 routes every canonical ID and alias; real-client status is
never fabricated; the publishable archive contains only the explicit allowlist
(`SKILL.md`, `references/`, `assets/`, `LICENSE`, and `scripts/migrate_context.py`),
excludes `dev/`, `evals/`, `docs/` and `tests/`, builds reproducibly, and preserves
an existing output. For targeted local test runs use
`PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p 'test_<name>.py' -v`.
For separately authorized GitHub Releases, build and double-verify all 3 deterministic
assets (`agent-skills-setup-<ver>.zip`, `skills-repo-v<ver>-bundle.zip`, `SHA256SUMS`)
with `python3 -B scripts/build_release_bundle.py --output-dir <new-empty-dir>`. When
recording size, report the byte length of the finished ZIP separately from the sum of its
uncompressed member sizes. The packaging checks enforce which files ship and impose no
fixed byte limit. Structural/script checks do not replace
[client-tests.md](client-tests.md).
