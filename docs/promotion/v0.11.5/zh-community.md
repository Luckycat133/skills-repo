> **READY FOR OWNER PUBLISH — BLOCKED ON UNATTENDED RUN (`2026-12-19`: V2EX Cloudflare verification; Juejin/Zhihu login required)**
>
> - **目标渠道**：V2EX（Cloudflare 验证拦截）/ 掘金（未登录）/ 知乎（需短信/密码登录）
> - **已发布版本**：https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5（不可变提交 `66290f714dae67766bf13e8b6fb8efe0462c27d0`）
> - **ClawHub 页面（已验证上线 `v0.11.5`）**：https://clawhub.ai/luckycat133/skills/agent-skills-setup
> - **GitHub 讨论帖**：https://github.com/Luckycat133/skills-repo/discussions/50
> - **资产 SHA-256**：`agent-skills-setup-0.11.5.zip`（`sha256:8500f915b37d56aac52ebb0f267c1ac2e921085cb6b19d74bcda841806226db4`）、`skills-repo-v0.11.5-bundle.zip`（`sha256:f0e23c5e64934ed576fe0742f60a175320c37c685e84f95f92a846d75214e654`）、`SHA256SUMS`（`sha256:3c4634d136cf24f8761d31d1920397fa46bd5ec950f72f17f984775190174bf8`）

# 中文技术社区发布稿（`v0.11.5`）

**标题备选**：
1. 开源：不把 API Key 喂给大模型上下文，一句话在 Cursor / Claude Code / Codex / Antigravity / TRAE / Qoder 间迁移 AI 编程配置（`agent-skills-setup v0.11.5`）
2. 换电脑/切 AI IDE 怕密钥进聊天上下文？写了个零依赖 Agent Skill：`agent-skills-setup v0.11.5`

---

## 正文

很多同时用 Cursor、Claude Code、Codex、VS Code Copilot、Antigravity、TRAE、Qoder、CodeBuddy 等 AI 编程工具的同学都有两个痛点：

1. **配置碎片化**：规则（`AGENTS.md` / `CLAUDE.md` / `.cursor/rules`）、Agent Skills、MCP 服务、自定义子代理、斜杠命令、工作流、Hooks 各有一套目录和格式，换工具或换新电脑重配一遍非常折腾。
2. **让 Agent 帮迁配置容易泄密**：如果直接让 Coding Agent 打开 `.env` 或 `mcp.json` 帮你改配置，明文 API Key 会直接进入 LLM 上下文、会话记录甚至误写入 Git 已追踪文件。

我们整理并发布了开源 MIT 项目 **`agent-skills-setup v0.11.5`** —— 一个面向现有 AI 编程代理的可移植 [Agent Skill](https://agentskills.io/specification)，外加单个 **零外部依赖的 Python 3.11+ 标准库脚本**（`scripts/migrate_context.py`）。

### 核心设计：零上下文泄密（Zero-Context-Leak）

- **宿主 Agent 全程不读取密钥文件**：Agent 只负责调脚本，密钥由 `migrate_context.py` 在本地磁盘到磁盘带外（Out-of-Band）原子迁移。
- **跨平台权限保护**：macOS/Linux 强制目录 `0700`、文件 `0600`；Windows 写入前校验私有 ACL（遇到共享目标直接以 `unsafe_windows_acl` 安全拒绝）。
- **防误提交 + 脱敏选项**：默认拦截向 Git 已追踪文件静默写入明文密钥；`stdout` 和 `MIGRATION.md` **只输出变量名、`has_secrets` 和 8 位 SHA-256 指纹前缀（`sha256[:8]`）**；不想复制密钥时加 `--redact-secrets` 自动转为环境变量占位符。
- **严格排除、选择性恢复与零残留**：永远不碰聊天历史、会话转录、SQLite/LevelDB 数据库、缓存、OAuth Cookie 和审批信任记录；不自动生成 `.migration-review/` 或默认备份目录（需要回滚备份时用 `--backup-dir`）；Hooks 默认以未激活的 `agent_handoff` 移交，仅在显式 `--activate-hooks` 时激活兼容项；`v0.11.5` 支持 `import-device --categories skills,mcp` 按类别选择性恢复，并统一了混合键 JSON/TOML 设置合并的 `--strict-conflicts` 冲突报告。

### 一句话怎么用

把 `skills/agent-skills-setup/` 复制到你工具的 Skills 目录后，直接跟宿主 Agent 说：

- *“把我当前项目里的 Cursor 规则、Skills 和所有 MCP 配置（含 API Key）迁移到 Claude Code 和 Codex。”*
- *“把我的 Cursor MCP 服务迁移到 VS Code，但把所有密钥脱敏为环境变量占位符。”*
- *“我要换电脑了，导出我所有 AI 编程工具的配置和密钥到 `~/context-transfer`。”*
- *“在这台新电脑上从 `~/context-transfer` 恢复我的全部配置（或仅恢复 Skills 和 MCP）。”*

也可以直接运行 CLI，用 `--dry-run` 零写入预览。

### `v0.11.5` 覆盖范围与坦诚的验证边界

- **40 个内置声明式档案**（`inspect --list-profiles`），覆盖 Claude Code、Cursor、Codex、VS Code、Copilot CLI、Gemini CLI、Antigravity、Windsurf、Cline、Kilo Code、Zed、OpenCode、Kiro、Junie、TRAE / TRAE CN、Qoder / Qoder CN、CodeBuddy、Comate、Kimi Code、Qwen Code、MiniMax Code 等，含 `Antigravity <-> Claude Code <-> Codex` 三向等价转换。
- **90 份独立客户端参考文档**（+ 25 份专题子文档）以及 **3 个通用原语**（`sync-skills`、`patch-mcp`、`copy-files`）覆盖其余工具。
- **诚实说明**：跨平台自动化测试（Ubuntu / macOS-26 / Windows、Python 3.11–3.13 共 199 项测试，覆盖全部 32 个 CLI 参数、金丝雀密钥零泄漏、清单篡改/备份安全拦截与可复现双构建打包 + CodeQL，PR #48 一次通过 13/13）已完整验证；但 **内置档案或目录收录不等于真实桌面 GUI IDE 的运行时认证**，`evals/client-matrix.json` 中的真机原生 IDE 验收队列目前仍如实标记为 `not-run`（详见仓库 `docs/validation-status.md`）。

### 校验 SHA 后安装（不建议直接跑未校验检出）

```bash
git clone --depth 1 --branch v0.11.5 https://github.com/Luckycat133/skills-repo.git /tmp/skills-repo-v0.11.5 &&
  test "$(git -C /tmp/skills-repo-v0.11.5 rev-parse HEAD)" = "66290f714dae67766bf13e8b6fb8efe0462c27d0" &&
  cp -R /tmp/skills-repo-v0.11.5/skills/agent-skills-setup .agents/skills/agent-skills-setup &&
  rm -rf /tmp/skills-repo-v0.11.5
```

Windows 用户也可直接从发布页下载 `agent-skills-setup-0.11.5.zip` 与 `SHA256SUMS`，用 `Get-FileHash -Algorithm SHA256` 校验后解压安装。

- GitHub 发布页（含 `SHA256SUMS` 与离线压缩包）：https://github.com/Luckycat133/skills-repo/releases/tag/v0.11.5
- ClawHub 商店页：https://clawhub.ai/Luckycat133/agent-skills-setup
- 发布讨论区：https://github.com/Luckycat133/skills-repo/discussions/50

欢迎提 Issue 告诉我们你最常用的 **源工具 -> 目标工具** 组合，我们会按社区需求优先安排真机原生 IDE 验收与格式适配！
