> **ACTIVE TRACKING SHEET — LAUNCH BASELINE RECORDED (`2026-12-19`)**
>
> Internal operating sheet for `growth` feeding verified post-release signals back into `dev`, `qa`, and `ops` in Cycle 2+.

# `v0.11.4` Growth Feedback Loop & Measurement Plan

## 1. Launch Baseline (`2026-12-19`)

- **Release Tag**: `v0.11.4` (`--latest`)
- **Live Release URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4
- **Immutable Source Commit**: `c9e6bfd93f58baf9275afd354c3fe6d2ec482476` (squash-merge of PR `#46`, `13/13` cross-OS CI + CodeQL checks green)
- **Verified Asset Digests** (two isolated deterministic builds matched byte-for-byte):
  - `agent-skills-setup-0.11.4.zip`: `sha256:d21a36a9b5062ad3b245830da22c07ea540f82e47c6caf2ce8a1e9b3d6f13b8d`
  - `skills-repo-v0.11.4-bundle.zip`: `sha256:b91227f2ab921726978e402838816dfce2087c0ae2dfc44e7b24ec2e99e935f4`
  - `SHA256SUMS`: `sha256:17af5c0dd20f956c3653cf3a5e5d687c0c3e7a330734327716ba54dc737bc2c1`
- **Gate Status**:
  - Gates A–C (PR, 13/13 CI, squash-merge, tag `v0.11.4`, GitHub Release): **COMPLETE (`2026-12-19`)**
  - Gate D (External community posts: `x-twitter-thread.md`, `hn-reddit-show.md`, `zh-community.md`): **READY FOR OWNER PUBLISH — NOT POSTED AUTOMATICALLY**

## 2. Measurable Signals (Zero Telemetry — Public/Opt-In Only)

Because `agent-skills-setup` ships zero runtime telemetry by design, growth signals come strictly from public GitHub/community channels:

| Signal | Source | Target Owner | Action Triggered |
| --- | --- | --- | --- |
| Top requested `source -> target` IDE/CLI pairs | GitHub Issues, Discussions, HN/Reddit/V2EX replies | `qa` + `dev` | Prioritize top 5 requested pairs in `evals/client-matrix.json` real-machine runs and profile polish |
| Recurring install or CLI refusal friction (`unsafe_windows_acl`, Git-tracked secret refusal, `agent_handoff` confusion, Python 3.11+ bootstrap) | Issues & comment threads | `growth` + `dev` | Add crisp troubleshooting FAQ to READMEs + tighten CLI error hints in `migrate_context.py` |
| Organic traffic, top referrers, release asset downloads (`SHA256SUMS` / zip) | GitHub Traffic & Releases API (read-only) | `growth` + `ops` | Compare channel conversion (GitHub Release vs X vs HN/Reddit vs ZH communities) for next release |
| AI-search / GEO accuracy (how coding assistants & AI search describe `agent-skills-setup`) | Periodic spot-checks against `llms.txt` / `llms-full.txt` facts | `growth` | Fix any stale/ambiguous phrasing causing AI tools to hallucinate runtime certification or retired `.acb` / `.migration-review/` features |
| Language-specific onboarding gaps (EN / ZH / JA / ES) | Non-English Issues & PRs | `growth` | Keep all 4 `README*.md` files at strict structural & factual parity every cycle |

## 3. Post-Release Checkpoints

1. **Day 0 (`2026-12-19`)**: GitHub Release live, all 4 `README*.md` + `llms*.txt` pinned to `v0.11.4` (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`), and external posts staged for owner Gate D review.
2. **Day +7 (`2026-12-26`, Cycle 3 Audit Input)**: Read `gh release view v0.11.4` download counts, GitHub Issues/Discussions, and community replies; summarize top 5 requested IDE pairs, top 3 friction points, and any GEO/doc drift for `@coordinator`.
