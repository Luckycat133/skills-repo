> **ACTIVE TRACKING SHEET — LAUNCH BASELINE & MULTI-PLATFORM STATUS (`2026-12-19`)**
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
| **ClawHub** | https://clawhub.ai/Luckycat133/agent-skills-setup | **SUBMITTED (`0.11.5` pending async security scan)** | Submitted from clean `git archive v0.11.5 skills/agent-skills-setup` (`129/129` files, dry-run fingerprint `76da12bfc5e232da628dd373115a391b53d7d48e7938cd836acdb57f0780d6b6`); verify `latest=0.11.5` via `npx -y clawhub@latest skill publication agent-skills-setup --version 0.11.5` |
| **`skills.sh` (Vercel Directory)** | https://www.skills.sh/luckycat133/skills-repo/agent-skills-setup | **SOFT-404 (not yet directly indexed)** | Returns HTTP `200` Next.js soft-404 (`"404 agent-skills-setup isn't available in this repository"`) until indexed via `npx skills add Luckycat133/skills-repo --skill agent-skills-setup`; `skills.sh` search currently indexes downstream `clawhub.ai/agent-skills-setup` |
| **External Social / Community Launch** (`X`, `HN`, `Reddit`, `V2EX`/`掘金`/`知乎`) | `docs/promotion/v0.11.5/{x-twitter-thread.md,hn-reddit-show.md,zh-community.md}` | **READY FOR OWNER PUBLISH (Gate D)** | Not posted automatically; publish once ClawHub async scan promotes `0.11.5` to `latest` |

## 3. Measurable Signals (Zero Telemetry — Public/Opt-In Only)

Because `agent-skills-setup` ships zero runtime telemetry by design, growth signals come strictly from public GitHub, ClawHub, and community channels:

| Signal | Source | Target Owner | Action Triggered |
| --- | --- | --- | --- |
| Top requested `source -> target` IDE/CLI pairs | GitHub Issues, Discussion `#50`, HN/Reddit/V2EX replies | `qa` + `dev` | Prioritize top 5 requested pairs in `evals/client-matrix.json` real-machine runs and profile polish |
| Recurring install or CLI refusal friction (`unsafe_windows_acl`, Git-tracked secret refusal, `agent_handoff`, Python 3.11+ bootstrap, `--categories`) | Issues, Discussion `#50`, comment threads | `growth` + `dev` | Expand README Troubleshooting FAQ + tighten CLI error hints in `migrate_context.py` |
| Organic traffic, top referrers, release downloads (`SHA256SUMS` / zip) & ClawHub installs | GitHub Traffic/Releases API + ClawHub public stats (read-only) | `growth` + `ops` | Compare channel conversion (GitHub Release vs ClawHub vs Discussion vs social) for `v0.12.0` |
| AI-search / GEO accuracy (how coding assistants & AI search describe `agent-skills-setup`) | Periodic spot-checks against `llms.txt` / `llms-full.txt` facts | `growth` | Fix any stale/ambiguous phrasing causing AI tools to hallucinate runtime certification or retired `.acb` / `.migration-review/` features |
| Language-specific onboarding gaps (EN / ZH / JA / ES) | Non-English Issues & PRs | `growth` | Keep all 4 `README*.md` files at strict structural & factual parity every cycle |

## 4. Post-Release Checkpoints

1. **Day 0 (`2026-12-19`)**: GitHub Release `v0.11.5` live, Discussion `#50` live, ClawHub `0.11.5` submitted (verify scan promotion to `latest`), all 4 `README*.md` + `llms*.txt` pinned to `v0.11.5` (`66290f714dae67766bf13e8b6fb8efe0462c27d0`), and `docs/promotion/v0.11.5/` ready for owner Gate D review (`docs/promotion/v0.11.4/` preserved as historical archive).
2. **Day +7 (`2026-12-26`, Cycle 4 Audit Input)**: Read `gh release view v0.11.5` download counts, ClawHub `0.11.5` stats, GitHub Issues/Discussion `#50`, and community replies; summarize top 5 requested IDE pairs, top 3 friction points, and any GEO/doc drift for `@coordinator`.
