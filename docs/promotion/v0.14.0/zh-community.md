# 中文社区发布文案（掘金 / 知乎 / V2EX / 朋友圈，`v0.14.0`）

- **GitHub Release**：https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0（不可变提交 `cb8035d4dd3752c7e409fbd5a1bcf711dbf04e52`）
- **ClawHub**：https://clawhub.ai/Luckycat133/agent-skills-setup
- **GitHub Discussion**：https://github.com/Luckycat133/skills-repo/discussions/61

## 标题
开源工具 `agent-skills-setup v0.14.0`：在 55 款 AI 编程 IDE/CLI 间零密钥泄露体检（`doctor`）、对比（`diff`）与迁移 Rules / Skills / MCP / `.env`

## 正文
平时在 Claude Code、Cursor、Codex、VS Code、Antigravity、Trae、CodeBuddy、Qoder、OpenClaw 等工具之间切换，或换新电脑时，最头疼的是同步规则、Agent Skills、MCP 配置和 `.env` 密钥——直接让 AI 帮你复制又会把明文 API Key 读进上下文和对话日志。

我们刚发布了 `agent-skills-setup v0.14.0`（MIT 开源，纯 Python 3.11+ 标准库零依赖单脚本 + 91 款主流 AI 编程工具的 2026-12-19 一手官方文档索引）：

- **新增只读零泄露 `doctor` 体检**：一键检查 Git 误追踪密钥（自动放行 `.env.example`）、断链软链接、损坏的 JSON/TOML 配置、不合规 `SKILL.md`、过宽的 POSIX 密钥权限（`0644`）以及多 IDE 漂移提示，全程不落盘、不回显任何密钥值。
- **新增只读 `diff` 漂移对比**：用 `sha256[:8]` 指纹和变量名对比不同 IDE 配置差异，支持 `--fail-on-drift`（CI 门禁退出码 `3`）。
- **纵深防御导入安全加固**：在 `import-device` / `migrate` 应用阶段二次剥离 `hooks`、`permissions`、`bypassPermissions`、`apiKeyHelper`、`approval_policy`、`notify` 等非可移植高危键，防止篡改后的迁移包夹带提权或自动执行钩子。
- **覆盖 55 个内置声明式档案 + 91 款工具文档（116 篇文档 0 坏链）**，另附 `sync-skills`、`patch-mcp`、`copy-files` 三个通用原语。
- **诚实验证边界**：Ubuntu / macOS / Windows × Python 3.11–3.13 + CodeQL 共 13/13 CI 全绿（216 项自动化测试），实机 CLI 验证了 `claude` / `codex` / `dsh`，91 行全量桌面 GUI 矩阵仍如实标为 `not-run`。

GitHub Release（附 `SHA256SUMS` 与固定 SHA 安装命令）：https://github.com/Luckycat133/skills-repo/releases/tag/v0.14.0
ClawHub：https://clawhub.ai/Luckycat133/agent-skills-setup
