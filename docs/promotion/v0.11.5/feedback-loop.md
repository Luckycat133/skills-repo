> **ACTIVE TRACKING SHEET — LAUNCH BASELINE RECORDED (`2026-12-19`)**
>
> Internal operating sheet for `growth` feeding verified post-release signals back into `dev`, `qa`, and `ops` for Cycle 4 / `v0.12.0+`.

# `v0.11.5` Growth Feedback Loop & Measurement Plan

## 1. Launch Baseline (`2026-12-19`)

- **Release Tag**: `v0.11.5` (`--latest`)
- **Live Release URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
- **Immutable Source Commit**: `66290f714dae67766bf13e8b6fb8efe0462c27d0` (squash-merge of PR `#48`, first-shot `13/13` cross-OS CI + CodeQL checks green, `199` tests covering all `32` CLI flags)
- **Verified Asset Digests** (`scripts/build_release_bundle.py` double-build matched byte-for-byte):
  - `agent-skills-setup-0.11.5.zip`: `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
  - `skills-repo-v0.11.5-bundle.zip`: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
  - `SHA256SUMS`: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`
- **Gate Status**:
  - Gates A–C (PR `#48`, 13/13 CI, squash-merge, tag `v0.11.5`, `scripts/build_release_bundle.py`, GitHub Release): **COMPLETE (`2026-12-19`)**
  - Gate D (External community posts: `x-twitter-thread.md`, `hn-reddit-show.md`, `zh-community.md`): **READY FOR OWNER PUBLISH — NOT POSTED AUTOMATICALLY**

## 2. Measurable Signals (Zero Telemetry — Public/Opt-In Only)

Because `agent-skills-setup` ships zero runtime telemetry by design, growth signals come strictly from public GitHub/community channels:

| Signal | Source | Target Owner | Action Triggered |
| --- | --- | --- | --- |
| Top requested `source -> target` IDE/CLI pairs | GitHub Issues, Discussions, HN/Reddit/V2EX replies | `qa` + `dev` | Prioritize top 5 requested pairs in `evals/client-matrix.json` real-machine runs and profile polish |
| Recurring install or CLI refusal friction (`unsafe_windows_acl`, Git-tracked secret refusal, `agent_handoff`, Python 3.11+ bootstrap, `--categories`) | Issues & comment threads | `growth` + `dev` | Expand README Troubleshooting FAQ + tighten CLI error hints in `migrate_context.py` |
| Organic traffic, top referrers, release asset downloads (`SHA256SUMS` / zip) | GitHub Traffic & Releases API (read-only) | `growth` + `ops` | Compare channel conversion (GitHub Release vs X vs HN/Reddit vs ZH communities) for `v0.12.0` |
| AI-search / GEO accuracy (how coding assistants & AI search describe `agent-skills-setup`) | Periodic spot-checks against `llms.txt` / `llms-full.txt` facts | `growth` | Fix any stale/ambiguous phrasing causing AI tools to hallucinate runtime certification or retired `.acb` / `.migration-review/` features |
| Language-specific onboarding gaps (EN / ZH / JA / ES) | Non-English Issues & PRs | `growth` | Keep all 4 `README*.md` files at strict structural & factual parity every cycle |

## 3. Post-Release Checkpoints

1. **Day 0 (`2026-12-19`)**: GitHub Release `v0.11.5` live, all 4 `README*.md` + `llms*.txt` pinned to `v0.11.5` (`66290f714dae67766bf13e8b6fb8efe0462c27d0`), and `docs/promotion/v0.11.5/` ready for owner Gate D review (`docs/promotion/v0.11.4/` preserved as historical archive).
2. **Day +7 (`2026-12-26`, Cycle 4 Audit Input)**: Read `gh release view v0.11.5` download counts, GitHub Issues/Discussions, and community replies; summarize top 5 requested IDE pairs, top 3 friction points, and any GEO/doc drift for `@coordinator`.
