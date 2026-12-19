# Agent Skills Setup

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
- **40 个内置声明式档案、90 份独立产品参考与 3 个通用原语**：运行 `inspect --list-profiles`
  可查看当前脚本内置的 40 个声明式档案（涵盖 Claude Code、Cursor、Codex、VS Code、Copilot CLI、
  Gemini CLI、Antigravity、Windsurf、Cline、Kilo Code、Zed、OpenCode、Kiro、Junie、TRAE、
  Qoder、CodeBuddy 等）。[产品目录](skills/agent-skills-setup/references/products.md)
  索引了 90 份独立客户端参考文档（外加 25 份专题子文档），未内置客户端可通过通用原语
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

以下示例安装最新已发布的稳定版本（[**`v0.11.4`**](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4)）。
复制前请务必核对官方 GitHub Releases 记录中的完整提交 SHA：

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.4 &&
  test "$(git -C /tmp/skills-repo-v0.11.4 rev-parse HEAD)" = "c9e6bfd93f58baf9275afd354c3fe6d2ec482476" &&
  cp -R /tmp/skills-repo-v0.11.4/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.4
```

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
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target claude-code,codex --workspace . --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py migrate --source cursor --target vscode --workspace . --redact-secrets --dry-run
python3 skills/agent-skills-setup/scripts/migrate_context.py export-device --profiles antigravity,claude-code,codex --output ~/context-transfer
python3 skills/agent-skills-setup/scripts/migrate_context.py import-device --input ~/context-transfer --target same
```

对于 40 个内置档案之外的客户端，可直接组合 3 个通用原语：`sync-skills`、`patch-mcp` 与 `copy-files`
（运行 `migrate_context.py --help` 查看完整参数及退出码 `0`/`2`/`3`）。

## 验证与当前状态

```bash
bash validate-all.sh
```

- **源码版本**：`0.11.4`（[GitHub Release `v0.11.4`](https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.4)，
  提交 `c9e6bfd93f58baf9275afd354c3fe6d2ec482476`）。安装前请核对官方发布标签、提交 SHA 与 `SHA256SUMS`。
- **`0.11.4` 相比 `v0.11.1` 的核心演进**：内置声明式档案扩展至 40 个、90 份独立产品参考文档（+ 25 份专题子文档）、
  `Antigravity <-> Claude Code <-> Codex` 三向等价迁移、Windows 私有 ACL 校验、配置文件与备份原子写入、
  保留同名但不同的原生规则身份、可移植指令文件名，以及设备迁移目录整体原子发布（写入失败不留半成品）。
- **验收边界**：本地契约、极端边界、金丝雀密钥零泄漏、端到端 CLI 及可复现 `package_skill.py` 打包结果，
  与待执行的真实原生 GUI/IDE 验收队列（`evals/client-matrix.json`，当前为 `not-run`）均如实记录于
  [docs/validation-status.md](docs/validation-status.md)。

[贡献](CONTRIBUTING.md) · [安全](SECURITY.md) · [支持](SUPPORT.md) · [变更日志](CHANGELOG.md) · [许可证 (MIT)](LICENSE)
