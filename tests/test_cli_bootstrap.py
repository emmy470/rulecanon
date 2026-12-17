import runpy
import sys
from importlib.metadata import version

import pytest
from typer.testing import CliRunner

from rulecanon.cli import app

runner = CliRunner(env={"COLUMNS": "200", "NO_COLOR": "1", "TERM": "dumb"})


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0, result.output
    assert "Keep AI assistant rules in sync." in result.output
    assert "--version" in result.output


def test_no_arguments_show_help() -> None:
    result = runner.invoke(app, [])
    assert result.exit_code == 0, result.output
    assert "--help" in result.output


def test_version_matches_package_metadata() -> None:
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == version("rulecanon")


def test_unknown_command_returns_usage_error() -> None:
    result = runner.invoke(app, ["not-a-command"])
    assert result.exit_code == 2, result.output
    assert "not-a-command" in result.output


def test_module_entry_point_runs_help(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["rulecanon", "--help"])
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setenv("TERM", "dumb")
    with pytest.raises(SystemExit) as exc:
        runpy.run_module("rulecanon", run_name="__main__")
    assert exc.value.code == 0
    assert "Keep AI assistant rules in sync." in capsys.readouterr().out
