from pathlib import Path

import pytest
from typer.testing import CliRunner

from rulecanon.cli import app
from rulecanon.lint_patterns import claims, risky_categories

runner = CliRunner()


def cli(source: Path, command: str, *options: str):
    return runner.invoke(app, [command, "--source", str(source), *options])


def change_body(path: Path, first: str, second: str) -> None:
    text = path.read_text(encoding="utf-8")
    text = text.replace("Keep the instructions clear.", first)
    text = text.replace("Keep the example local.", second)
    path.write_text(text, encoding="utf-8")


def stamp(directory: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.relative_to(directory).as_posix(): (
            path.read_bytes(),
            path.stat().st_mtime_ns,
        )
        for path in directory.rglob("*")
        if path.is_file()
    }


def test_conflict_default_warn_and_check_is_read_only(source_file: Path) -> None:
    change_body(source_file, "Always run tests.", "Never run tests.")
    assert cli(source_file, "generate").exit_code == 0
    before = stamp(source_file.parent)
    result = cli(source_file, "check")
    assert result.exit_code == 0, result.output
    assert "warn [conflict]" in result.output
    assert "agents.yaml:13: warn [conflict]" in result.output
    assert "Never run tests" not in result.output
    drift_only = cli(source_file, "generate", "--check")
    assert drift_only.exit_code == 0 and "conflict" not in drift_only.output
    assert stamp(source_file.parent) == before


def test_check_reports_drift_and_conflict_together(source_file: Path) -> None:
    change_body(
        source_file, "Must verify local fixtures.", "Must not verify local fixtures."
    )
    out = source_file.parent / "not-created"
    before = stamp(source_file.parent)
    result = cli(source_file, "check", "--out-dir", str(out))
    assert result.exit_code == 1, result.output
    assert "error [drift]" in result.output and "warn [conflict]" in result.output
    assert not out.exists()
    assert stamp(source_file.parent) == before
    lint = cli(source_file, "lint", "--rules", "conflict")
    assert (
        lint.exit_code == 0
        and "[conflict]" in lint.output
        and "[drift]" not in lint.output
    )
    selected_drift = cli(source_file, "lint", "--rules", "drift")
    assert selected_drift.exit_code == 1 and "[drift]" in selected_drift.output


def test_fail_on_configuration_and_flag(source_file: Path) -> None:
    change_body(source_file, "Enable code formatting.", "Disable code formatting.")
    assert cli(source_file, "generate").exit_code == 0
    before = stamp(source_file.parent)
    strict = cli(source_file, "check", "--fail-on", "conflict")
    assert strict.exit_code == 1 and "warn [conflict]" in strict.output
    assert stamp(source_file.parent) == before
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("lint:\n  fail_on: [conflict]\n")
    assert cli(source_file, "check").exit_code == 1
    assert cli(source_file, "generate", "--check").exit_code == 0


def test_static_block_and_redaction_not_part_of_drift(source_file: Path) -> None:
    fabricated = "synthetic-credential-not-real"
    change_body(
        source_file,
        f'Set password = "{fabricated}" for this fixture.',
        "Use local examples.",
    )
    assert cli(source_file, "generate").exit_code == 0
    report = cli(source_file, "check")
    assert report.exit_code == 1 and "error [dangerous]" in report.output
    assert fabricated not in report.output
    assert "[drift]" not in report.output
    assert cli(source_file, "generate", "--check").exit_code == 0
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("lint:\n  severity:\n    dangerous: warn\n")
    report = cli(source_file, "check")
    assert report.exit_code == 0 and "warn [dangerous]" in report.output


def test_hidden_char_bloat_and_duplicate(source_file: Path) -> None:
    change_body(
        source_file,
        "Maintain design notes in one place.",
        "Maintain design notes in one place.",
    )
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("# Unicode marker: \u200b\nlint:\n  token_limit: 20\n")
    report = cli(source_file, "lint")
    assert report.exit_code == 1, report.output
    assert "error [hidden_char]" in report.output and "U+200B" in report.output
    assert "warn [duplicate]" in report.output and "warn [bloat]" in report.output
    assert "\u200b" not in report.output


def test_scoped_rule_conflicts_are_warnings(source_file: Path) -> None:
    change_body(source_file, "必须采用四空格缩进。", "不得采用四空格缩进。")
    body = (
        source_file.read_text(encoding="utf-8")
        .replace("    priority: 10", "    scope: src/**\n    priority: 20")
        .replace("    body: 不得", "    scope: src/**\n    body: 不得")
    )
    source_file.write_text(body, encoding="utf-8")
    report = cli(source_file, "lint")
    assert report.exit_code == 0 and "warn [scope_conflict]" in report.output
    assert cli(source_file, "lint", "--fail-on", "conflict").exit_code == 1
    as_conflict = cli(source_file, "lint", "--rules", "conflict")
    assert as_conflict.exit_code == 0 and "warn [conflict]" in as_conflict.output


def test_target_override_is_checked_for_conflicts(source_file: Path) -> None:
    text = source_file.read_text(encoding="utf-8").replace(
        "Keep the example local.", "Must not run tests."
    )
    source_file.write_text(
        text + "overrides:\n  claude:\n    earlier: Must run tests.\n",
        encoding="utf-8",
    )
    report = cli(source_file, "lint", "--rules", "conflict")
    assert report.exit_code == 0, report.output
    assert "warn [conflict] Rules earlier and later give opposing instructions." in (
        report.output
    )


def test_different_non_global_scopes_do_not_conflict(source_file: Path) -> None:
    change_body(source_file, "Always run tests.", "Never run tests.")
    text = source_file.read_text(encoding="utf-8").replace(
        "    priority: 10", "    scope: src/**\n    priority: 10"
    )
    text = text.replace("    priority: 20", "    scope: tests/**\n    priority: 20")
    source_file.write_text(text, encoding="utf-8")
    report = cli(source_file, "lint", "--rules", "conflict")
    assert report.exit_code == 0 and "No findings" in report.output


def test_disjoint_targets_and_scopes_do_not_conflict(source_file: Path) -> None:
    change_body(source_file, "Allow offline fixtures.", "Forbid offline fixtures.")
    body = (
        source_file.read_text(encoding="utf-8")
        .replace("    priority: 10", "    applies_to: [agents]\n    priority: 10")
        .replace("    priority: 20", "    applies_to: [claude]\n    priority: 20")
    )
    source_file.write_text(body, encoding="utf-8")
    result = cli(source_file, "lint", "--rules", "conflict")
    assert result.exit_code == 0 and "No findings" in result.output


def test_overlapping_non_global_scopes_report_scope_conflict(
    source_file: Path,
) -> None:
    change_body(
        source_file,
        "Use the shared cache.",
        "Avoid using the shared cache.",
    )
    text = source_file.read_text(encoding="utf-8")
    text = text.replace("    priority: 10", "    scope: src/**\n    priority: 20")
    text = text.replace(
        "    priority: 20\n    body: Avoid using the shared cache.",
        "    scope: src/api/**\n    priority: 20\n"
        "    body: Avoid using the shared cache.",
    )
    source_file.write_text(text, encoding="utf-8")

    report = cli(source_file, "lint")
    assert report.exit_code == 0, report.output
    assert "warn [scope_conflict]" in report.output
    assert cli(source_file, "lint", "--fail-on", "conflict").exit_code == 1
    as_conflict = cli(source_file, "lint", "--rules", "conflict")
    assert as_conflict.exit_code == 0 and "warn [conflict]" in as_conflict.output


def test_disjoint_nonglobal_scopes_remain_isolated(source_file: Path) -> None:
    change_body(source_file, "Run unit tests.", "Do not run unit tests.")
    text = source_file.read_text(encoding="utf-8")
    text = text.replace("    priority: 10", "    scope: src/web/**\n    priority: 10")
    text = text.replace(
        "    priority: 20\n    body: Do not run unit tests.",
        "    scope: src/api/**\n    priority: 20\n    body: Do not run unit tests.",
    )
    source_file.write_text(text, encoding="utf-8")

    report = cli(source_file, "lint")
    assert report.exit_code == 0 and "No findings" in report.output


def test_duplicate_check_uses_scope_overlap(source_file: Path) -> None:
    change_body(
        source_file,
        "Use the shared cache.",
        "Use the shared cache.",
    )
    text = source_file.read_text(encoding="utf-8")
    text = text.replace("    priority: 10", "    scope: src/**\n    priority: 10", 1)
    text = text.replace("    priority: 20", "    scope: src/api/**\n    priority: 20")
    source_file.write_text(text, encoding="utf-8")

    overlapping = cli(source_file, "lint", "--rules", "duplicate")
    assert overlapping.exit_code == 0, overlapping.output
    assert "warn [duplicate]" in overlapping.output

    disjoint = text.replace("scope: src/api/**", "scope: tests/**")
    source_file.write_text(disjoint, encoding="utf-8")
    isolated = cli(source_file, "lint", "--rules", "duplicate")
    assert isolated.exit_code == 0 and "No findings" in isolated.output


@pytest.mark.parametrize(
    ("positive", "negative"),
    [
        ("Always run tests.", "Never run tests."),
        ("Must read the guide.", "Must not read the guide."),
        ("must:build docs", "must_not:build docs"),
        ("Enable formatting.", "Disable formatting."),
        ("Allow temporary files.", "Forbid temporary files."),
        ("Testing is required.", "Testing is optional."),
        ("commit:generated docs", "no commit:generated docs"),
        ("test-first:changes", "test-after:changes"),
        ("启用离线模式。", "禁用离线模式。"),
        ("必须保存测试报告。", "不得保存测试报告。"),
        (
            "Use four-space indentation.",
            "Avoid using four-space indentation.",
        ),
        ("Run unit tests.", "Do not run unit tests."),
        (
            "Must use the shared cache.",
            "Forbid using the shared cache.",
        ),
        ("Unit tests are required.", "Unit tests are not allowed."),
        ("Enable automatic formatting.", "Turn off automatic formatting."),
        ("Formatting is enabled.", "Formatting is disabled."),
        ("Commit generated docs.", "No commit:generated docs."),
        ("使用 tabs。", "不要使用 tabs。"),
        ("必须采用四空格缩进。", "严禁使用四空格缩进。"),
        ("需要运行测试。", "不需要运行测试。"),
        ("启用离线模式。", "关闭离线模式。"),
        ("允许使用本地缓存。", "禁止使用本地缓存。"),
        (
            "Enable automatic formatting.",
            "Do not enable automatic formatting.",
        ),
        ("Allow offline fixtures.", "Never allow offline fixtures."),
        ("Must disable network caching.", "Enable network caching."),
        ("Do not disable offline mode.", "Disable offline mode."),
        ("Allow enabling offline mode.", "Disable offline mode."),
        ("Forbid disabling offline mode.", "Disable offline mode."),
        (
            "Must use the shared cache.",
            "Do not allow using the shared cache.",
        ),
        ("启用离线模式。", "不要启用离线模式。"),
        ("必须关闭离线模式。", "启用离线模式。"),
        ("不要关闭离线模式。", "关闭离线模式。"),
        ("允许启用离线模式。", "关闭离线模式。"),
        ("禁止启用离线模式。", "启用离线模式。"),
        ("禁止关闭离线模式。", "关闭离线模式。"),
        ("Must turn off telemetry.", "Enable telemetry."),
        ("Never forbid offline fixtures.", "Forbid offline fixtures."),
        ("Allow disabling offline mode.", "Enable offline mode."),
        ("Use tabs.", "You shall not use tabs."),
        ("Use tabs.", "You will not use tabs."),
        ("Use tabs.", "You must never use tabs."),
        ("Enable offline mode.", "Enable offline mode is forbidden."),
        ("Disable offline mode.", "Disable offline mode is forbidden."),
        ("Allow offline fixtures.", "Allow offline fixtures is prohibited."),
        ("Offline mode must be enabled.", "Offline mode is disabled."),
        ("Offline mode must be disabled.", "Offline mode is enabled."),
        ("Offline mode must not be enabled.", "Offline mode is enabled."),
        ("Offline mode must not be disabled.", "Offline mode is disabled."),
        ("Offline mode is required to be enabled.", "Offline mode is disabled."),
        (
            "Offline mode is allowed to be enabled.",
            "Offline mode is forbidden to be enabled.",
        ),
        ("Offline mode must be activated.", "Offline mode is deactivated."),
        ("Enable offline mode.", "Offline mode must be turned off."),
    ],
)
def test_directive_positive_pairs(positive: str, negative: str) -> None:
    first, second = claims(positive), claims(negative)
    assert any(first[key] != second[key] for key in first.keys() & second.keys())


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Always run tests.", "Always run tests."),
        ("Always run tests.", "Never remove tests."),
        ("Always run tests.", "Never run external tests."),
        ("Enable local caching.", "Disable network caching."),
        ("Allow a local config.", "Forbid a public config."),
        ("Testing is required.", "Formatting is optional."),
        ("commit:release notes", "no commit:temporary logs"),
        ("test-first:bug fixes", "test-after:docs changes"),
        ("启用离线模式。", "禁用在线模式。"),
        ("始终保存测试结果。", "不得删除测试结果。"),
        ("Run unit tests.", "Do not run external tests."),
        ("Must use the shared cache.", "Forbid using the network cache."),
        ("Commit generated docs.", "No commit:handwritten notes."),
        ("启用离线模式。", "关闭在线模式。"),
        ("必须采用四空格缩进。", "禁止使用制表符缩进。"),
        ("使用 tabs。", "不要使用空格。"),
        ("Enable local caching.", "Do not disable local caching."),
        ("Allow enabling offline mode.", "Disable online mode."),
        ("Do not allow network caching.", "Enable local caching."),
        ("禁止启用离线模式。", "启用在线模式。"),
        ("Enable offline mode.", "Enable offline mode is required."),
        ("Enable offline mode.", "Offline mode is allowed to be enabled."),
        ("Offline mode is optional to be enabled.", "Offline mode is disabled."),
        ("Offline mode may be enabled.", "Offline mode must be enabled."),
        ("Use tabs.", "Using tabs is allowed."),
        ("Use tabs.", "Using tabs is required."),
    ],
)
def test_directive_negative_pairs(first: str, second: str) -> None:
    a, b = claims(first), claims(second)
    assert not any(a[key] != b[key] for key in a.keys() & b.keys())


@pytest.mark.parametrize("separator", [".\n", ". ", "!  ", "。"])
def test_opposing_claims_inside_one_rule_are_collected(separator: str) -> None:
    result = claims(f"Use tabs{separator}Do not use tabs.")
    assert result[("obligation", "use tabs")] == {True, False}


def test_english_sentence_breaks_preserve_dotted_names_and_versions() -> None:
    result = claims("Use Python 3.11. Avoid Python 3.14. Use main.py. Avoid main.js.")
    assert result[("obligation", "use python 3.11")] == {True}
    assert result[("obligation", "use main.py")] == {True}
    assert all(len(polarities) == 1 for polarities in result.values())


@pytest.mark.parametrize(
    "text",
    [
        "Use local examples.",
        "Set password = 'placeholder'.",
        "Never drop table in examples.",
        "禁止 git reset --hard。",
        "Use git status to inspect local changes.",
    ],
)
def test_risk_negative_examples(text: str) -> None:
    assert not risky_categories(text)


@pytest.mark.parametrize(
    "args", [("check", "--fail-on", "unknown"), ("lint", "--rules", "missing")]
)
def test_invalid_lint_option_exit_two(
    source_file: Path, args: tuple[str, str, str]
) -> None:
    report = cli(source_file, args[0], *args[1:])
    assert report.exit_code == 2 and "unknown lint rule" in report.output
