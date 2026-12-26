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


[English](README.md) · [日本語](README.ja-JP.md) · [Español](README.es.md)

`agent-skills-setup` 是一个面向现有 AI 编程代理的可移植
[Agent Skill](https://agentskills.io/specification)。它帮助宿主代理在不同 AI 编程 IDE、CLI
或新旧电脑之间迁移、转换、同步规则/指令、Agent Skills、MCP 服务配置、提示词、斜杠命令、
工作流、自定义子代理、Hooks、用户手写记忆以及 API Key / `.env` 密钥——**且全程不将任何明文密钥暴露给大模型上下文**。

## 迁移范围与严格排除边界

| 按需迁移 / 转移（严格限定作用域） | 永远排除（绝不复制） |
| --- | --- |
| 规则与指令（`AGENTS.md`、`CLAUDE.md`、`.cursor/rules` 等）、Agent Skills（`SKILL.md` 目录）、MCP 服务配置（`JSON`/`JSONC`/`TOML`）、提示词、斜杠命令、工作流、自定义子代理、Hooks（默认作为未激活的 `agent_handoff` 移交）、用户手写记忆、可移植设置，以及 `.env*` / MCP 密钥（默认带外复制，或通过 `--redact-secrets` 脱敏） | 聊天历史与会话转录、SQLite/LevelDB 数据库、向量索引、缓存、OAuth/会话 Cookie、审批与信任授权记录，以及损坏的软链接 |

## 架构与零上下文泄密设计

- **Agent-First + 零依赖标准库脚本**：仅分发精炼指令（`SKILL.md`）、按需加载参考文档
  （`references/`）、报告模板（`assets/`）以及单个 Python 3.11+ 标准库辅助脚本
  （`skills/agent-skills-setup/scripts/migrate_context.py`，含 PEP 723 元数据）。不包含已退役的
  `.acb` 私有包引擎、签名服务、SQLite 事务库、后台同步守护进程、自动安装器或遥测。
- **带外安全密钥迁移（POSIX `0700`/`0600` 与 Windows 私有 ACL 校验）**：默认通过磁盘到磁盘原子写入
  迁移 API Key、MCP `env`/`headers` 与 `.env*` 密钥——POSIX 强制目录 `0700`、文件 `0600`，
  Windows 在写入前校验私有 ACL（遇到共享权限目标以 `unsafe_windows_acl` 安全拒绝）。同时拦截向
  Git 已追踪文件静默写入明文密钥，在 `stdout` / `MIGRATION.md` 中**仅输出变量名、`has_secrets`
  与 8 位 SHA-256 指纹前缀（`sha256[:8]`）**；传入 `--redact-secrets` 可自动转为环境变量占位符。
- **55 个内置声明式档案、91 份独立产品参考与 3 个通用原语**：运行 `inspect --list-profiles`
  可查看当前脚本内置的 55 个声明式档案（涵盖 Claude Code、Cursor、Codex、VS Code、Copilot CLI、
  Gemini CLI、Antigravity、Windsurf、Cline、Kilo Code、Zed、OpenCode、Kiro、Junie、TRAE、
  Qoder、CodeBuddy、GitLab Duo、Rovo Dev、Blackbox、Replit、Zencoder、OpenClaw、Hermes、
  TRAE Work、JetBrains AI、Ona、Codebuff、Amazon Q、Firebase Studio、IBM Bob、Letta Code 等）。
  [产品目录](skills/agent-skills-setup/references/products.md)
  索引了 91 份独立客户端参考文档（外加 25 份专题子文档，全部 91 项均于 `2026-12-19` 完成逐一调研与独立复核，含新增 `deepseek-harness`），未内置客户端可通过通用原语
  `sync-skills`、`patch-mcp`、`copy-files` 组合完成。**收录或内置档案不等于真实原生 IDE 运行时认证。**
- **默认完整复制与零残留目录**：默认按值完整拷贝文件和目录（除非用户明确要求，绝不创建软链接），
  严格隔离 `--source`/`--target`/`--profiles` 之外的工具，不自动创建默认备份目录或
  `.migration-review/`（需要覆盖前私有回滚备份时显式传入 `--backup-dir <dir>`）；Hooks 与无法无损直转的
  配置以结构化 `agent_handoff` 返回在 `stdout` JSON 中（仅在明确传入 `--activate-hooks` 时激活兼容 Hooks）。

## 安装方式

**仅**将 `skills/agent-skills-setup/` 复制到目标客户端官方支持的 Skills 目录（例如
`.claude/skills/agent-skills-setup`、`.cursor/skills/agent-skills-setup` 或
`.agents/skills/agent-skills-setup`）。仓库中的 `dev/`、`evals/`、`docs/` 与 `tests/`
仅用于维护，不面向终端用户分发。

以下示例安装最新已发布的稳定版本（[**`v0.19.0`**](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0)）。
复制前请务必核对官方 GitHub Releases 记录中的完整提交 SHA：

```bash
git clone --depth 1 --branch v0.19.0 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.19.0 &&
  test "$(git -C /tmp/skills-repo-v0.19.0 rev-parse HEAD)" = "11dcc5e576e63d260fd4e77d3419ab606e7bd017" &&
  cp -R /tmp/skills-repo-v0.19.0/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.19.0
```

**Windows / Release ZIP 方式**：从 [GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0)
下载 `agent-skills-setup-0.19.0.zip` 与 `SHA256SUMS`，用 PowerShell `Get-FileHash -Algorithm SHA256`
或 `sha256sum -c` 校验摘要后，将 `agent-skills-setup/` 解压到对应客户端的 Skills 目录。

按实际工具将 `.agents/skills/agent-skills-setup` 替换为对应目录（如 `~/.claude/skills/agent-skills-setup`
或 `.cursor/skills/agent-skills-setup`）。

## 使用方式

### 一句话自然语言用法（通过宿主 Agent）

- *“把我当前项目里的 Cursor 规则、Skills 和所有 MCP 配置（含 API Key）迁移到 Claude Code 和 Codex。”*
- *“把我的 Cursor MCP 服务迁移到 VS Code，但把所有密钥脱敏为环境变量占位符。”*
- *“我要换电脑了，导出我所有 AI 编程工具的配置和密钥到 `~/context-transfer`。”*
- *“在这台新电脑上从 `~/context-transfer` 恢复我的全部配置。”*

### 直接调用 CLI（`migrate_context.py`）

传入 `--dry-run` 可零写入预览任意操作：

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

共提供 10 个 CLI 子命令（`inspect`、`list-profiles`、`diff`、`doctor`、`migrate`、`export-device`、`import-device`、`patch-mcp`、`sync-skills`、`copy-files`）。对于 55 个内置档案之外的客户端，可直接组合 3 个通用原语：`sync-skills`、`patch-mcp` 与 `copy-files`（运行 `migrate_context.py --help` 查看完整参数及退出码 `0`/`2`/`3`/`4`）。

## 常见问题与安全拦截排查

| 现象 / 退出码 | 原因与安全处理方式 |
| --- | --- |
| 退出码 `2`：Git 已追踪文件密钥拦截 | 目标文件受 Git 追踪。可传 `--redact-secrets` 脱敏、改用 `--scope user`，或 `git rm --cached` + 加入 `.gitignore`（仅确认安全时传 `--allow-git-tracked-secrets`）。 |
| 退出码 `2`：`unsafe_windows_acl` | Windows 目标目录或文件存在非所有者共享权限。改用私有用户目录或收紧 ACL（`icacls <dir> /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F"`）。 |
| Hooks 返回在 `agent_handoff` 中 | 可执行 Hooks 默认不自动激活。先人工审查源 Hook 内容，确认安全后再传 `--activate-hooks` 激活兼容项。 |
| Python `< 3.11`（如 macOS 系统 `/usr/bin/python3` 为 3.9） | `migrate_context.py` 依赖 Python 3.11+ 标准库（`tomllib`）。使用 `uv run --python 3.12 python ...` 或 Homebrew `python@3.12`。 |
| 只想从换机备份恢复部分配置 | 在 `import-device` 上添加 `--categories skills,mcp`（支持 `rules`、`agents`、`commands`、`workflows`、`hooks`、`memory`、`settings`、`secrets` 等）。 |

## 验证与当前状态

```bash
bash validate-all.sh
```

- **`0.17.0` 核心更新**：新增零依赖 `pyproject.toml`（支持 `uvx` 一行直跑 `agent-skills-setup`）与原生 [`.pre-commit-hooks.yaml`](.pre-commit-hooks.yaml) 本地预提交门禁；`doctor` 新增远端管道执行审计（`remote_shell_pipe`，拦截 hooks/MCP/`.vscode/tasks.json` 中的 `curl|sh`、`wget|bash`、`iwr|iex`）、`--fail-on {error,warning}`、`--ignore-code` 与零密钥基线（`--write-baseline`/`--baseline`，同步支持 `action.yml`），并收紧 `git_tracked_secret` 判定避免对 `src/auth.ts`、`tests/test_secrets.py` 等源码/测试文件误报。
- **`0.19.0` 核心更新**：采用线性时间 CommonMark 扫描器修复 `CLAUDE.md` 行内代码/围栏代码块误触发 `@import` 延迟导出的问题；新增单文件确定性 `.tar.gz` 与 OpenSSL PBKDF2 AES-256-CBC `.tar.gz.enc` 加密打包/解包（`--archive`、`--encrypt-passphrase-*`、`--expected-sha256`、`--decrypt-passphrase-*`，防 tar-slip/gzip 炸弹）；新增导入前目标机自动完整快照（`--pre-backup-dir`，保障目标机零配置丢失）与零密钥自举交接描述文件（`--handoff-prompt` / `HANDOFF-PROMPT.md`）。
- **`0.18.0` 核心更新**：基于独立 Ubuntu 24.04 ARM64 虚拟机对 10 款真实 CLI 实测修复 3 项原生协议偏差（Amp 平铺 `"amp.mcpServers"` 键、OpenCode `{env:VAR}` 占位符语法、Mistral Vibe `[[mcp_servers]]` 表数组），在 `verification.md` 补齐原生发现命令表、向 `evals/client-matrix.json` 写入 10 条真实虚拟机实测证据（其余 81 条仍诚实标注 `not-run`），上线 Homebrew Tap（`brew install luckycat133/tap/agent-skills-setup`）并新增 PyPI OIDC 自动发布工作流（`.github/workflows/publish.yml`）。
- **已发布版本**：`0.19.0`（[GitHub Release `v0.19.0`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.19.0)，
  提交 `11dcc5e576e63d260fd4e77d3419ab606e7bd017`）。安装前请核对官方发布标签、提交 SHA 与 `SHA256SUMS`。
- **`0.16.0` 核心更新**：新增人类友好终端与 CI 输出格式 `--format pretty`（毫秒级耗时与对齐彩色视图）、`--format markdown`（PR 评论表）与 `doctor --format sarif`（SARIF 2.1.0 直接对接 GitHub Code Scanning）；`doctor` 新增不可见 Unicode/Bidi/Tag 隐藏注入检测（`hidden_unicode_text`）与未锁版本 `npx`/`uvx`/`bunx` MCP 供应链审计（`unpinned_package_exec`）；新增可复用复合 GitHub Action（[`action.yml`](action.yml)）与实测高速演示动图（`docs/assets/demo.gif`）。
- **`0.15.1` 更新**：补齐 `doctor` 对被审计设置/钩子文件（含 `.claude/settings.local.json`、`.github/hooks/*.json`、`.gemini/settings.json` 等）的去重 `malformed_config` 检测；`plugin_file` 与 `claude_plugin_registry` 在 `--redact-secrets` 下全面走 JSON 感知 URL/Header 脱敏并保持 `0600`/`0700` 私有权限；优化 `SKILL.md` 触发描述至 20/20 盲测全命中零误触。
- **`0.15.0` 更新**：将密钥摘要升级为进程级随机密钥 `HMAC-SHA256[:8]`（防止从日志/对话记录对低熵密钥做离线字典猜测）、在导入侧强制校验 `SUBKIND_OWNER_PROFILE` 阻断跨 IDE 子类型走私，为 Antigravity manifests 与插件注册表补齐密钥识别、`--redact-secrets`、`0600` 权限及 Git 跟踪拒写保护，并在 `doctor` 中新增只读危险权限与钩子审计。
- **`0.14.3` 核心更新**：补全 `diff` 中 MCP 与 `.env` 的全字段零泄密指纹（对 `command`、`args`、`url`、`cwd`、`env`/`headers` 键值哈希、`disabled`、超时、`tool_allow`/`tool_deny` 及 `.env` 摘要参与比对，确保变更端点、命令、工具限制或轮换凭证必报漂移）。
- **`0.14.2` 核心更新**：收紧导入侧项目/用户作用域隔离（阻止伪造为 `project` 作用域的导入包越权写入全局 Antigravity 设置/插件注册表、Claude 插件注册表、脚本、sidecars 或用户记忆），为 Claude 设置与插件注册表增加文件名白名单，并在 Antigravity 插件注册表导入侧二次剥离敏感键。
- **`0.14.1` 核心更新**：基于 `skill-creator` 评测与 20 题盲测优化 `SKILL.md` 触发描述（覆盖 `doctor`/`diff` 与负向边界）、收紧 Antigravity `manifests` 4 文件白名单、为插件内 `hooks.json` 补齐 `--activate-hooks` 门禁，并增强辅助脚本中自定义 `KEY=...` 明文密钥识别与 `0700` 私有权限保护。
- **`0.14.0` 核心更新**：在 `import-device` / `migrate` 导入侧二次剥离 `hooks`/`permissions`/`bypassPermissions` 等非可移植设置键（纵深防御）、新增只读零泄密 `doctor` 体检子命令（`--summary`、`--fail-on-issues` 退出码 `4`）与顶层 `list-profiles`、清理未锁版本 `npx -y` 示例，并修复 116 篇产品文档全部在线坏链（`0` 坏链）。
- **`0.13.0` 核心更新**：新增只读零泄密 `diff` 子命令（`--summary`、`--fail-on-drift` 退出码 `3`）、扩展至 **55 个内置档案**（新增 `openclaw`、`hermes`、`trae-work`、`jetbrains-ai`、`ona`、`codebuff`、`amazon-q`、`firebase-studio`、`ibm-bob`、`letta-code`）、为 Claude Code / Cursor / Antigravity / Kiro 增加跨 IDE Hooks 事件映射预览（默认仍不激活），并加入每周外链巡检工作流（`docs-freshness.yml` + `scripts/check_doc_links.py`）。
- **验收边界**：已通过的跨平台 GitHub CI（Ubuntu、macOS-26、Windows + CodeQL）及本地契约、极端边界、
  金丝雀密钥零泄漏、端到端 CLI 与可复现打包结果，以及待执行的真实原生 GUI/IDE 验收队列
  （`evals/client-matrix.json`，91 行当前均为 `not-run`），均如实记录于 [docs/validation-status.md](docs/validation-status.md)。

[贡献](CONTRIBUTING.md) · [安全](SECURITY.md) · [支持](SUPPORT.md) · [变更日志](CHANGELOG.md) · [许可证 (MIT)](LICENSE)
