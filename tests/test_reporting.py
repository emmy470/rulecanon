from pathlib import Path

from typer.testing import CliRunner

from rulecanon.checks import Finding
from rulecanon.cli import app
from rulecanon.report import markdown_report, text_report

runner = CliRunner()


def test_report_preserves_exit_codes_and_redacts_fixture() -> None:
    sample = Path(__file__).resolve().parents[1] / "examples/findings/agents.yaml"
    result = runner.invoke(
        app, ["check", "--source", str(sample), "--format", "markdown"]
    )
    assert result.exit_code == 1, result.output
    assert "**Blocking findings.**" in result.output
    for code in (
        "drift",
        "conflict",
        "scope_conflict",
        "duplicate",
        "dangerous",
        "hidden_char",
        "bloat",
    ):
        assert f"`{code}`" in result.output
    assert "fixture-only-input" not in result.output
    assert "Deliberately stale example" not in result.output


def test_markdown_success_and_error_without_raw_path(source_file: Path) -> None:
    assert runner.invoke(app, ["generate", "--source", str(source_file)]).exit_code == 0
    result = runner.invoke(
        app, ["check", "--source", str(source_file), "--format", "markdown"]
    )
    assert result.exit_code == 0 and "No findings." in result.output
    missing = source_file.with_name("local-only-path.yaml")
    result = runner.invoke(
        app, ["check", "--source", str(missing), "--format", "markdown"]
    )
    assert result.exit_code == 2 and "Configuration or input error" in result.output
    assert "local-only-path.yaml" not in result.output


def test_report_controls_and_markdown_table_characters_are_escaped() -> None:
    item = Finding(
        "drift", "error", "odd|`<name>\x1b\n.yaml", "Generated file is changed."
    )
    content = markdown_report([item], is_blocking=True)
    assert "&#124;&#96;&lt;name&gt;\\u001b\\u000a" in content
    assert "\x1b" not in content and "<name>" not in content
    assert len(text_report([item]).splitlines()) == 1


def test_escaped_unicode_in_source_is_checked_before_generation(
    source_file: Path,
) -> None:
    text = source_file.read_text(encoding="utf-8")
    text = text.replace("body: Keep the instructions clear.", r'body: "Fixture \u202e"')
    source_file.write_text(text, encoding="utf-8")
    result = runner.invoke(
        app, ["lint", "--source", str(source_file), "--rules", "hidden_char"]
    )
    assert result.exit_code == 1 and "U+202E" in result.output
    assert "agents.yaml:" in result.output and "\u202e" not in result.output
