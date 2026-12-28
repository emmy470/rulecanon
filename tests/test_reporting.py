import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rulecanon.checks import ALL_RULES, Finding
from rulecanon.cli import app
from rulecanon.report import json_report, markdown_report, text_report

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
    path = json.loads(json_report([item], ()))["findings"][0]["path"]
    assert path.endswith(r"\u001b\u000a.yaml")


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


def _check_formats(source: Path, expected: int, *args: str) -> dict:
    outputs = {}
    for name in ("text", "markdown", "json"):
        result = runner.invoke(
            app, ["check", "--source", str(source), "--format", name, *args]
        )
        assert result.exit_code == expected, result.output
        outputs[name] = result.output
    report = json.loads(outputs["json"])
    assert report["schema_version"] == 1
    assert report["blocking"] is (expected != 0)
    if expected == 2:
        assert "Configuration or input error" in outputs["markdown"]
        assert "Error:" in outputs["text"]
        assert report["error"] == "invalid_input" and not report["findings"]
    else:
        assert report["error"] is None
        findings = [
            Finding(**{k: v for k, v in entry.items() if k != "blocking"})
            for entry in report["findings"]
        ]
        assert outputs["text"] == text_report(findings) + "\n"
        markdown = markdown_report(findings, is_blocking=report["blocking"])
        assert outputs["markdown"] == markdown + "\n"
    return report


def test_json_snapshot_all_findings_and_redaction() -> None:
    root = Path(__file__).resolve().parents[1]
    demo = root / "examples/findings"
    source = demo / "agents.yaml"
    report = _check_formats(source, 1)
    snapshot = (demo / "report.json").read_text(encoding="utf-8")
    assert json.dumps(report, indent=2) + "\n" == snapshot
    schema = json.loads(
        (root / "schemas/check-v1.schema.json").read_text(encoding="utf-8")
    )
    assert report.keys() == set(schema["required"])
    finding_schema = schema["properties"]["findings"]["items"]
    assert set(finding_schema["properties"]["rule"]["enum"]) == set(ALL_RULES)
    assert all(f.keys() == set(finding_schema["required"]) for f in report["findings"])
    assert report["counts"] == {"total": 9, "error": 4, "warn": 5, "blocking": 4}
    assert all(f["blocking"] == (f["severity"] == "error") for f in report["findings"])
    for private in (
        "fixture-only-input",
        "Deliberately stale example",
        "Always run unit tests.",
        "--- a/",
        "+++ b/",
        str(root),
    ):
        assert private not in snapshot


def test_json_success_and_read_only_drift(source_file: Path) -> None:
    assert runner.invoke(app, ["generate", "--source", str(source_file)]).exit_code == 0
    empty = _check_formats(source_file, 0)
    assert empty == {
        "schema_version": 1,
        "blocking": False,
        "counts": {"total": 0, "error": 0, "warn": 0, "blocking": 0},
        "findings": [],
        "error": None,
    }
    manual = source_file.with_name("AGENTS.md")
    manual.write_text("Private local edits.\n", encoding="utf-8")
    before = manual.read_bytes()
    drift = _check_formats(source_file, 1)
    assert drift["findings"] == [
        {
            "rule": "drift",
            "severity": "error",
            "path": "AGENTS.md",
            "line": None,
            "message": "Generated file is changed.",
            "blocking": True,
        }
    ]
    assert manual.read_bytes() == before


def test_json_severity_and_blocking_use_config_and_cli(source_file: Path) -> None:
    source_file.write_text(
        """version: 1
project: {name: policy-demo}
targets: [agents]
rules:
  - {id: first, title: A, scope: src/**, body: Use tabs.}
  - {id: second, title: B, scope: src/api/**, body: Do not use tabs.}
""",
        encoding="utf-8",
    )
    assert runner.invoke(app, ["generate", "--source", str(source_file)]).exit_code == 0
    warnings = _check_formats(source_file, 0)
    assert warnings["counts"] == {"total": 1, "error": 0, "warn": 1, "blocking": 0}
    finding = warnings["findings"][0]
    assert finding["rule"] == "scope_conflict" and finding["blocking"] is False
    strict = _check_formats(source_file, 1, "--fail-on", "conflict")
    assert strict["findings"] == [finding | {"blocking": True}]
    assert strict["counts"]["blocking"] == 1
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("lint:\n  fail_on: [scope_conflict]\n")
    assert _check_formats(source_file, 1, "--fail-on", "duplicate") == strict
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("  severity: {scope_conflict: error}\n")
    assert _check_formats(source_file, 1)["counts"]["error"] == 1


@pytest.mark.parametrize(
    "value",
    [
        "[",
        "2026-13-32",
        "!!bool invalid",
        "!!timestamp x",
        '!!int ""',
        r'"\uD800"',
        r'"\U00110000"',
    ],
)
def test_json_input_error_snapshot(source_file: Path, value: str) -> None:
    invalid = source_file.with_name("local-only.yaml")
    invalid.write_text(
        "version: 1\nproject: {name: demo}\nrules:\n"
        f"  - id: item\n    title: Private\n    body: {value}\n",
        encoding="utf-8",
    )
    assert _check_formats(invalid, 2) == {
        "schema_version": 1,
        "blocking": True,
        "counts": {"total": 0, "error": 0, "warn": 0, "blocking": 0},
        "findings": [],
        "error": "invalid_input",
    }
    assert runner.invoke(app, ["generate", "--source", str(invalid)]).exit_code == 2
    assert not invalid.with_name("AGENTS.md").exists()


def test_json_errors_omit_paths_values_and_unknown_rules(source_file: Path) -> None:
    missing = source_file.with_name("local-only.yaml")
    expected = _check_formats(missing, 2)
    assert _check_formats(source_file, 2, "--fail-on", "private-option") == expected
    assert _check_formats(source_file, 2, "--out-dir", str(source_file)) == expected
    assert "local-only" not in json.dumps(expected)
