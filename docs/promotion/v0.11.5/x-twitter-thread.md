> **READY FOR OWNER PUBLISH — NOT POSTED AUTOMATICALLY**
>
> - **Target channel**: X / Twitter developer thread (5 posts)
> - **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5 (`66290f714dae67766bf13e8b6fb8efe0462c27d0`)
> - **ClawHub**: https://clawhub.ai/Luckycat133/agent-skills-setup *(confirm async security scan promoted `0.11.5` to `latest` before posting)*
> - **GitHub Discussion**: https://github.com/Luckycat133/skills-repo/discussions/50
> - **Verified Assets**: `agent-skills-setup-0.11.5.zip` (`sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`), `skills-repo-v0.11.5-bundle.zip` (`sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`), `SHA256SUMS` (`sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`)

# X / Twitter Thread Draft (`v0.11.5`)

## Post 1 (Hook)
Stop pasting `.env` files and MCP API keys into an LLM chat just to move your AI coding setup to another IDE or a new laptop.

We just shipped `agent-skills-setup` v0.11.5 — a portable Agent Skill + zero-dependency Python stdlib script that migrates your rules, Skills, MCP servers, prompts, commands, agents, and keys out-of-band without leaking a single secret into LLM context.

https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5

## Post 2 (How Zero-Context-Leak Works)
Why not let the coding agent read `.env` or `mcp.json` directly? Because raw tokens land in prompt history, logs, and transcripts.

Instead, your agent invokes `migrate_context.py`:
- Copies secrets disk-to-disk (`0700`/`0600` on POSIX, verified private ACLs on Windows)
- Refuses silent secret writes into Git-tracked files
- Prints ONLY variable names, `has_secrets`, and `sha256[:8]` prefixes on stdout
- Supports `--redact-secrets` whenever you want env placeholders instead

## Post 3 (One-Sentence Workflows + Selective Restore)
Once installed in `.claude/skills/`, `.cursor/skills/`, or `.agents/skills/`, just ask your agent:
- "Migrate my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."
- "Migrate Cursor MCP servers to VS Code, redacting all secrets into env placeholders."
- "Export my AI coding configs and keys into `~/context-transfer`."

New in v0.11.5: selective `import-device --categories skills,mcp` restores + strict mixed-key settings conflict reporting (`--strict-conflicts`). Preview anything with `--dry-run`.

## Post 4 (Scope & Honest Boundaries)
What's inside v0.11.5:
- 40 built-in declarative profiles (`inspect --list-profiles`), including 3-way Antigravity / Claude Code / Codex equivalence
- 90 standalone per-product references (+ 25 category sub-files)
- 3 composable primitives (`sync-skills`, `patch-mcp`, `copy-files`) for everything else
- Zero stray `.migration-review/` folders, zero telemetry, zero daemon

Honest note: 199 automated tests (all 32 CLI flags, canary zero-leak, manifest tamper/backup safety, reproducible bundling) passed 13/13 across Ubuntu, macOS, Windows + CodeQL, while live native GUI IDE runtime tests (`evals/client-matrix.json`) remain honestly marked `not-run`.

## Post 5 (Pinned-SHA Install CTA)
Never run an unverified migrator. Install only `skills/agent-skills-setup/` pinned to release commit `66290f714dae67766bf13e8b6fb8efe0462c27d0` (or verify `agent-skills-setup-0.11.5.zip` against `SHA256SUMS`), inspect the single stdlib Python file yourself, and tell us which `source -> target` IDE pair you want prioritized for real-machine validation next:

Release: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
ClawHub: https://clawhub.ai/Luckycat133/agent-skills-setup
Discussion: https://github.com/Luckycat133/skills-repo/discussions/50
