> **ACTIVE TRACKING SHEET — LAUNCH BASELINE & LIVE GATE D STATUS (`2026-12-19`)**
>
> Internal operating sheet for `growth` feeding verified post-release signals back into `dev`, `qa`, and `ops` for Cycle 4 / `v0.12.0+`.

# `v0.11.5` Growth Feedback Loop & Multi-Platform Status

## 1. Launch Baseline (`2026-12-19`)

- **Release Tag**: `v0.11.5` (`--latest`)
- **Live Release URL**: https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
- **Immutable Source Commit**: `66290f714dae67766bf13e8b6fb8efe0462c27d0` (squash-merge of PR `#48`, first-shot `13/13` cross-OS CI + CodeQL checks green, `199` tests covering all `32` CLI flags)
- **Verified Asset Digests** (`scripts/build_release_bundle.py` double-build matched byte-for-byte):
  - `agent-skills-setup-0.11.5.zip`: `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
  - `skills-repo-v0.11.5-bundle.zip`: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
  - `SHA256SUMS`: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`

## 2. Multi-Platform Publication Matrix (`2026-12-19`)

| Platform / Channel | URL | Verified Status | Notes |
| --- | --- | --- | --- |
| **GitHub Releases** | https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5 | **LIVE (`Latest`)** | 3 verified deterministic assets + `SHA256SUMS` (Gate C1 complete) |
| **GitHub Discussions** | https://github.com/Luckycat133/skills-repo/discussions/50 | **LIVE (`Announcements`)** | Official `Agent Skills Setup v0.11.5 Released` post (Gate C2 complete) |
| **ClawHub** | https://clawhub.ai/luckycat133/skills/agent-skills-setup | **PUBLISHED & VISUALLY VERIFIED LIVE (`v0.11.5`)** | Published from clean `git archive v0.11.5 skills/agent-skills-setup` (`129/129` files, `Latest: v0.11.5`, moderation verdict `clean`); visually verified rendering `v0.11.5` in Chrome via `https://clawhub.ai/Luckycat133/agent-skills-setup` |
| **X / Twitter (`@lucky_cat_233`)** | https://x.com/lucky_cat_233/status/2134247225253613965 | **PUBLISHED LIVE (Gate D)** | Plain-text `v0.11.5` release announcement with GitHub Release card verified on profile permalink |
| **Reddit (`r/ChatGPTCoding`)** | https://www.reddit.com/r/ChatGPTCoding/comments/1yolke6/opensource_agent_skill_to_migrate_rules_skills/ | **PUBLISHED LIVE (Gate D)** | Posted as `u/Ink_cat_llm` with flair `Resources And Tips`, linking GitHub Release `v0.11.5`, ClawHub, and Discussion `#50` (verified live, no mod filter/removal) |
| **Hacker News (`Show HN`)** | https://news.ycombinator.com/submit | **BLOCKED: login required** | Ready-to-paste draft retained in `docs/promotion/v0.11.5/hn-reddit-show.md` |
| **V2EX** | https://www.v2ex.com/write | **BLOCKED: Cloudflare verification** | Stopped immediately at Cloudflare security check per hard redline; ready-to-paste draft retained in `docs/promotion/v0.11.5/zh-community.md` |
| **Juejin (掘金)** | https://juejin.cn/ | **BLOCKED: login required** | Ready-to-paste draft retained in `docs/promotion/v0.11.5/zh-community.md` |
| **Zhihu (知乎)** | https://www.zhihu.com/ | **BLOCKED: login required** | SMS/password login wall; ready-to-paste draft retained in `docs/promotion/v0.11.5/zh-community.md` |
| **`skills.sh` (Vercel Directory)** | https://www.skills.sh/luckycat133/skills-repo/agent-skills-setup | **SOFT-404 (not yet directly indexed)** | Returns HTTP `200` Next.js soft-404 (`"404 agent-skills-setup isn't available in this repository"`) until indexed via `npx skills add Luckycat133/skills-repo --skill agent-skills-setup`; downstream `clawhub.ai/agent-skills-setup` mirror is indexed |

## 3. Measurable Signals (Zero Telemetry — Public/Opt-In Only)

Because `agent-skills-setup` ships zero runtime telemetry by design, growth signals come strictly from public GitHub, ClawHub, and community channels:

| Signal | Source | Target Owner | Action Triggered |
| --- | --- | --- | --- |
| Top requested `source -> target` IDE/CLI pairs | GitHub Issues, Discussion `#50`, X post, `r/ChatGPTCoding` thread, HN/V2EX replies | `qa` + `dev` | Prioritize top 5 requested pairs in `evals/client-matrix.json` real-machine runs and profile polish |
| Recurring install or CLI refusal friction (`unsafe_windows_acl`, Git-tracked secret refusal, `agent_handoff`, Python 3.11+ bootstrap, `--categories`) | Issues, Discussion `#50`, Reddit/X replies | `growth` + `dev` | Expand README Troubleshooting FAQ + tighten CLI error hints in `migrate_context.py` |
| Organic traffic, top referrers, release downloads (`SHA256SUMS` / zip) & ClawHub installs | GitHub Traffic/Releases API + ClawHub public stats (read-only) | `growth` + `ops` | Compare channel conversion (GitHub Release vs ClawHub vs Discussion vs X/Reddit) for `v0.12.0` |
| AI-search / GEO accuracy (how coding assistants & AI search describe `agent-skills-setup`) | Periodic spot-checks against `llms.txt` / `llms-full.txt` facts | `growth` | Fix any stale/ambiguous phrasing causing AI tools to hallucinate runtime certification or retired `.acb` / `.migration-review/` features |
| Language-specific onboarding gaps (EN / ZH / JA / ES) | Non-English Issues & PRs | `growth` | Keep all 4 `README*.md` files at strict structural & factual parity every cycle |

## 4. Post-Release Checkpoints

1. **Day 0 (`2026-12-19`)**: GitHub Release `v0.11.5` LIVE, Discussion `#50` LIVE, ClawHub `v0.11.5` visually verified LIVE, X (`@lucky_cat_233`) LIVE, Reddit `r/ChatGPTCoding` (`u/Ink_cat_llm`) LIVE; HN/Juejin/Zhihu (`login required`) and V2EX (`Cloudflare verification`) recorded honestly with ready-to-paste drafts retained.
2. **Day +7 (`2026-12-26`, Cycle 4 Audit Input)**: Read `gh release view v0.11.5` download counts, ClawHub `0.11.5` stats, GitHub Issues/Discussion `#50`, and X/Reddit replies; summarize top 5 requested IDE pairs, top 3 friction points, and any GEO/doc drift for `@coordinator`.
