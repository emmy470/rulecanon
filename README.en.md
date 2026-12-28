<p align="center">
  <a href="https://github.com/emmy470/rulecanon/blob/main/README.md">简体中文</a> · <strong>English</strong>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/emmy470/rulecanon/main/assets/logo.svg" width="112" alt="rulecanon · AI assistant rule synchronization and validation">
</p>

# rulecanon · AI assistant rule synchronization and validation

**Define rules once in `agents.yaml`, generate rule files for twelve targets, and check for drift and conflicts in CI.**

[![CI](https://github.com/emmy470/rulecanon/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/emmy470/rulecanon/actions/workflows/ci.yml?query=branch%3Amain)
[![PyPI](https://img.shields.io/pypi/v/rulecanon.svg?logo=pypi)](https://pypi.org/project/rulecanon/)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![MIT License](https://img.shields.io/badge/License-MIT-20765C.svg)](https://github.com/emmy470/rulecanon/blob/main/LICENSE)

> See the [changelog](https://github.com/emmy470/rulecanon/blob/main/CHANGELOG.md) for version changes and [GitHub Releases](https://github.com/emmy470/rulecanon/releases) for distributions and checksums.

## Installation

Python 3.11 or newer is required. Install `v0.8.0` from GitHub with pipx. Existing `version: 1` rule sources work directly. [Release notes](https://github.com/emmy470/rulecanon/releases/tag/v0.8.0)

```console
pipx install https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-0.8.0-py3-none-any.whl
rulecanon --version
```

If an older version is already installed with pipx, add `--force` to the command above to upgrade. You can also run `pipx install rulecanon` to install from PyPI, then use `rulecanon --version` to confirm that the installation includes the features you need.

To work on rulecanon from source, synchronize the development environment from the repository root with [uv](https://docs.astral.sh/uv/):

```console
uv sync --locked --python 3.11 --extra dev
```

## Desktop GUI distributions

Since `v0.7.0`, rulecanon includes a Tkinter desktop interface named `rulecanon-gui` that reuses the existing configuration, validation, generation, import, and reporting logic. After installing the wheel with pipx, launch it directly:

```console
rulecanon-gui
```

`v0.8.0` follows your system language and defaults to English for locales other than Chinese. Click **简体中文** or **English** in the top right to switch languages while keeping the project paths, selected targets, source preview and current findings. You can also choose the language at launch. Try the bundled examples from the repository root.

```console
uv run rulecanon-gui examples/desktop --lang zh-CN
uv run rulecanon-gui examples/findings --lang en --smoke
```

Open the [multi-target example](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/desktop/agents.yaml) with all configured targets selected by default. Select only `cursor` to preview the same changes as `rulecanon diff --source examples/desktop/agents.yaml --target cursor`. Changing the selection reruns read-only checks. `Ctrl+G` writes only the selected targets. Shared rules are always linted. Clearing all targets leaves source diagnostics available and disables generation, including the shortcut.

Partial generation preserves other targets’ files, including obsolete managed files. Selecting all also checks for leftovers from disabled targets. Review and remove obsolete files in scope before generating. `--force` applies only to unmanaged files in scope. The rule source is always protected.

The standalone desktop executables bundle Python. This release provides Windows x64 and Linux x64 archives. [v0.8.0 downloads and checksums](https://github.com/emmy470/rulecanon/releases/tag/v0.8.0)

- **Windows x64** — Extract the archive and run `rulecanon-gui.exe`. [Download ZIP](https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-gui-windows-x64.zip)
- **Linux x64** — Extract the archive and run `./rulecanon-gui` from the extracted directory in an X11 or Wayland desktop session. [Download ZIP](https://github.com/emmy470/rulecanon/releases/download/v0.8.0/rulecanon-gui-linux-x64.zip)
- **macOS** — The latest standalone release for Apple Silicon and Intel is `v0.7.1`. Extract the archive and open `rulecanon-gui.app`. [Download arm64 or x64](https://github.com/emmy470/rulecanon/releases/tag/v0.7.1)

Windows and Linux binaries are distributed without commercial code signatures. Each GUI archive has GitHub build provenance. Place the two `v0.8.0` archives and their `GUI-SHA256SUMS` file in the same folder. Verify the checksums on Linux or Git Bash and check provenance with GitHub CLI.

```console
sha256sum --check GUI-SHA256SUMS
gh attestation verify rulecanon-gui-windows-x64.zip --repo emmy470/rulecanon --signer-workflow emmy470/rulecanon/.github/workflows/gui-release.yml --source-ref refs/tags/v0.8.0
gh attestation verify rulecanon-gui-linux-x64.zip --repo emmy470/rulecanon --signer-workflow emmy470/rulecanon/.github/workflows/gui-release.yml --source-ref refs/tags/v0.8.0
```

The GUI opens a project directory, selects the rule source and output directory, runs read-only checks (`F5`), generates files (`Ctrl+G`, with an optional `--force` checkbox for unmanaged files), imports existing rules, creates a new rule source, and saves a complete diagnostic report (`Ctrl+S`). The main area lists findings, while the lower area provides Diff, Rule source, and Diagnostic report tabs. `Ctrl+O` opens another project. All processing stays local and makes no model or network calls.

## Quick start

Run these commands in your own repository:

```console
rulecanon init --targets agents,claude,cursor,cline,roo,continue,amazonq
rulecanon generate
rulecanon check
```

You can also run the synthetic example bundled with the rulecanon source repository:

```console
uv run rulecanon generate --source examples/minimal/agents.yaml --out-dir .tmp/demo
uv run rulecanon check --source examples/minimal/agents.yaml --out-dir .tmp/demo
```

After editing `agents.yaml`, use `rulecanon diff` to preview changes before synchronizing them with `rulecanon generate`. Use `rulecanon check` in CI for continuous validation.

![Terminal demo: a manual CLAUDE.md edit causes a drift finding, then regeneration makes the check pass](https://raw.githubusercontent.com/emmy470/rulecanon/main/assets/demo.gif)

## Migrating existing rules

After installing `v0.2.0` or newer, run these commands in the project that you want to migrate:

```console
rulecanon import
rulecanon import --write
rulecanon generate --out-dir .tmp/rulecanon-review
rulecanon check --out-dir .tmp/rulecanon-review
```

The first command only prints a YAML preview, including the original rule text. Only `--write` creates `agents.yaml`, and it never overwrites an existing file. The original Markdown files remain unchanged throughout. You can explicitly select rule files in the same project, or use `--source` to choose a new rule source path:

```console
rulecanon import AGENTS.md --write --source "review draft.yaml"
```

By default, import reads only `AGENTS.md` and `CLAUDE.md` in the current directory. When you pass explicit file paths, it creates the rule source in the owning project root by default. Common level-one and level-two headings become rule entries, preserving each file's body, section order, and original target applicability. Import does not expand `@` references, infer directory scopes, or merge rules across targets, and it does not guarantee that generated formatting will match the source byte for byte. Review the rule source and generated output in a separate directory before deciding which rules to share or which existing files to manage with rulecanon.

### GitHub Copilot (available since `v0.2.2`)

Project-level Copilot rules must be selected explicitly. You can import them alone or list other existing rule files from the same project in one command:

```console
rulecanon import .github/copilot-instructions.md
rulecanon import .github/copilot-instructions.md --write
```

The command creates `agents.yaml` in the project root by default, rather than under `.github`. Imported rules apply only to `copilot` and are generated to `.github/copilot-instructions.md`. Rule files under `.github/instructions/` are not scanned. If `agents.yaml` already exists, preview the import first or use `--source` to write a separate draft for review.

### More agents (available since `v0.4.0`)

This version adds project rules for Cline, Roo Code, Continue, and Amazon Q Developer. They use the same rule source, priorities, scopes, and target overrides as the existing targets:

```console
rulecanon init --targets cline,roo,continue,amazonq
rulecanon import .clinerules/rulecanon.md .roo/rules/rulecanon.md \
  .continue/rules/rulecanon.md .amazonq/rules/rulecanon.md
```

Zed, Junie, Goose, and OpenHands currently prefer `AGENTS.md`, so use the `agents` target for them without generating duplicate copies.

### All targets (available since `v0.6.0`)

`rulecanon import` can now import rules back from all twelve generated targets. Default discovery still reads only `AGENTS.md` and `CLAUDE.md` in the current directory; pass other targets explicitly:

```console
rulecanon import GEMINI.md .windsurfrules .aider.conf.yml \
  .cursor/rules/rulecanon-project.mdc .cursor/rules/rulecanon-rule-checks.mdc
rulecanon import AGENTS.generated.yaml --source restored.yaml
```

- Gemini reads `GEMINI.md`. Windsurf reads `.windsurf/rules/rulecanon.md` and the legacy `.windsurfrules`.
- Aider reads the local Markdown files referenced by the `read` field in `.aider.conf.yml` (a string or a list), or you can import `CONVENTIONS.md` or `RULECANON.CONVENTIONS.md` directly. Absolute paths, `..` escapes, globs, and non-Markdown files are rejected.
- Cursor can import multiple `.cursor/rules/*.mdc` files in one command, preserving rule IDs, order, `description`, `globs`, and `alwaysApply` overrides. The generated `rulecanon-project.mdc` file is ignored automatically. The generator uses `rulecanon-rule-*.mdc` filenames; existing hand-written Cursor files remain in place after migration and should be reviewed manually for cleanup.
- `AGENTS.generated.yaml` is a complete structured snapshot and must be imported alone. Importing it restores rules, targets, lint settings, defaults, and overrides.
- Import still only reads rule text. It does not execute commands, expand `@` references, or overwrite an existing rule source. Review generated output in a separate directory before managing existing files.

## What problem does it solve?

Different tools read different rule files. When a team updates one configuration, other copies can become stale or even require conflicting behavior. rulecanon keeps editable rules in one place so generation and validation use the same input.

## Command reference

| Command | Purpose |
|---|---|
| `rulecanon --help` / `--version` | Show help / the installed version |
| `rulecanon init` / `list` | Create a rule source / list target status |
| `rulecanon import` / `import --write` | Preview a YAML rule source from existing rule files / create a new rule source only |
| `rulecanon generate` | Render and update files for configured targets |
| `rulecanon diff` / `generate --dry-run` | Preview generated file differences without writing files |
| `rulecanon history --base <Git ref>` | Compare the rule source in Git history with the working tree without writing files |
| `rulecanon generate --check` | Check generated files for drift without running lint |
| `rulecanon check` | Check both drift and static lint without modifying the rule source or generated files |
| `rulecanon check --format json` | Write a versioned check report to standard output for scripts and CI |
| `rulecanon lint --rules conflict,duplicate` | Select lint types. Without `--rules`, run all checks except drift |
| `rulecanon-gui` | Launch the local desktop GUI for checking, generation, import, and report export |

## Compare rules with Git history

Since `v0.3.0`, you can compare a commit with the rule source in the current working tree when Git is installed. The command uses `agents.yaml` by default, with the same repository-relative path on both sides. It compares the working-tree file rather than the index.

```console
rulecanon history --base HEAD
rulecanon history --base main --source config/agents.yaml
```

The report lists the base commit, rules added, removed, or modified by ID, the fields that changed, and override changes. It also reports changes to project settings, defaults, targets, and lint configuration. Rule bodies and configuration values do not appear in the report. Changes limited to YAML comments, mapping-key order, line endings, or rule-list order are not reported. Changing a rule ID is reported as removal of the old rule and addition of the new rule.

The command reads only local Git objects. It does not switch branches, write files, or fetch missing objects. A successful comparison exits with `0`, even when changes are found. Invalid references, a missing rule source in history or the working tree, invalid configuration, and similar errors exit with `2`. To check generated files for drift, continue using `rulecanon diff` or `rulecanon check`.

## Rule sources and generated files

The [minimal `agents.yaml` example](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/minimal/agents.yaml) uses synthetic data. By default, it generates `agents` and `claude`. Use `targets` to select other targets. If `--out-dir` is omitted, output is written beside the rule source in the same project directory. `diff`, `generate --dry-run`, and `generate --check` do not write files.

`generate` preserves files that do not contain a generation marker. Run `diff` first to review changes and migrate existing rules. Only an explicit `generate --force` can replace those files, and the source configuration remains protected. Since `v0.2.1`, disabling a target or deleting or renaming a Cursor rule causes validation to report the remaining managed file as `obsolete`, which the maintainer reviews and removes manually.

| Target ID | Generated path |
|---|---|
| `agents` | [AGENTS.md format](https://agents.md/): `AGENTS.md` |
| `claude` | [Claude Code](https://code.claude.com/docs/en/memory): `CLAUDE.md` |
| `cursor` | [Cursor Project Rules](https://cursor.com/docs/context/rules): `.cursor/rules/rulecanon-*.mdc` |
| `copilot` | [GitHub Copilot](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions): `.github/copilot-instructions.md` |
| `cline` | [Cline Rules](https://docs.cline.bot/customization/cline-rules): `.clinerules/rulecanon.md` |
| `roo` | [Roo Code Rules](https://docs.roocode.com/features/rules): `.roo/rules/rulecanon.md` |
| `continue` | [Continue Rules](https://docs.continue.dev/customize/deep-dives/rules): `.continue/rules/rulecanon.md` |
| `amazonq` | [Amazon Q Markdown Rules](https://docs.aws.amazon.com/amazonq/latest/qdeveloper-ug/context-project-rules.html): `.amazonq/rules/rulecanon.md` |
| `gemini` | [Gemini CLI](https://geminicli.com/docs/cli/gemini-md): `GEMINI.md` |
| `windsurf` | [Windsurf Workspace Rules](https://docs.windsurf.com/windsurf/cascade/memories): `.windsurf/rules/rulecanon.md` |
| `aider` | [Aider configuration](https://aider.chat/docs/config/aider_conf.html): `.aider.conf.yml` (read-only reference to `RULECANON.CONVENTIONS.md`) |
| `agents-yaml` | `AGENTS.generated.yaml`: a complete structured rule snapshot that avoids a name collision with the input `agents.yaml` on case-insensitive file systems |

`applies_to` controls which tool files include a rule. Cursor supports native glob scopes. Other Markdown outputs retain `scope` as explanatory text. Continue files include the "always apply" frontmatter. The structured snapshot contains every rule and override and is not intended as an editing entry point.

## Checks and exit codes

| Default level | Checks |
|---|---|
| `error` | `drift` (missing, modified, or obsolete outputs), `dangerous` (dangerous instructions or suspected credentials), `hidden_char` (zero-width characters, bidirectional text controls, and similar characters) |
| `warn` | `conflict`, `scope_conflict`, `duplicate`, `bloat` (a single file exceeding the estimated token limit) |

For `check` and `lint`, exit code `0` means there are no blocking findings (warnings may still exist), `1` means an error occurred or a `fail_on` rule matched, and `2` means invalid configuration, arguments, or paths. For `generate --check`, `1` means drift and nothing else.

Configure policy at the top level of the project's rule source, or temporarily make conflict warnings blocking with `rulecanon check --fail-on conflict`. The `conflict` blocking policy also includes `scope_conflict`.

```yaml
lint:
  fail_on: [conflict]
  token_limit: 4000
```

Since `v0.5.0`, conflict detection compares normalized directives within one rule and across rules that apply to common targets. It recognizes common Chinese and English modal forms, negation, passive forms, verb inflections, articles, and a small fixed set of synonyms, such as `Use X` vs. `Avoid using X`, `Enable X` vs. `Do not enable X`, and `必须采用 X` vs. `不得使用 X`. Detection runs locally and deterministically without model calls. It compares complete action phrases and does not perform open-ended semantic inference.

Scopes are checked by glob intersection. For example, `src/**` overlaps `src/api/**`, and `src/**/*.py` overlaps `**/*.py`, while `src/**` and `tests/**` remain isolated. Overlapping non-global scopes with equal `priority` report `scope_conflict`; other contradictions report `conflict`. Duplicate detection uses the same scope-overlap logic.

### Machine-readable reports

Run this synthetic example from the repository root. It produces nine findings, four of which block the check, and exits with `1`.

```console
rulecanon check --source examples/findings/agents.yaml --format json
```

`schema_version` is the integer `1`. The `counts` object contains `total`, `error`, `warn` and `blocking` counts. Each entry in `findings` has a check ID (`rule`), `severity`, `path`, one-based `line` (`null` for file-level findings), `message` and a `blocking` flag. A warning selected by `fail_on` counts as blocking and keeps its `warn` severity. [JSON Schema](https://github.com/emmy470/rulecanon/blob/v0.8.0/schemas/check-v1.schema.json) · [Example report](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/findings/report.json)

On a completed check, `error` is `null`. The top-level `blocking` flag is `false` for exit code `0` and `true` for exit code `1`. An invalid source, output path or `--fail-on` value produces exit code `2`, `error: "invalid_input"`, `blocking: true`, zero counts and an empty `findings` array. JSON contains diagnostic metadata only and omits rule bodies, diffs and matched credentials. Use the default text format locally for input error details.

## CI integration

The [repository CI](https://github.com/emmy470/rulecanon/blob/v0.8.0/.github/workflows/ci.yml) defaults to Linux, Windows and macOS on Python 3.11 and 3.14 with a 95% coverage gate. The `v0.8.0` release checks cover Windows and Linux. CI also checks formatting, types, builds, installation and public examples. The [composite Action](https://github.com/emmy470/rulecanon/blob/v0.8.0/action.yml) runs read-only `rulecanon check` and writes diagnostic metadata to the GitHub Actions Job Summary, omitting rule bodies, diffs and matched credentials.

The following workflow pins the Action to the `v0.8.0` release tag.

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
          # out-dir: .                  # defaults to the source file's directory
          # fail-on: conflict            # conflicts warn by default
```

The [synthetic example](https://github.com/emmy470/rulecanon/blob/v0.8.0/examples/findings/agents.yaml) demonstrates all seven finding categories in one command. It is expected to exit with `1` while leaving the source and existing generated files unchanged:

```console
uv run rulecanon check --source examples/findings/agents.yaml --format markdown
```

## Who uses it?

The first integration is rulecanon's own synthetic examples. There are currently no external adoption cases.

## How it differs from manual maintenance

Copying rules by hand depends on conventions. rulecanon replaces manual synchronization with deterministic generation and line-level difference checks while preserving each tool's native file format.

## FAQ

**Does it execute commands written in rules?** The design only reads and processes rule text. It does not execute it.

**Where do tests and development records live?** Tests live in the public `tests/` directory and use synthetic fixtures only. Local development records live in `docs/dev/`, which is excluded by `.gitignore`. Public documentation and synthetic examples are unaffected.

## Roadmap

`v0.6.0` added reverse import for all twelve targets. `v0.7.0` introduced the desktop GUI and `v0.7.1` completed both macOS architectures and GUI build provenance. `v0.8.0` adds Simplified Chinese and English switching, per-target checks and generation, and `rulecanon check --format json`.

## License / Contributing

Run `uv run pytest` from the repository root to execute the public test suite. [MIT License](https://github.com/emmy470/rulecanon/blob/v0.8.0/LICENSE)

## Author and acknowledgements

- **Author:** GitHub: https://github.com/emmy470 | Gitee: https://gitee.com/KingSleyF
