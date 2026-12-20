# Changelog

本文记录 rulecanon 面向使用者的版本变更。

## [0.6.0] - 2026-12-20

### 新增

- `rulecanon import` 支持全部十二种生成目标的反向导入：新增 Gemini（`GEMINI.md`）、Windsurf（`.windsurf/rules/rulecanon.md` 与旧版 `.windsurfrules`）、Aider（`.aider.conf.yml`、`CONVENTIONS.md`、`RULECANON.CONVENTIONS.md`）、Cursor（`.cursor/rules/*.mdc` 多文件）与结构化快照 `AGENTS.generated.yaml` 的导入。
- Cursor 导入保留规则 ID、顺序、`description`、`globs` 和 `alwaysApply` 覆盖项，自动忽略 rulecanon 生成的 `rulecanon-project.mdc`；同一目标可一次导入多个 Cursor 规则文件。
- Aider 配置导入读取 `.aider.conf.yml` 的 `read` 字段，支持字符串或列表，只允许项目目录内的本地 Markdown 文件，拒绝绝对路径、`..` 逃逸、通配符和非 Markdown 文件。
- `AGENTS.generated.yaml` 可单独导入并完整恢复规则、目标、lint、默认值和覆盖配置，保持 `version: 1` schema 不变。
- 公开测试扩充至 322 项，新增全目标生成与导入回环、Cursor 覆盖项、Aider 路径安全及结构化快照回归；CI 安装版构建新增全目标迁移冒烟。

### 修复

- Cursor 目标在规则带非全局作用域且 `alwaysApply: true` 时保留 `globs` 元数据，避免再次导入时丢失作用域。
- `rulecanon import` 的帮助文本改为支持原生规则文件，不再限定为 Markdown。

### 兼容性

- 默认 `import` 仍只发现当前目录的 `AGENTS.md` 和 `CLAUDE.md`；其他目标须显式传入路径。
- `--write` 仍只新建规则源且不覆盖已有文件，输入文件保持只读。
- 配置 schema 保持 `version: 1`，无需迁移；生成产物与既有命令兼容。

## [0.5.0] - 2026-12-18

### 新增

- 冲突检测新增确定性语义归一化，支持中英文常见情态词、否定、被动表达、动名词与动词词形、冠词及少量固定同义表达；情态词包裹开关或许可动词时也会归一到同一约束，例如 `Use X` / `Avoid using X`、`Enable X` / `Do not enable X`、`Allow X` / `Never allow X`、`必须采用 X` / `不得使用 X`。
- 非全局 glob 作用域改用交集推断，支持 `**`、`*`、`?` 与字符类。`src/**` 与 `src/api/**`、`src/**/*.py` 与 `**/*.py` 会被识别为重叠，互不相交的作用域保持隔离；无法解析的扩展语法按保守重叠处理。重复规则检测同步使用作用域交集。

### 变更

- 重叠的非全局作用域在相同 `priority` 下的互斥指令报告为 `scope_conflict`；全局作用域或不同 `priority` 的冲突仍报告为 `conflict`。默认等级与 `--fail-on conflict` 行为保持不变。
- 配置 schema 保持 `version: 1`，无需迁移；命令行参数与生成产物不变。

## [0.4.1] - 2026-12-17

### 新增

- `tests/` 测试集纳入公开仓库，全部使用合成数据，覆盖配置校验、生成、迁移、漂移与 lint、Git 历史及跨平台文件行为。
- CI 新增 Linux、Windows、macOS 与 Python 3.11、3.14 的六组合测试矩阵，运行 Ruff、格式检查、mypy 和 pytest。

### 变更

- pytest 默认统计 `rulecanon` 覆盖率，低于 95% 时失败。
- 补充 CLI 参数冲突、无效配置、非文本 YAML 键、目标默认值、覆盖规则 lint、作用域隔离及异常生成文件等边界回归测试。

### 文档

- 中英文 README 同步更新安装命令、Action 标签和开发测试说明；源码发行包同时包含两份 README。

## [0.4.0] - 2026-12-13

### 新增

- 增加 Cline、Roo Code、Continue 和 Amazon Q Developer 目标，生成 `.clinerules/rulecanon.md`、`.roo/rules/rulecanon.md`、`.continue/rules/rulecanon.md` 和 `.amazonq/rules/rulecanon.md`。
- `rulecanon import` 可显式导入上述四个目标的原生规则文件，并识别由 rulecanon 自己生成的文件，避免把生成头和项目说明重复导入为规则。

### 修复

- Linux 和 macOS 上的原子写入现在保留已有文件权限，新建规则文件使用 `0644`，不再继承临时文件的 `0600` 权限。
- CI 接入文档改用当前发行标签，并补充新目标、导入、漂移检查和文件权限回归。

## [0.3.0] - 2026-12-11

### 新增

- `rulecanon history --base <Git ref>` 只读比较历史规则源与当前工作树。按规则 ID 列出新增、删除和修改，另列项目配置及目标覆盖项变化；报告不回显规则正文。纯 YAML 格式变化不算改动；现有生成文件漂移和 lint 判定不变。
- 增加基于真实 Git 提交的安装版 CI 回归，验证格式等价、规则变更、错误和只读性。

## [0.2.2] - 2026-12-10

新增 GitHub Copilot 项目级规则迁移。[GitHub Release](https://github.com/emmy470/rulecanon/releases/tag/v0.2.2)

### 新增

- `rulecanon import` 支持显式导入项目级 `.github/copilot-instructions.md`。可单独导入或与同项目的 `AGENTS.md`、`CLAUDE.md` 一次导入，Copilot 规则只适用于 `copilot`；默认仍只发现 `AGENTS.md` 和 `CLAUDE.md`。
- 在 CI 中用安装后的 wheel 回归验证 Copilot 迁移、停用目标后的漂移、同一章节内的冲突，以及编号禁止指令。

## [0.2.1] - 2026-12-10

补丁版修复了漂移、冲突和危险指令检查中的三个问题。[GitHub Release](https://github.com/emmy470/rulecanon/releases/tag/v0.2.1) · [PyPI](https://pypi.org/project/rulecanon/0.2.1/)

### 修复

- 停用目标后，`check` 和 `generate --check` 会将遗留的托管文件报告为漂移。
- `conflict` 也会检查同一条规则内的互斥指令，包括从同一 Markdown 章节导入的指令。
- `dangerous` 正确识别编号列表中禁止执行危险操作的语句。

## [0.2.0] - 2026-12-10

从 [GitHub Release](https://github.com/emmy470/rulecanon/releases/tag/v0.2.0) 下载。

### 新增

- `rulecanon import` 将现有 `AGENTS.md` / `CLAUDE.md` 转为 `agents.yaml`，保留规则顺序及各自适用目标。默认只预览；`--write` 仅新建规则源，不改原文件或覆盖旧配置。
- 支持显式选择同一目录内的输入文件，或用 `--source` 指定新的规则源路径。不展开 Markdown 引用，也不推断作用域或自动合并跨目标规则。

### 修复

- Windows 下创建规则源时保留已有文件和符号链接，包括目标已不存在的链接。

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
