> **READY FOR OWNER PUBLISH — NOT POSTED AUTOMATICALLY**
>
> - **Target channel**: X / Twitter developer thread (5 posts)
> - **Verified Release**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4 (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`)
> - **Verified Assets**: `agent-skills-setup-0.11.4.zip` (`sha256:d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`), `skills-repo-v0.11.4-bundle.zip` (`sha256:b91227f2ab921726978e402838816dfce2087c0ae2dfc44e7b24ec2e99e935f4`), `SHA256SUMS` (`sha256:17af5c0dd20f956c3653cf3a5e5d687c0c3e7a330734327716ba54dc737bc2c1`)

# X / Twitter Thread Draft (`v0.11.4`)

## Post 1 (Hook)
Stop pasting `.env` files and MCP API keys into an LLM chat just to move your AI coding setup to another IDE or a new laptop.

We just shipped `agent-skills-setup` v0.11.4 — a portable Agent Skill + zero-dependency Python stdlib script that migrates your rules, Skills, MCP servers, prompts, commands, agents, and keys out-of-band without leaking a single secret into LLM context.

https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4

## Post 2 (How Zero-Context-Leak Works)
Why not let the coding agent read `.env` or `mcp.json` directly? Because raw tokens land in prompt history, logs, and transcripts.

Instead, your agent invokes `migrate_context.py`:
- Copies secrets disk-to-disk (`0700`/`0600` on POSIX, verified private ACLs on Windows)
- Refuses silent secret writes into Git-tracked files
- Prints ONLY variable names, `has_secrets`, and `sha256[:8]` prefixes on stdout
- Supports `--redact-secrets` whenever you want env placeholders instead

## Post 3 (One-Sentence Workflows)
Once installed in `.claude/skills/`, `.cursor/skills/`, or `.agents/skills/`, you just ask your agent:
- "Migrate my Cursor rules, Skills, and MCP configs (including API keys) in this repo to Claude Code and Codex."
- "Migrate Cursor MCP servers to VS Code, redacting all secrets into env placeholders."
- "I'm changing computers — export my AI coding configs and keys into `~/context-transfer`."

Preview any run with zero writes using `--dry-run`.

## Post 4 (Scope & Honest Boundaries)
What's inside v0.11.4:
- 40 built-in declarative profiles (`inspect --list-profiles`), including 3-way Antigravity / Claude Code / Codex equivalence
- 90 standalone per-product references (+ 25 category sub-files)
- 3 composable primitives (`sync-skills`, `patch-mcp`, `copy-files`) for everything else
- Zero stray `.migration-review/` folders, zero telemetry, zero daemon

Honest note: cross-OS CI (Ubuntu, macOS, Windows + CodeQL) and deterministic contract/torture/canary zero-leak/packaging checks are green, while live native GUI IDE runtime tests (`evals/client-matrix.json`) remain honestly marked `not-run`.

## Post 5 (Pinned-SHA Install CTA)
Never run an unverified migrator. Install only `skills/agent-skills-setup/` pinned to release commit `c9e6bfd93f58baf9275afd354c3fe6d2ec482476`, verify `SHA256SUMS`, inspect the single stdlib Python file yourself, and tell us which `source -> target` IDE pair you want prioritized for real-machine validation next:

https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4
