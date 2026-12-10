# Changelog

本文记录 rulecanon 面向使用者的版本变更。

## [0.1.0] - 2026-12-10

首个正式版本，已发布到 [GitHub](https://github.com/emmy470/rulecanon/releases/tag/v0.1.0) 和 [PyPI](https://pypi.org/project/rulecanon/0.1.0/)。

### 新增

- 在一份 `agents.yaml` 中定义规则、优先级、作用域、目标和覆盖项。支持八种目标：AGENTS.md、Claude Code、Cursor、GitHub Copilot、Gemini CLI、Windsurf、Aider 和结构化快照 `AGENTS.generated.yaml`。
- 提供 `init`、`generate`、`diff`、`list`、`lint` 和 `check`。`diff` 和 `generate --dry-run` 可预览；`generate --check` 只查漂移，`check` 同时检查漂移和静态 lint，均不会写入文件。
- 检查缺失或已修改的生成文件、旧 Cursor 产物、冲突、近似重复、危险指令、隐藏字符和超长文件。冲突默认告警，可用 `--fail-on conflict` 将其设为阻断项。
- 提供 GitHub Actions 复合 Action，在 Job Summary 中汇总检查结果，不回显正文、差异或命中的凭据值。

### 已知边界

- 冲突与危险指令基于文字模式检测，不是完整语义分析；不同非全局 glob 不做重叠推断。
- 生成默认保留未托管的目标文件，旧 Cursor 产物需用户审阅后手动清理。
- 现有 Markdown 规则的反向导入尚未支持。
