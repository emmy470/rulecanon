# Changelog

本文记录 rulecanon 面向使用者的版本变更。

## [0.8.0] - 2026-12-28

本版提供 Windows x64 和 Linux x64 桌面归档。macOS 用户可下载 [v0.7.1 的 arm64 或 x64 归档](https://github.com/emmy470/rulecanon/releases/tag/v0.7.1)。原有 `version: 1` 规则源可直接使用。[GitHub Release](https://github.com/emmy470/rulecanon/releases/tag/v0.8.0) · [PyPI](https://pypi.org/project/rulecanon/0.8.0/)

### 新增

- 桌面界面根据系统语言选择简体中文或 English，支持 `--lang zh-CN`、`--lang en` 和窗口内切换。切换时保留当前路径、规则源预览、检查结果和所选标签页。
- GUI 构建流程在打包前和解压后分别用两种语言运行 `--smoke`。
- 桌面端默认选中全部已配置目标，支持按目标检查、预览和局部生成。检查共享规则时保留完整规则源，取消全部勾选后停用生成。
- GUI 发布工作流可用 `skip_macos` 单独发布 Windows 和 Linux 归档。校验清单与构建来源证明覆盖当次选定的全部归档。
- `rulecanon check --format json` 输出版本为 `1` 的检查报告，含分类计数、发现位置、诊断消息和逐项阻断状态。三种报告格式共用退出码和阻断策略。[JSON Schema](https://github.com/emmy470/rulecanon/blob/v0.8.0/schemas/check-v1.schema.json) · [合成报告](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/findings/report.json)

### 修复

- 差异预览与导出的完整报告按行显示统一差异，隐藏控制字符继续以转义形式显示。
- 修复同一行内用英文句末标点和空格分隔的多条指令可能漏报冲突的问题，文件扩展名和版本号中的句点按原文处理。
- 规则源中的无效 YAML 日期、类型标记和非法 Unicode 转义会在读取时以退出码 `2` 报错。

## [0.7.1] - 2026-12-25

### 新增

- 桌面 GUI 发行版新增 macOS x64（Intel）可执行归档 `rulecanon-gui-macos-x64.tar.gz`，与现有 `rulecanon-gui-macos-arm64.tar.gz` 形成双架构覆盖，两份归档均在原生运行器上完成打包与解压后 `--smoke` 自检。
- GUI 归档发布流程新增 GitHub 构建来源证明（build provenance attestation），对四份 GUI 归档签名，并按仓库、签名工作流与标签引用校验来源证明，同时回读校验 `GUI-SHA256SUMS` 与归档摘要。

### 变更

- GUI 发布工作流与 CI 的 GUI 构建矩阵扩展为 Windows x64、Linux x64、macOS arm64、macOS x64 四个原生目标。
- CI 的 macOS 测试运行器固定为 `macos-15-intel`（x64），macOS arm64 由 GUI 作业在 `macos-15` 上原生构建与自检，避免 arm64 队列容量不足导致作业取消。
- 中英文 README 与 GitHub About 同步更新至 `v0.7.1`，补充 macOS 双架构归档与 `gh attestation verify` 校验说明。
- 配置 schema 保持 `version: 1`，命令行参数、生成产物与检查规则兼容 `v0.7.0`。

## [0.7.0] - 2026-12-22

### 新增

- 增加 Tkinter 桌面界面 `rulecanon-gui`：可打开项目目录、选择规则源与输出目录、只读检查漂移和 lint、生成目标文件、导入已有规则、新建规则源并保存完整诊断报告，提供差异预览、规则源与诊断报告三个标签页以及 `Ctrl+O`、`F5`、`Ctrl+G`、`Ctrl+S` 快捷键。
- 在 GitHub Actions 的 Windows、Linux、macOS 原生运行器上使用 PyInstaller 构建桌面可执行程序，发布 `rulecanon-gui-windows-x64.zip`、`rulecanon-gui-linux-x64.zip`、`rulecanon-gui-macos-x64.tar.gz`（或对应 arm64 归档）及独立的 `GUI-SHA256SUMS` 校验清单。
- 增加应用图标资源：Windows `assets/icon.ico`、macOS `assets/icon.icns` 与包内 `logo.png`，GUI 窗口和打包后的可执行文件共用同一图标来源。
- 为 GUI 增加无交互 `--smoke` 自检参数，构建流程在打包前和解压归档后各执行一次冒烟，确认运行时版本、资源与规则加载正常。

### 修复

- GUI 工作区状态在加载时固定保存规则源文本与阻断状态，渲染阶段不再重新读取磁盘，避免文件被删除或外部修改后刷新窗口崩溃。
- 规则源路径无法解析、目录权限异常或报告保存失败时，GUI 统一在诊断报告标签页显示错误，不中断窗口事件循环。
- PyInstaller 打包显式排除 `mypy`、`setuptools` 等开发依赖，打包后检查确认未泄漏；Linux ZIP 保留可执行权限，macOS 归档保留 `.app` 结构，Linux/macOS/Windows 均在解压归档后验证可执行文件。

### 变更

- 保留 Python 包安装方式：`pipx install rulecanon` 或 wheel 安装后同时获得 `rulecanon` 与 `rulecanon-gui` 两个命令入口。
- GitHub About 更新为中英文两段说明，补充三端桌面 GUI 可执行程序信息。
- 配置 schema 保持 `version: 1`，命令行参数、生成产物与检查规则兼容 `v0.6.0`。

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

## 作者与致谢

- **作者**：GitHub：https://github.com/emmy470 ｜ Gitee：https://gitee.com/KingSleyF
