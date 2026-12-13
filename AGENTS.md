# Agent Skills Setup
Read [maintenance guidance](dev/skills/maintain-agent-skills-setup/SKILL.md). This repo ships an agent-led context migration Skill. Only skills/agent-skills-setup/ ships: SKILL.md, references/, assets/, LICENSE and one Python 3.11+ stdlib helper, scripts/migrate_context.py. Keep maintainer tools and evals outside. Never restore .acb, signing/key services, SQLite stores, daemons, auto-installers, telemetry, bulk self-copy or a fabricated 90×90 matrix.

## Migration
- Verify the stable reviewed release and immutable revision before running the helper. For transfers and archives, use the verified script. Agents must not read `.env` files or other secret sources directly.
- Move secrets disk-to-disk by default, or use --redact-secrets on request. No raw values in prompts, stdout, stderr or MIGRATION.md. Use 0700 directories and 0600 files for secrets, private backups and transfers. Block silent secret writes to tracked files. Exclude chats, transcripts, databases, caches, indexes and trust or approval grants.
- Inventory every requested type. Verify unknown formats against sources. Preserve scope, activation, restrictions, user memory and unrelated files. Keep the migration script current with new profiles, paths or conversions and bump metadata.version for published behavior changes.

## Verification
Run `bash validate-all.sh`. Distinguish structural/script checks and references/products.md entries from native IDE or GUI verification. Report unrun checks. Use focused branch commits, protect main. Releases, uploads, account changes and payment requests require separate authorization.
