<p align="center">
  <strong>简体中文</strong> · <a href="https://github.com/emmy470/rulecanon/blob/main/README.en.md">English</a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/emmy470/rulecanon/main/assets/logo.svg" width="112" alt="rulecanon · AI 助手规则同步与校验">
</p>

# rulecanon · AI 助手规则同步与校验

**在一份 `agents.yaml` 中定义规则，为十二种目标生成规则文件，并在 CI 中检查漂移与冲突。**

[![CI](https://github.com/emmy470/rulecanon/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/emmy470/rulecanon/actions/workflows/ci.yml?query=branch%3Amain)
[![PyPI](https://img.shields.io/pypi/v/rulecanon.svg?logo=pypi)](https://pypi.org/project/rulecanon/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![MIT License](https://img.shields.io/badge/License-MIT-20765C.svg)](https://github.com/emmy470/rulecanon/blob/main/LICENSE)

> 版本变更见 [Changelog](https://github.com/emmy470/rulecanon/blob/main/CHANGELOG.md)，下载包和校验清单见 [GitHub Releases](https://github.com/emmy470/rulecanon/releases)。

## 安装

需要 Python 3.11 或更新版本。使用 pipx 从 GitHub Release 安装 `v0.8.0`，已有 `version: 1` 规则源可直接使用。[发行说明](https://github.com/emmy470/rulecanon/releases/tag/v0.8.0)

```console
pipx install https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-0.8.0-py3-none-any.whl
rulecanon --version
```

已通过 pipx 安装旧版时，可在上述安装命令中加入 `--force` 更新。也可通过 `pipx install rulecanon` 从 PyPI 安装；用 `rulecanon --version` 确认是否已达到所需功能的版本。

如需从源码开发，在仓库根目录用 [uv](https://docs.astral.sh/uv/) 同步开发环境：

```console
uv sync --locked --python 3.11 --extra dev
```

## 桌面 GUI 发行版

自 `v0.7.0` 起，项目提供 Tkinter 桌面界面 `rulecanon-gui`，复用现有配置加载、检查、生成、导入与报告逻辑。通过 pipx 安装 wheel 后可直接运行：

```console
rulecanon-gui
```

`v0.8.0` 根据系统语言选择简体中文或 English，其他语言默认使用 English。点击窗口右上角的 **English** 或 **简体中文** 可切换语言，项目路径、目标选择、规则源预览和本次检查结果都会保留。也可以在启动时指定语言。在源码仓库中用合成示例体验双语界面和窗口自检。

```console
uv run rulecanon-gui examples/desktop --lang zh-CN
uv run rulecanon-gui examples/findings --lang en --smoke
```

打开[多目标示例](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/desktop/agents.yaml)后，所有已配置目标默认选中。只勾选 `cursor` 时，差异预览与 `rulecanon diff --source examples/desktop/agents.yaml --target cursor` 对应。勾选变化会自动重新检查，`Ctrl+G` 只生成所选目标的文件。共享规则始终参与 lint。取消全部勾选后可查看规则源诊断，生成按钮和快捷键会停用。

局部生成会保留其他目标的文件，包括遗留的托管文件。全选时也会检查已停用目标的遗留文件。若所选范围包含过期文件，请先审阅并手动清理。`--force` 只允许替换所选目标的未托管文件，规则源始终受保护。

独立桌面程序内置 Python 环境。本次提供 Windows x64 和 Linux x64 两份归档。[v0.8.0 下载与校验清单](https://github.com/emmy470/rulecanon/releases/tag/v0.8.0)

- **Windows x64** 解压后运行 `rulecanon-gui.exe`。[下载 ZIP](https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-gui-windows-x64.zip)
- **Linux x64** 在 X11 或 Wayland 桌面环境中解压，进入目录后运行 `./rulecanon-gui`。[下载 ZIP](https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-gui-linux-x64.zip)
- **macOS** 的最新独立归档为 `v0.7.1`，支持 Apple Silicon 和 Intel。解压后打开 `rulecanon-gui.app`。[下载 arm64 或 x64 归档](https://github.com/emmy470/rulecanon/releases/tag/v0.7.1)

Windows 和 Linux 程序未使用商业代码签名。每份 GUI 归档都有 GitHub 构建来源证明。将两份 `v0.8.0` 归档及同版本 `GUI-SHA256SUMS` 放在同一目录，可在 Linux 或 Git Bash 中核对摘要，并用 GitHub CLI 验证来源。

```console
sha256sum --check GUI-SHA256SUMS
gh attestation verify rulecanon-gui-windows-x64.zip --repo emmy470/rulecanon --signer-workflow emmy470/rulecanon/.github/workflows/gui-release.yml --source-ref refs/tags/v0.8.0
gh attestation verify rulecanon-gui-linux-x64.zip --repo emmy470/rulecanon --signer-workflow emmy470/rulecanon/.github/workflows/gui-release.yml --source-ref refs/tags/v0.8.0
```

GUI 支持打开项目目录、选择规则源与输出目录、只读重新检查（`F5`）、生成文件（`Ctrl+G`，可勾选 `--force` 替换未托管文件）、导入已有规则、新建规则源以及保存完整诊断报告（`Ctrl+S`）。主区域显示检查发现，下方提供差异预览、规则源与诊断报告三个标签页；`Ctrl+O` 可快速打开项目。所有操作都在本地执行，不调用模型或外部服务。

## 快速开始

在自己的仓库里运行：

```console
rulecanon init --targets agents,claude,cursor,cline,roo,continue,amazonq
rulecanon generate
rulecanon check
```

也可以在 rulecanon 源码仓库根目录运行内置的合成示例：

```console
uv run rulecanon generate --source examples/minimal/agents.yaml --out-dir .tmp/demo
uv run rulecanon check --source examples/minimal/agents.yaml --out-dir .tmp/demo
```

编辑 `agents.yaml` 后，可先用 `rulecanon diff` 预览改动，再运行 `rulecanon generate` 同步；在 CI 中用 `rulecanon check` 持续检查。

![终端演示：手改 CLAUDE.md 后检查报漂移，重新生成后检查通过](https://raw.githubusercontent.com/emmy470/rulecanon/main/assets/demo.gif)

## 迁移已有规则

安装 `v0.2.0` 或更新版本后，在待迁移的项目目录运行：

```console
rulecanon import
rulecanon import --write
rulecanon generate --out-dir .tmp/rulecanon-review
rulecanon check --out-dir .tmp/rulecanon-review
```

第一条命令仅把 YAML 预览输出到终端，包含原规则正文。`--write` 才会新建 `agents.yaml`，即使同名文件存在也不覆盖；原 Markdown 全程保持原样。可显式选择同一项目下的规则文件，也可用 `--source` 指定新的规则源路径：

```console
rulecanon import AGENTS.md --write --source "review draft.yaml"
```

导入默认只看当前目录的 `AGENTS.md` 和 `CLAUDE.md`；显式传文件路径时，默认在所属项目根目录新建规则源。常见一级、二级标题会拆成规则条目，并保留每份文件的正文、章节顺序和原适用目标。导入不会展开 `@` 引用、推断目录作用域或自动合并规则，也不保证生成后的排版逐字一致。请先审核规则源和独立目录的生成结果，再决定哪些规则可共用、是否接管旧文件。

### GitHub Copilot（`v0.2.2` 起）

Copilot 的项目级规则须显式选择。可单独导入，或在同一条命令中列出同项目其他已有的规则文件：

```console
rulecanon import .github/copilot-instructions.md
rulecanon import .github/copilot-instructions.md --write
```

命令默认在项目根（不是 `.github`）新建 `agents.yaml`。导入的规则仅适用于 `copilot`，生成到 `.github/copilot-instructions.md`；不扫描 `.github/instructions/` 的作用域规则。已有 `agents.yaml` 时先预览，或用 `--source` 输出另一份草稿审阅。

### 更多 Agent（`v0.4.0` 起）

新增 Cline、Roo Code、Continue 和 Amazon Q Developer 项目规则。它们与原有目标使用同一规则源、优先级、作用域和目标覆盖：

```console
rulecanon init --targets cline,roo,continue,amazonq
rulecanon import .clinerules/rulecanon.md .roo/rules/rulecanon.md \
  .continue/rules/rulecanon.md .amazonq/rules/rulecanon.md
```

Zed、Junie、Goose 和 OpenHands 当前优先读取 `AGENTS.md`，继续使用 `agents` 目标即可，不需要再生成同类副本。

### 全部目标（`v0.6.0` 起）

`rulecanon import` 现在可以反向导入全部十二种生成目标。默认仍只发现当前目录的 `AGENTS.md` 和 `CLAUDE.md`，其他目标须显式传入路径：

```console
rulecanon import GEMINI.md .windsurfrules .aider.conf.yml \
  .cursor/rules/rulecanon-project.mdc .cursor/rules/rulecanon-rule-checks.mdc
rulecanon import AGENTS.generated.yaml --source restored.yaml
```

- Gemini 读取 `GEMINI.md`；Windsurf 读取 `.windsurf/rules/rulecanon.md` 和旧版 `.windsurfrules`。
- Aider 读取 `.aider.conf.yml` 中 `read` 字段引用的本地 Markdown（字符串或列表均可），也可直接导入 `CONVENTIONS.md` 或 `RULECANON.CONVENTIONS.md`。绝对路径、`..` 逃逸、通配符和非 Markdown 文件会被拒绝。
- Cursor 可一次导入多个 `.cursor/rules/*.mdc` 文件，保留规则 ID、顺序、`description`、`globs` 和 `alwaysApply` 覆盖项；rulecanon 生成的 `rulecanon-project.mdc` 会被自动忽略。生成器使用 `rulecanon-rule-*.mdc` 文件名，旧的手写 Cursor 文件在迁移后仍会保留，需人工审阅是否清理。
- `AGENTS.generated.yaml` 是完整结构化快照，必须单独导入；导入后可恢复规则、目标、lint、默认值和覆盖配置。
- 导入仍只读取规则文本，不执行其中的命令、不展开 `@` 引用，也不会覆盖已有规则源；生成前建议先输出到独立目录审阅。

## 它解决什么问题

多个工具各读各的规则文件。团队更新一份配置时，其他副本可能已经过期，甚至要求相反的行为。rulecanon 的目标是把可编辑规则集中在一处，让生成和检查使用同一份输入。

## 命令速查

| 命令 | 职责 |
|---|---|
| `rulecanon --help` / `--version` | 显示帮助 / 安装版本 |
| `rulecanon init` / `list` | 初始化规则源 / 列出目标状态 |
| `rulecanon import` / `import --write` | 预览已有规则文件的 YAML 规则源 / 仅新建规则源 |
| `rulecanon generate` | 渲染并更新配置的目标文件 |
| `rulecanon diff` / `generate --dry-run` | 预览生成文件差异，不写文件 |
| `rulecanon history --base <Git ref>` | 对比 Git 历史与工作树中的规则源，不写文件 |
| `rulecanon generate --check` | 只读检查生成文件是否漂移，不运行 lint |
| `rulecanon check` | 同时检查漂移和静态 lint，不写规则源或生成文件 |
| `rulecanon check --format json` | 将带版本号的检查报告写到标准输出，供脚本和 CI 读取 |
| `rulecanon lint --rules conflict,duplicate` | 选择 lint 类型；不指定 `--rules` 时运行除漂移外的全部检查 |
| `rulecanon-gui` | 启动本地桌面 GUI，执行检查、生成、导入与报告保存 |

## 对比 Git 历史中的规则

从 `v0.3.0` 起，安装 Git 后可对比某次提交与当前工作树中的规则源。默认使用 `agents.yaml`；两边使用同一仓库相对路径。对比的是工作树文件，而不是暂存区。

```console
rulecanon history --base HEAD
rulecanon history --base main --source config/agents.yaml
```

报告列出基准提交、按 ID 新增／删除／修改的规则、变化的字段名和覆盖项，也会单列项目、默认值、目标和 lint 配置的变化。规则正文及配置值不出现在报告中。仅调整 YAML 注释、映射键顺序、换行格式或规则列表顺序，不会报告变化；改规则 ID 则报告旧规则删除、新规则新增。

命令只读取本地 Git 对象，不切换分支、不写文件、不拉取缺失对象。比较成功时退出 `0`（有变更也一样）；无效引用、历史或当前规则源缺失、配置无效等错误退出 `2`。如需检查生成文件是否漂移，继续用 `rulecanon diff` 或 `rulecanon check`。

## 规则源与生成文件

[最小 `agents.yaml` 示例](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/minimal/agents.yaml)使用合成数据。默认生成 `agents`、`claude`；用 `targets` 选择其他目标。未指定 `--out-dir` 时，输出与规则源位于同一项目目录。`diff`、`generate --dry-run` 和 `generate --check` 都不写文件。

`generate` 默认保留没有生成标记的文件。先运行 `diff` 审阅并迁入原有规则。显式 `generate --force` 才可替换这些文件，源配置始终受保护。自 `v0.2.1` 起，停用目标或删除、重命名 Cursor 规则后，检查会将遗留的托管文件标为 `obsolete`，由维护者审阅并手动清理。

| 目标 ID | 生成路径 |
|---|---|
| `agents` | [AGENTS.md 格式](https://agents.md/)：`AGENTS.md` |
| `claude` | [Claude Code](https://code.claude.com/docs/en/memory)：`CLAUDE.md` |
| `cursor` | [Cursor Project Rules](https://cursor.com/docs/context/rules)：`.cursor/rules/rulecanon-*.mdc` |
| `copilot` | [GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions)：`.github/copilot-instructions.md` |
| `cline` | [Cline Rules](https://docs.cline.bot/customization/cline-rules)：`.clinerules/rulecanon.md` |
| `roo` | [Roo Code Rules](https://docs.roocode.com/features/rules)：`.roo/rules/rulecanon.md` |
| `continue` | [Continue Rules](https://docs.continue.dev/customize/deep-dives/rules)：`.continue/rules/rulecanon.md` |
| `amazonq` | [Amazon Q Markdown Rules](https://docs.aws.amazon.com/amazonq/latest/qdeveloper-ug/context-project-rules.html)：`.amazonq/rules/rulecanon.md` |
| `gemini` | [Gemini CLI](https://geminicli.com/docs/cli/gemini-md)：`GEMINI.md` |
| `windsurf` | [Windsurf Workspace Rules](https://docs.windsurf.com/windsurf/cascade/memories)：`.windsurf/rules/rulecanon.md` |
| `aider` | [Aider 配置](https://aider.chat/docs/config/aider_conf.html)：`.aider.conf.yml`（只读引用 `RULECANON.CONVENTIONS.md`） |
| `agents-yaml` | `AGENTS.generated.yaml`：完整的结构化规则快照，避免与输入 `agents.yaml` 在大小写不敏感的文件系统上重名 |

`applies_to` 控制规则进入哪些工具的生成文件。Cursor 支持 glob 原生作用域；其他 Markdown 输出把 `scope` 保留为说明文字。Continue 文件带有“始终应用”的前置元数据。结构化快照包含所有规则与覆盖配置，不作为编辑入口。

## 检查规则与退出码

| 默认等级 | 检查项 |
|---|---|
| `error` | `drift`（缺失、修改或过期产物）、`dangerous`（危险指令或疑似凭据）、`hidden_char`（零宽字符、双向文本控制字符等） |
| `warn` | `conflict`、`scope_conflict`、`duplicate`、`bloat`（单文件估算 token 数超限） |

`check` 和 `lint`：退出 `0` 表示没有阻断项（可能有告警）；`1` 表示出现错误或命中 `fail_on`；`2` 表示配置、参数或路径错误。`generate --check` 的 `1` 仅表示漂移。

按项目在规则源顶层配置策略，或临时用 `rulecanon check --fail-on conflict` 将冲突告警设为阻断。`conflict` 阻断策略也包含 `scope_conflict`。

```yaml
lint:
  fail_on: [conflict]
  token_limit: 4000
```

自 `v0.5.0` 起，冲突检测会在同一条规则内和共同适用目标的规则之间比较归一化后的指令，支持常见中英文情态词、否定、被动表达、动词词形、冠词和少量固定同义表达，例如 `Use X` 与 `Avoid using X`、`Enable X` 与 `Do not enable X`、`必须采用 X` 与 `不得使用 X`。检测全程在本地确定性运行，不调用模型；只比较完整的动作短语，不做开放式语义推理。

作用域通过 glob 交集判断是否重叠。例如 `src/**` 与 `src/api/**`、`src/**/*.py` 与 `**/*.py` 会共同检查，`src/**` 与 `tests/**` 保持隔离。重叠的非全局作用域在相同 `priority` 下的互斥指令报告为 `scope_conflict`，其余互斥指令报告为 `conflict`；重复规则检测使用相同的作用域交集判断。

### 机器可读报告

在仓库根目录运行合成示例。它会报告 9 条发现，其中 4 条阻断，退出码为 `1`。

```console
rulecanon check --source examples/findings/agents.yaml --format json
```

`schema_version` 为整数 `1`。`counts` 分别给出 `total`、`error`、`warn` 和 `blocking` 的数量。`findings` 中的每一项包含检查规则 ID `rule`、等级 `severity`、路径 `path`、从 1 开始的行号 `line`（整文件问题为 `null`）、诊断消息 `message` 和阻断标记 `blocking`。告警命中 `fail_on` 后会计入阻断数，等级仍为 `warn`。[JSON Schema](https://github.com/emmy470/rulecanon/blob/v0.8.0/schemas/check-v1.schema.json) · [示例报告](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/findings/report.json)

检查完成时 `error` 为 `null`，顶层 `blocking` 对应退出码 `0`（`false`）或 `1`（`true`）。规则源、输出路径或 `--fail-on` 值无效时，退出码为 `2`，`error` 为 `"invalid_input"`，`blocking` 为 `true`，计数归零且 `findings` 为空。JSON 只输出诊断元数据，规则正文、差异和命中的凭据值均省略。需要具体输入错误时可在本地使用默认文本格式。

## CI 集成

[仓库 CI](https://github.com/emmy470/rulecanon/blob/v0.8.0/.github/workflows/ci.yml) 默认在 Linux、Windows、macOS 上用 Python 3.11 和 3.14 运行公开测试，覆盖率门槛为 95%。本次 `v0.8.0` 的验收平台为 Windows 和 Linux。CI 还检查格式、类型、构建、安装和公开示例。[复合 Action](https://github.com/emmy470/rulecanon/blob/v0.8.0/action.yml) 运行只读 `rulecanon check`，将诊断摘要写入 GitHub Actions Job Summary，省略规则正文、差异和命中的凭据值。

下列工作流将 Action 固定到 `v0.8.0` 发行标签。

```yaml
name: AI rules
on: [pull_request]
permissions:
  contents: read
jobs:
  rulecanon:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
        with:
          persist-credentials: false
      - uses: emmy470/rulecanon@v0.8.0
        with:
          source: agents.yaml
          # out-dir: .                  # 默认使用源文件所在目录
          # fail-on: conflict            # 默认冲突只告警
```

用一条命令查看全部七类问题的[合成演示](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/findings/agents.yaml)，预期退出 `1`，源文件和已有生成文件保持原样：

```console
uv run rulecanon check --source examples/findings/agents.yaml --format markdown
```

## 谁在用

首批接入场景是测试 rulecanon 自己的合成示例。暂无外部采用案例。

## 与手工维护的差异

手工复制规则依赖约定。rulecanon 用确定性生成和行级差异检查替代手工同步，同时保留各工具原生文件格式。

## FAQ

**会执行规则里写的命令吗？** 设计只读取和处理规则文本，不执行其中的内容。

**测试和开发记录放哪里？** 测试位于公开的 `tests/` 目录，全部使用合成示例；本地开发过程文档放在 `docs/dev/`，由 `.gitignore` 排除。公开文档与合成示例不受影响。

## 路线图

`v0.6.0` 支持十二种目标的反向导入，`v0.7.0` 增加桌面 GUI，`v0.7.1` 补齐 macOS 双架构归档和构建来源证明。`v0.8.0` 支持简体中文与 English 切换、按目标检查和生成，以及 `rulecanon check --format json`。

## License / Contributing

在仓库根目录运行 `uv run pytest` 执行公开测试。[MIT License](https://github.com/emmy470/rulecanon/blob/v0.8.0/LICENSE)

## 作者与致谢

- **作者**：GitHub：https://github.com/emmy470 ｜ Gitee：https://gitee.com/KingSleyF
