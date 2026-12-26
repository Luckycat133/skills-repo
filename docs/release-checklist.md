# Release and publication gate

Latest published release: **`v0.11.5` (`2026-12-19`)** — immutable `main` commit
`66290f714dae67766bf13e8b6fb8efe0462c27d0` (PR `#48`, first-shot `13/13` cross-OS CI +
CodeQL checks passed; built and double-verified live via
`scripts/build_release_bundle.py`; live release at
`https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5`):

- `agent-skills-setup-0.11.5.zip`: `sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`
- `skills-repo-v0.11.5-bundle.zip`: `sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`
- `SHA256SUMS`: `sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`
- **Multi-platform channels (`v0.11.5`, Gate C2)**:
  - **ClawHub**: `https://clawhub.ai/Luckycat133/agent-skills-setup` — `0.11.5` submitted from `git archive v0.11.5` (`129` files, fingerprint `76da12bfc5e232da628dd373115a391b53d7d48e7938cd836acdb57f0780d6b6`; re-verify promotion to `latest` via `clawhub skill publication agent-skills-setup --version 0.11.5`).
  - **GitHub Discussions (`Announcements`)**: `https://github.com/Luckycat133/skills-repo/discussions/50` (LIVE).
  - **`skills.sh`**: `https://www.skills.sh/luckycat133/skills-repo/agent-skills-setup` — soft-404 / not yet indexed directly on `skills.sh` (returns HTTP 200 with a Next.js 404 body; downstream `clawhub.ai` mirror is indexed).

Target candidate: **`0.18.0`** (preserving the published `v0.17.0` and earlier records below).

Prior release: `v0.11.4` (`c9e6bfd93f58baf9275afd354c3fe6d2ec482476`, PR `#46`,
`13/13` CI green, Draft PR `#45` closed as superseded).

Do not tag, create a GitHub release, upload a marketplace archive, or announce
compatibility for any next version (`v0.11.6+` / `v0.12.0`) until the owner separately
authorizes publication and every gate item below is re-verified on the exact release
commit.

## Repeatable Release Gate (`v0.11.6+`)

Completed checks on earlier revisions are historical evidence only. Re-run validation on
the exact candidate revision before publication. Source version approval is not
authorization to publish.

- [ ] **Repository hygiene**: Zero tracked `.agent-context-migration/` or backup/staging
  artifacts, zero broken symlinks, zero `__pycache__`/`*.pyc` inside
  `skills/agent-skills-setup/`, and clean `git status` on `main` synced to `origin/main`.
- [ ] **Local validation**: `bash validate-all.sh` passes on the exact release commit
  (`0` failures/errors, `>0` tests executed), covering unit, torture, canary zero-leak,
  catalog routing, and deterministic zip packaging.
- [ ] **Reproducible package & 3-asset release bundle (Gate C1 standard command)**:
  Run `python3 -B scripts/build_release_bundle.py` (which wraps `scripts/package_skill.py`,
  builds `agent-skills-setup-<ver>.zip`, `skills-repo-v<ver>-bundle.zip`, and
  `SHA256SUMS` twice in isolated directories outside the repo, verifies byte-for-byte
  identical SHA-256 digests, `0755` `scripts/migrate_context.py`, version parity,
  `SOURCE.txt` provenance, and zero credential markers or `dev/`/`evals/`/`docs/`/`tests/`/`__pycache__`/`.acb` content).
- [ ] **Multi-platform distribution & verification (Gate C2)**:
  - **ClawHub**: Export `git archive <tag> skills/agent-skills-setup` to an isolated temp
    dir, run `npx -y clawhub@latest --no-input skill publish ...` (`--slug agent-skills-setup`,
    `--version <ver>`, `--source-repo`, `--source-commit`, `--source-ref`, `--source-path`),
    record submission fingerprint, and confirm async security-scan promotion via
    `npx -y clawhub@latest skill publication agent-skills-setup --version <ver>` and
    `npx -y clawhub@latest inspect agent-skills-setup --tag latest`.
  - **GitHub Discussions**: Post the release announcement in the `Announcements` category
    citing the immutable commit SHA, Release URL, ClawHub URL, and honest `not-run`
    native GUI boundary.
  - **`skills.sh` & downstream registries**: Confirm
    `https://www.skills.sh/luckycat133/skills-repo/agent-skills-setup` renders an actual
    skill listing in the **page body** (not just HTTP `200` / `<title>`, since Next.js
    returns HTTP `200` on soft-404 pages), or record honest `not-yet-indexed` status.
- [ ] **GitHub CI & PR readiness**: Open PR to `main` passes all required branch-protection
  checks (`Validate (ubuntu-latest)`, `Validate (windows-latest)`, `Validate (macos-26)`),
  Python `3.11`/`3.13` matrix jobs, and CodeQL; parallel PRs are triaged/reconciled and
  `main` linear history is preserved (squash-merge).
- [ ] **Honest verification status**: Cross-OS CI evidence and any real host-agent /
  native IDE verification runs from `evals/client-matrix.json` are recorded honestly in
  [validation-status.md](validation-status.md) (unrun checks explicitly remain `not-run`).
- [ ] **Full version & boundary parity**: Version, security behavior, and verified
  boundary match across [SKILL.md](../skills/agent-skills-setup/SKILL.md),
  `skills/agent-skills-setup/scripts/migrate_context.py`, [CHANGELOG.md](../CHANGELOG.md),
  [README.md](../README.md), [README.zh-CN.md](../README.zh-CN.md),
  [README.ja-JP.md](../README.ja-JP.md), [README.es.md](../README.es.md),
  [llms.txt](../llms.txt), [llms-full.txt](../llms-full.txt), [SECURITY.md](../SECURITY.md),
  [SUPPORT.md](../SUPPORT.md), and [validation-status.md](validation-status.md).
- [ ] **Explicit owner approval (HITL Gates A–D)**: Owner sign-off recorded per
  [team-loop.md](team-loop.md) for (A) push/PR, (B) merge to `main` & branch cleanup,
  (C1) Git tag & GitHub Release, (C2) ClawHub & multi-platform publish, and (D) external
  social promotion.

- Published **`v0.12.0`** (`2026-12-19`, PR `#53` 13/13 CI green, commit `1eead0dd36ae3c5770471cdd2aa644c84e2a9d0b`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.12.0), [Discussion `#54`](https://github.com/Luckycat133/skills-repo/discussions/54), ClawHub `0.12.0` submitted): `agent-skills-setup-0.12.0.zip` `sha256:879e9132ca6532b52c8b2c6da234a7ae4c9cdb3240a8ca62a6e1905b7c5d803f`, `skills-repo-v0.12.0-bundle.zip` `sha256:7ff10b3529162812fa66665f809fe60dde580e0bd9fac3d7d5de5830d914ef19`, `SHA256SUMS` `sha256:50a677c316fc5fe81a3558c24f975a75fe6c5dfc9925bb8d071c03033aa0e7cd`.

- Published **`v0.13.0`** (`2026-12-20`, PR `#57` 13/13 CI green, commit `61955bb7f788de7d99537c2cfe86f594da2a9d60`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.13.0), [Discussion](https://github.com/Luckycat133/skills-repo/discussions/58), ClawHub `0.13.0` submitted): `agent-skills-setup-0.13.0.zip` `sha256:0630a2c02675b1b6e0fa32488a40e88e9f7392aa38e0d31cafb874b26e5395db`, `skills-repo-v0.13.0-bundle.zip` `sha256:25fadc34707db48324c0876010c323bc571337ea02dd5bb99064b9cf0e827448`, `SHA256SUMS` `sha256:c46bb95d3b458874b4e1ab1a51c6bc4bddb87b1eb2b78cfba7038d5f4ffbab4c`.

- Published **`v0.14.0`** (`2026-12-20`, PR `#60` 13/13 CI green, commit `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0), [Discussion](https://github.com/Luckycat133/skills-repo/discussions/61), ClawHub `0.14.0` published): `agent-skills-setup-0.14.0.zip` `sha256:7f73d0f63721a029d2fd7e3993466fe6464ec21889723a9852b7d535323680d7`, `skills-repo-v0.14.0-bundle.zip` `sha256:5393cd52be5136f149abfd5e44216a02f4d491485896154e6a70ebc4b60dbb3b`, `SHA256SUMS` `sha256:94cfff9b8242863be8d19165ad5d3c13c07be182a236c78068766e35b2ba0ccc`.

- Published **`v0.14.1`** (`2026-12-20`, PR `#63` 13/13 CI green, commit `7a6ffafe41ef778d9f740713c4f34ebf6f3d215f`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.1), ClawHub `0.14.1` `CLEAN` / `Latest`): `agent-skills-setup-0.14.1.zip` `sha256:4527b53413d01a3c742cc714a48827081e3a9b53565d65c27d2f819bac27a6e0`, `skills-repo-v0.14.1-bundle.zip` `sha256:a4213382a9475888dd7e6602bbfa312a8ac05f3054752de45ddcfab08a955b30`, `SHA256SUMS` `sha256:2b9ac403772d30ac02d59e46b9428a62e0a46275231df30f5750880f20c1e826`.

- Published **`v0.14.2`** (`2026-12-20`, PR `#65` 8/8 CI + CodeQL green, commit `2fabd9988561dc5d74dd93b017717b323ead34ed`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.2), ClawHub `0.14.2` `CLEAN` / `Latest`): `agent-skills-setup-0.14.2.zip` `sha256:fc6bacb231b3c258259fa29d35a82b5e1e81dbaf2dda04c46390b303e1908931`, `skills-repo-v0.14.2-bundle.zip` `sha256:38010c0f2f23ec24416f68d70b11402725c30774011716d1f9424e2041a0a9ad`, `SHA256SUMS` `sha256:61c47e4e7c3c45e783d973437ff76d49c2e61c1e37fde544e14cdc9e1e195d90`.

- Published **`v0.14.3`** (`2026-12-20`, PR `#67` 8/8 CI + CodeQL green, commit `4f879cd372767b84b8773a69d9298ac4b0fbcd83`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.3), ClawHub `0.14.3` `CLEAN` / `Latest`): `agent-skills-setup-0.14.3.zip` `sha256:31b5a72f6080a6d092b128face5b0f0bb10bd6378575afd57981e3c393abed54`, `skills-repo-v0.14.3-bundle.zip` `sha256:edc41784b09d1294e88b96024286a316471dc69957d78594b4f5f245aba58983`, `SHA256SUMS` `sha256:ba4e2bfd6f44d86ea0b349dde294e5e395627b1a00c6141fecbe7661a46b2a09`.

- Published **`v0.15.0`** (`2026-12-25`, PR `#70` 8/8 CI + CodeQL green, commit `bd25e1df2208cdd840f0ec6604884a512708eb51`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.15.0), ClawHub `0.15.0` `CLEAN` / `Latest`): `agent-skills-setup-0.15.0.zip` `sha256:777f05d88b96f52004403f0d08a50017bd9a5b97d3ea8742058ee9202cdccc82`, `skills-repo-v0.15.0-bundle.zip` `sha256:369281d35f64ce138f9089b5197483fe51f16fcb8f2774be588d8b3826a7a0e3`, `SHA256SUMS` `sha256:6b0201d52f4d48c56f0726f1aa7891f622848fc62de7b0ed839c1672696b9420`.

- Published **`v0.15.1`** (`2026-12-25`, PR `#73` + PR `#74` 8/8 CI + CodeQL green, commit `1ab69d2b5d71891d7c8e323b0a52f628bd94a77e`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.15.1), ClawHub `0.15.1` `CLEAN` / `Latest`): `agent-skills-setup-0.15.1.zip` `sha256:b63e114059156289bf1200a3be256454aa78256db8dc7fdb2e6ddd2bc519b807`, `skills-repo-v0.15.1-bundle.zip` `sha256:1a25de88540191560753d4d5a82ac0cc2015341c993ff175654a14535e7ced09`, `SHA256SUMS` `sha256:c671018b326e11ff4929938df6ccf16b37fde85286d712bae159c06df4e0e5fc`.

- Published **`v0.16.0`** (`2026-12-26`, PR `#76` 8/8 CI + CodeQL green, commit `fba103fdfa7a41474f60d560318b373fa3839349`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.16.0), ClawHub `0.16.0` `CLEAN` / `Latest`): `agent-skills-setup-0.16.0.zip` `sha256:cf8ab390e78ae30387a79e4de1c6624a4bf22cfd9fe40d85f4185ac2f25778a3`, `skills-repo-v0.16.0-bundle.zip` `sha256:4fc18443a501aeaea80d4a083da1608439c7eec8845a08cf7a07dce0148bcb5b`, `SHA256SUMS` `sha256:1b6bbb3e13843b1b54aaa9794088e8f91e0aa5f2fd45d7e0d731430d52419a19`.

- Published **`v0.17.0`** (`2026-12-26`, PR `#78` 8/8 CI + CodeQL green, commit `f5ad96b18ab91e889ce505bf3bbe892591646fc8`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.17.0), ClawHub `0.17.0` `CLEAN` / `Latest`): `agent-skills-setup-0.17.0.zip` `sha256:dfa3e91201fac144cc17c1814e9a905a1213a4ae738b5e8959087b5b11dbba8f`, `skills-repo-v0.17.0-bundle.zip` `sha256:fb3ab6c022a91ee68f6df7b416bc783a9506ba8f58e04a28777b5d769205c687`, `SHA256SUMS` `sha256:87d134db7198ab663fd1a3b004a746bf57e1d4ec88214e5b567d4533beb4da86`.

- Published **`v0.18.0`** (`2026-12-26`, PR `#80` 8/8 CI + CodeQL green, commit `1de3bf28287f51b7d9f55cf6805bc45dc0acd006`, [GitHub Release](https://github.com/Luckycat133/skills-repo/releases/tag/v0.18.0), Homebrew Tap `0.18.0`, ClawHub `0.18.0` submitted): `agent-skills-setup-0.18.0.zip` `sha256:8df98330615d9d3e08cde6011f777e6862d6394de86f3d4d0c695949181b6d94`, `skills-repo-v0.18.0-bundle.zip` `sha256:ec07ee9cb594952562011e88fa06725192d612bc5a3c76f0e76d5af3c5e58141`, `SHA256SUMS` `sha256:43e85eec805fbd6f3fb27a12a3daaf9e130a881084aa2ffdc48fee15f4d599ed`.
