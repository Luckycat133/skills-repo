# Agent Skills Setup

[![CI](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/validate.yml)
[![CodeQL](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml/badge.svg)](https://github.com/Luckycat133/skills-repo/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/Luckycat133/skills-repo)](https://github.com/Luckycat133/skills-repo/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.11+ stdlib](https://img.shields.io/badge/Python-3.11%2B%20stdlib%20only-3776ab.svg)](skills/agent-skills-setup/scripts/migrate_context.py)
[![ClawHub](https://img.shields.io/badge/ClawHub-agent--skills--setup-0ea5e9.svg)](https://clawhub.ai/luckycat133/agent-skills-setup)

<p align="center">
  <img src="docs/assets/demo.gif" alt="agent-skills-setup v0.16.0 live terminal demo: read-only security doctor, zero-leak HMAC diff, and redacted full-file migration in under 300ms total" width="880" />
</p>


[English](README.md) · [中文](README.zh-CN.md) · [Español](README.es.md)

`agent-skills-setup` は既存の AI コーディングエージェント向けの移植可能な
[Agent Skill](https://agentskills.io/specification) です。ルール・指示、Agent Skills、
MCP サーバー定義、プロンプト、スラッシュコマンド、ワークフロー、カスタムエージェント、フック、
ユーザー作成メモリ、および API キー / `.env` シークレットを、**平文の秘密値を LLM の
プロンプトコンテキストに露出させずに** IDE・CLI・PC 間で移行・変換・転送します。

## 移行対象と常に除外されるもの

| 移行・転送対象（明示的なスコープ内） | 常に除外（コピーしない） |
| --- | --- |
| ルール・指示（`AGENTS.md`、`CLAUDE.md`、`.cursor/rules` など）、Agent Skills（`SKILL.md` フォルダ）、MCP サーバー定義（`JSON`/`JSONC`/`TOML`）、プロンプト、スラッシュコマンド、ワークフロー、カスタムエージェント、フック（既定では未有効化の `agent_handoff`）、ユーザー作成メモリ、移植可能な設定、`.env*` / MCP シークレット（アウトオブバンド転送または `--redact-secrets`） | チャット履歴・トランスクリプト、SQLite/LevelDB データベース、ベクトルインデックス、キャッシュ、OAuth / セッション Cookie、承認・信頼グラント、壊れたシンボリックリンク |

## アーキテクチャとゼロ・コンテキスト漏洩設計

- **Agent-First + 依存ゼロ標準ライブラリスクリプト**: 簡潔な `SKILL.md`、段階的リファレンス
  （`references/`）、テンプレート（`assets/`）、および単一の Python 3.11+ 標準ライブラリスクリプト
  （`skills/agent-skills-setup/scripts/migrate_context.py`、PEP 723 メタデータ付き）のみを配布します。
  旧 `.acb` バンドルエンジン、署名サービス、SQLite ストア、常駐デーモン、自動インストーラー、テレメトリは含みません。
- **アウトオブバンド秘密値移行（POSIX `0700`/`0600`・Windows プライベート ACL 検証）**: デフォルトで
  API キー、MCP `env`/`headers`、`.env*` をディスク間で直接転送します。POSIX では `0700` ディレクトリと
  `0600` ファイル権限を強制し、Windows では書き込み前にプライベート ACL を検証します（共有権限ターゲットは
  `unsafe_windows_acl` で安全に拒否）。Git 管理下ファイルへの平文書き込みを防ぎ、`stdout` や
  `MIGRATION.md` には変数名、`has_secrets`、8 桁の `sha256[:8]` のみを出力します。秘密値を環境変数
  プレースホルダーに置換する場合は `--redact-secrets` を指定します。
- **55 の組み込みプロファイル・91 の製品別ガイド・3 つの汎用プリミティブ**: `inspect --list-profiles`
  で 55 の組み込み宣言型プロファイル（Claude Code、Cursor、Codex、VS Code、Copilot CLI、Gemini CLI、
  Antigravity、Windsurf、Cline、Kilo Code、Zed、OpenCode、Kiro、Junie、TRAE、Qoder、CodeBuddy、
  GitLab Duo、Rovo Dev、Blackbox、Replit、Zencoder、OpenClaw、Hermes、TRAE Work、JetBrains AI、
  Ona、Codebuff、Amazon Q、Firebase Studio、IBM Bob、Letta Code など）を
  確認できます。[製品カタログ](skills/agent-skills-setup/references/products.md) が 91 の独立製品ガイド（+ 25 のカテゴリ別サブファイル、全 91 件を `2026-12-19` に個別調査・独立レビュー済み、`deepseek-harness` を含む）を案内し、その他のツールも汎用コマンド `sync-skills`、`patch-mcp`、
  `copy-files` で組み合わせ可能です。**掲載・組み込み済みであっても、実機ネイティブ IDE での実行認証とは別です。**
- **デフォルト完全コピーと不要ディレクトリなし**: ファイルとフォルダを値コピーします（明示要求がない限り
  シンボリックリンクを作成しません）。`--source`/`--target`/`--profiles` の境界を厳守し、既定のバックアップ
  ディレクトリや `.migration-review/` は作成しません（ロールバック用バックアップが必要な場合のみ
  `--backup-dir <dir>` を明示指定）。フックや非可逆設定は `stdout` JSON に構造化 `agent_handoff` として
  返却し、互換フックの有効化は明示的な `--activate-hooks` 指定時のみ行います。

## インストール

ホストエージェント公式の Skills ディレクトリ（例: `.claude/skills/agent-skills-setup`、
`.cursor/skills/agent-skills-setup`、`.agents/skills/agent-skills-setup`）へ **`skills/agent-skills-setup/` のみ**
を配置してください。`dev/`、`evals/`、`docs/`、`tests/` はリポジトリ管理専用です。

以下は最新の公開済み安定版（[**`v0.16.0`**](https://github.com/Luckycat133/skills-repo/releases/tag/v0.18.0)）を
インストールする例です。配置前に必ず公式 GitHub Releases 記録と完全なコミット SHA を照合してください：

```bash
git clone --depth 1 --branch v0.18.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.18.0 &&
  test "$(git -C /tmp/skills-repo-v0.18.0 rev-parse HEAD)" = "1de3bf28287f51b7d9f55cf6805bc45dc0acd006" &&
  cp -R /tmp/skills-repo-v0.18.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.18.0
```

**Windows / Release ZIP での導入**: [GitHub Release `v0.18.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.18.0)
から `agent-skills-setup-0.18.0.zip` と `SHA256SUMS` をダウンロードし、`Get-FileHash -Algorithm SHA256`
（PowerShell）または `sha256sum -c` で検証後、`agent-skills-setup/` をクライアントの Skills ディレクトリへ展開してください。

配置先はご利用のクライアントに合わせて変更してください（例: `~/.claude/skills/agent-skills-setup`、
`.cursor/skills/agent-skills-setup`）。

## 使い方

### 自然言語での一文リクエスト（ホストエージェント経由）

- *「このリポジトリの Cursor のルール・Skills・MCP 設定（API キー含む）を Claude Code と Codex に移行して。」*
- *「Cursor の MCP サーバーを VS Code に移行し、すべてのシークレットを環境変数プレースホルダーに置換して。」*
- *「PC を買い替えるので、AI コーディング設定とキーをすべて `~/context-transfer` にエクスポートして。」*
- *「この新しい PC に `~/context-transfer` の設定を復元して。」*

### CLI の直接実行（`migrate_context.py`）

`--dry-run` を指定するとファイル書き込みなしで事前確認できます：

```bash
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --list-profiles
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --workspace . --profiles cursor,claude-code,codex --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py diff --source cursor --target claude-code,codex --workspace . --summary
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same --categories skills,mcp --dry-run
```

10 個の CLI サブコマンド（`inspect`、`list-profiles`、`diff`、`doctor`、`migrate`、`export-device`、`import-device`、`patch-mcp`、`sync-skills`、`copy-files`）を備えています。55 の組み込みプロファイル以外のクライアントには、汎用プリミティブ `sync-skills`、`patch-mcp`、`copy-files` を組み合わせて使用できます（詳細と終了コード `0`/`2`/`3`/`4` は `migrate_context.py --help` を参照）。

## トラブルシューティングと安全拒否

| 症状 / 終了コード | 原因と安全な対処法 |
| --- | --- |
| 終了コード `2`: Git 管理下ファイルへの秘密値拒否 | 出力先が Git 追跡対象です。`--redact-secrets` または `--scope user` を使うか、`git rm --cached` + `.gitignore` へ追加してください（意図的な場合のみ `--allow-git-tracked-secrets`）。 |
| 終了コード `2`: `unsafe_windows_acl` | Windows の対象フォルダ/ファイルに共有アクセス権限があります。個人ディレクトリを使うか ACL を制限してください（`icacls <dir> /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"`）。 |
| フックが `agent_handoff` で返る | 安全のためフックは既定で無効のまま返却されます。内容を確認した後、互換ターゲットで `--activate-hooks` を指定してください。 |
| Python `< 3.11`（macOS 標準 `/usr/bin/python3` 3.9 等） | Python 3.11+ 標準ライブラリ（`tomllib`）が必要です。`uv run --python 3.12 python ...` または Homebrew の `python@3.12` を使用してください。 |
| デバイス転送フォルダから一部のみ復元したい | `import-device` に `--categories skills,mcp` 等を指定してカテゴリ単位で復元できます。 |

## 検証と現在のステータス

```bash
bash validate-all.sh
```

- **`0.17.0` の主な更新**: ゼロ依存 `pyproject.toml`（`uvx` による 1 コマンド実行）とネイティブ [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) フックを追加。`doctor` に `remote_shell_pipe` 検出（`curl|sh`、`wget|bash`、`iwr|iex`）、`--fail-on {error,warning}`、`--ignore-code`、ゼロ機密ベースライン（`--write-baseline`/`--baseline`、`action.yml` 入力対応）を追加し、`src/auth.ts` 等のソースファイル誤検出を解消。
- **`0.19.0` の主な更新**: 線形時間の CommonMark スキャナーにより `CLAUDE.md` のインラインコード/コードブロック内での `@import` 誤判定を修正。単一ファイル `.tar.gz` および OpenSSL PBKDF2 AES-256-CBC `.tar.gz.enc` 暗号化アーカイブ（`--archive` / `--encrypt-passphrase-*` / `--expected-sha256` / `--decrypt-passphrase-*`）、インポート前の移行先自動スナップショット（`--pre-backup-dir`）、シークレット非含有の自己ブートストラップ引き継ぎプロンプト（`--handoff-prompt` / `HANDOFF-PROMPT.md`）を追加。
- **`0.18.0` の主な更新**: 独立 Ubuntu 24.04 ARM64 VM 上の 10 種の最新 CLI 実機検証で判明した 3 件のスキーマ差異（Amp のフラット `"amp.mcpServers"`、OpenCode の `{env:VAR}` 記法、Mistral Vibe の `[[mcp_servers]]` 配列テーブル）を修正し、`evals/client-matrix.json` に 10 件の実機証跡を記録（残り 81 件は `not-run` 維持）。Homebrew Tap（`brew install luckycat133/tap/agent-skills-setup`）と PyPI OIDC 公開ワークフロー（`.github/workflows/publish.yml`）を追加。
- **公開済みバージョン**: `0.18.0`（[GitHub Release `v0.18.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.18.0)、
  コミット `1de3bf28287f51b7d9f55cf6805bc45dc0acd006`）。インストール前に公式 GitHub Releases でリリースタグ、コミット SHA、`SHA256SUMS` を確認してください。
- **`0.15.1` の主な更新**:`doctor` 監査対象の設定・フックファイルにおける重複排除済み `malformed_config` 検出を追加、`plugin_file` / `claude_plugin_registry` の `--redact-secrets` 時に JSON 対応の URL/ヘッダ伏字と `0600`/`0700` 権限維持を徹底し、`SKILL.md` のトリガー記述を最適化（20 問ブラインド評価 100%）。
- **`0.15.0` の更新**: 機密指紋をプロセス一時鍵 `HMAC-SHA256[:8]` へ刷新（低エントロピー機密へのオフライン推測を防止）、インポート時の `SUBKIND_OWNER_PROFILE` 検証で別 IDE 設定への混入を拒否、Antigravity マニフェスト・プラグイン登録の機密検出・`--redact-secrets`・`0600`・Git 追跡拒否を統一し、`doctor` に読み取り専用の危険権限・フック監査を追加。
- **`0.14.3` の主な更新**: `diff` の MCP・`.env` ドリフト指紋を全主要フィールド（`command`/`args`/`url`/`cwd`、キー別 `env`/`headers` ハッシュ、`disabled`、タイムアウト、`tool_allow`/`tool_deny`、`.env` 要約）へ拡張し、エンドポイント・コマンド・ツール制限変更の見逃しを防止。
- **`0.14.2` の主な更新**: インポート時の project / user スコープ分離を厳格化（`project` スコープを装ったバンドルによるグローバル Antigravity 設定・プラグイン登録・Claude プラグイン登録・scripts・sidecars・ユーザー記憶への書き込みを拒否）、Claude 設定・プラグイン登録のファイル名許可リストを追加、Antigravity プラグイン登録インポート時の機密キー除外を強化。
- **`0.14.1` の主な更新**: `skill-creator` 評価と 20 問トリガー盲検に基づき `SKILL.md` の description を最適化し、Antigravity `manifests` の 4 ファイル許可リスト化、プラグイン内 `hooks.json` への `--activate-hooks` ゲート追加、および補助スクリプト内のカスタム `KEY=...` 機密検出・`0700` 権限保護を強化。
- **`0.14.0` の主な更新**: `import-device` / `migrate` の適用時にも非ポータブルな `hooks`/`permissions`/`bypassPermissions` 設定キーを多層防御で除外、読み取り専用・ゼロ漏洩の `doctor` サブコマンド（`--summary`、`--fail-on-issues` 終了コード `4`）とトップレベル `list-profiles` を追加、バージョン未固定の `npx -y` 例を整理し、全 116 文書の公式リンク切れを `0` 件に修正。
- **`0.13.0` の主な更新**: 読み取り専用・ゼロ漏洩の `diff` サブコマンド（`--summary`、`--fail-on-drift` 終了コード `3`）、組み込みプロファイル **55 件**への拡張（`openclaw`、`hermes`、`trae-work`、`jetbrains-ai`、`ona`、`codebuff`、`amazon-q`、`firebase-studio`、`ibm-bob`、`letta-code` 追加）、Claude Code / Cursor / Antigravity / Kiro 向けクロス IDE Hooks イベント変換プレビュー（既定で無効）、および週次公式リンク巡回（`docs-freshness.yml` + `scripts/check_doc_links.py`）を追加。
- **検証の境界**: クロス OS GitHub CI（Ubuntu、macOS-26、Windows + CodeQL）およびローカル検証（契約・
  極端境界・カナリア零漏洩・E2E CLI・再現可能なパッケージング）と、未実施の実機ネイティブ GUI IDE 検証キュー
  （`evals/client-matrix.json`、91 行が現在 `not-run`）の詳細は [docs/validation-status.md](docs/validation-status.md) を参照してください。

[コントリビュート](CONTRIBUTING.md) · [セキュリティ](SECURITY.md) · [サポート](SUPPORT.md) · [変更履歴](CHANGELOG.md) · [ライセンス (MIT)](LICENSE)
