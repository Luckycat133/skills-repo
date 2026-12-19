> **DRAFT — DO NOT PUBLISH WITHOUT OWNER APPROVAL**
>
> Internal operating sheet for `growth` feeding verified post-release signals back into `dev`, `qa`, and `ops` in Cycle 2+.

# `v0.11.4` Growth Feedback Loop & Measurement Plan

## 1. Measurable Signals (Zero Telemetry — Public/Opt-In Only)

Because `agent-skills-setup` ships zero runtime telemetry by design, growth signals come strictly from public GitHub/community channels:

| Signal | Source | Target Owner | Action Triggered |
| --- | --- | --- | --- |
| Top requested `source -> target` IDE/CLI pairs | GitHub Issues, Discussions, HN/Reddit/V2EX replies | `qa` + `dev` | Prioritize top 5 requested pairs in `evals/client-matrix.json` real-machine runs and profile polish |
| Recurring install or CLI refusal friction (`unsafe_windows_acl`, Git-tracked secret refusal, `agent_handoff` confusion, Python 3.11+ bootstrap) | Issues & comment threads | `growth` + `dev` | Add crisp troubleshooting FAQ to READMEs + tighten CLI error hints in `migrate_context.py` |
| Organic traffic, top referrers, release asset downloads (`SHA256SUMS` / zip) | GitHub Traffic & Releases API (read-only) | `growth` + `ops` | Compare channel conversion (GitHub Release vs X vs HN/Reddit vs ZH communities) for next release |
| AI-search / GEO accuracy (how coding assistants & AI search describe `agent-skills-setup`) | Periodic spot-checks against `llms.txt` / `llms-full.txt` facts | `growth` | Fix any stale/ambiguous phrasing causing AI tools to hallucinate runtime certification or retired `.acb` / `.migration-review/` features |
| Language-specific onboarding gaps (EN / ZH / JA / ES) | Non-English Issues & PRs | `growth` | Keep all 4 `README*.md` files at strict structural & factual parity every cycle |

## 2. Release Cadence Gate Alignment

1. **Before Gate C (Pre-Release)**: Keep all drafts in `docs/promotion/v0.11.4/` strictly local (`DRAFT`). Verify every factual claim against `CHANGELOG.md`, `docs/validation-status.md`, and `tests/test_skill_contract.py`.
2. **After Gate C (Tag + Release Live)**: Fill `<RELEASE_SHA>`, `<ARCHIVE_SHA256>`, and `<RELEASE_URL>` in the local drafts; present final copies to the owner for explicit **Gate D** approval per channel.
3. **7 Days Post-Release (Cycle 2 Audit Input)**: Summarize top 5 requested IDE pairs, top 3 user friction points, and any GEO/doc drift into `@coordinator` for Cycle 2 planning.
