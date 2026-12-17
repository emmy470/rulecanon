"""Exercise release history against real Git objects and worktree files."""

import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rulecanon.cli import app

runner = CliRunner()

BASE = """version: 1
project: {name: history-fixture}
targets: [agents]
rules:
  - id: common
    title: Check styles
    body: Base-only fixture sentence.
  - id: retired
    title: Old standards
    body: Removed fixture sentence.
overrides:
  agents: {common: Base override fixture.}
"""
UPDATED = """version: 1
project: {name: history-fixture, description: Updated fixture project.}
defaults: {language: Chinese}
targets: [agents, copilot]
lint: {fail_on: [conflict]}
rules:
  - id: introduced
    title: New standards
    body: Added fixture sentence.
  - id: common
    title: Review styles
    body: Current-only fixture sentence.
    priority: 40
    scope: src/**
    applies_to: [agents]
overrides:
  agents: {common: Current override fixture.}
  copilot: {common: New override fixture.}
"""
REFORMATTED = """# Rearrange mapping keys, not their values.
version: 1
targets:
  - agents
overrides: {agents: {common: Base override fixture.}}
rules:
  - body: Removed fixture sentence.
    id: retired
    title: Old standards
  - priority: 100
    title: Check styles
    body: Base-only fixture sentence.
    id: common
project:
  name: history-fixture
"""


def git(repo: Path, *args: str, data: bytes | None = None) -> str:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "core.autocrlf=false",
            "-c",
            "user.name=Rulecanon Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgSign=false",
            *args,
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=15,
    )
    return result.stdout.decode("utf-8").strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    if not shutil.which("git"):
        pytest.skip("Git is required for integration tests")
    path = tmp_path / "规则 repository"
    path.mkdir()
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "isolated.gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    git(path, "init", "-q", "--template=")
    (path / "agents.yaml").write_bytes(BASE.encode())
    git(path, "add", "--", "agents.yaml")
    git(path, "commit", "-qm", "Starting rules")
    monkeypatch.chdir(path)
    return path


def test_history_reports_rule_and_config_changes_without_writing(repo: Path) -> None:
    git(repo, "tag", "-am", "Fixture comparison point", "fixture-base")
    source = repo / "agents.yaml"
    source.write_bytes(UPDATED.encode())
    branch = git(repo, "symbolic-ref", "HEAD")
    commit = git(repo, "rev-parse", "HEAD")
    index = repo / ".git/index"
    files = {index: index.read_bytes(), source: source.read_bytes()}
    times = {path: path.stat().st_mtime_ns for path in files}
    first = runner.invoke(app, ["history", "--base", "fixture-base"])
    second = runner.invoke(app, ["history", "--base", commit])
    assert first.exit_code == second.exit_code == 0, first.output
    assert first.stdout == second.stdout
    assert first.stdout.splitlines() == [
        f"Base: {commit}",
        "Modified rule: common (title, body, priority, scope, applies_to)",
        "Added rule: introduced",
        "Removed rule: retired",
        "Modified config: project",
        "Modified config: defaults",
        "Modified config: targets",
        "Modified config: lint",
        "Modified override: agents.common",
        "Added override: copilot.common",
    ]
    assert not first.stderr and "fixture sentence" not in first.stdout
    assert set(repo.iterdir()) == {repo / ".git", source}
    assert all(
        p.read_bytes() == data and p.stat().st_mtime_ns == times[p]
        for p, data in files.items()
    )
    assert git(repo, "symbolic-ref", "HEAD") == branch
    assert git(repo, "rev-parse", "HEAD") == commit


def test_history_ignores_yaml_layout_crlf_and_rule_list_order(repo: Path) -> None:
    (repo / "agents.yaml").write_bytes(REFORMATTED.replace("\n", "\r\n").encode())
    result = runner.invoke(app, ["history", "--base", "HEAD"])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines()[-1] == "No rule source changes."


def test_history_uses_nested_source_and_git_parent(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = repo / "项目 directory/团队规则.yaml"
    source.parent.mkdir()
    source.write_bytes(BASE.encode())
    git(repo, "add", "--", source.relative_to(repo).as_posix())
    git(repo, "commit", "-qm", "Add nested rules")
    git(repo, "commit", "-qm", "Next commit", "--allow-empty")
    source.write_bytes(BASE.split("overrides:\n", 1)[0].encode())
    monkeypatch.chdir(source.parent)
    result = runner.invoke(app, ["history", "--base", "HEAD^", "--source", source.name])
    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [
        f"Base: {git(repo, 'rev-parse', 'HEAD^')}",
        "Removed override: agents.common",
    ]


@pytest.mark.parametrize("base", ["missing-reference", "--version", "HEAD:agents.yaml"])
def test_history_rejects_noncommit_bases(repo: Path, base: str) -> None:
    result = runner.invoke(app, ["history", f"--base={base}"])
    assert result.exit_code == 2, result.output
    assert "--base" in result.stderr and "local Git commit" in result.stderr
    assert not result.stdout


def test_history_reports_missing_path_at_base(repo: Path) -> None:
    (repo / "new.yaml").write_bytes(BASE.encode())
    result = runner.invoke(app, ["history", "--base", "HEAD", "--source", "new.yaml"])
    assert result.exit_code == 2, result.output
    assert "new.yaml" in result.stderr and "at base" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    "contents, error", [(b"\xff\xfe", "UTF-8"), (b"version: [", "invalid YAML")]
)
def test_history_rejects_invalid_historical_source(
    repo: Path, contents: bytes, error: str
) -> None:
    source = repo / "agents.yaml"
    source.write_bytes(contents)
    git(repo, "add", "agents.yaml")
    git(repo, "commit", "-qm", "Store invalid fixture source")
    source.write_bytes(BASE.encode())
    result = runner.invoke(app, ["history", "--base", "HEAD"])
    assert result.exit_code == 2, result.output
    assert (
        "agents.yaml" in result.stderr
        and "base" in result.stderr
        and error in result.stderr
    )
    assert not result.stdout


def test_history_reports_missing_current_source(repo: Path) -> None:
    (repo / "agents.yaml").unlink()
    result = runner.invoke(app, ["history", "--base", "HEAD"])
    assert result.exit_code == 2, result.output
    assert (
        "agents.yaml" in result.stderr and "read a UTF-8 rule source" in result.stderr
    )
    assert not (repo / "agents.yaml").exists()


def test_history_requires_a_git_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not shutil.which("git"):
        pytest.skip("Git is required for integration tests")
    source = tmp_path / "agents.yaml"
    source.write_bytes(BASE.encode())
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    result = runner.invoke(app, ["history", "--base", "HEAD", "--source", str(source)])
    assert result.exit_code == 2, result.output
    assert "Git worktree" in result.stderr


def test_history_indicates_when_git_is_not_available(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(repo / "empty-path"))
    result = runner.invoke(app, ["history", "--base", "HEAD"])
    assert result.exit_code == 2, result.output
    assert "Git executable" in result.stderr


def test_history_does_not_fetch_missing_promisor_blob(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = "e" * len(git(repo, "rev-parse", "HEAD"))
    tree = git(
        repo,
        "mktree",
        "--missing",
        data=f"100644 blob {missing}\tagents.yaml\n".encode(),
    )
    commit = git(repo, "commit-tree", tree, "-m", "Fixture with a missing blob")
    git(repo, "config", "remote.origin.promisor", "true")
    git(repo, "config", "remote.origin.url", (repo / "unavailable-origin").as_uri())
    trace = repo / "git-invocations.json"
    monkeypatch.setenv("GIT_TRACE2_EVENT", str(trace))
    result = runner.invoke(app, ["history", "--base", commit])
    assert result.exit_code == 2, result.output
    assert "agents.yaml" in result.stderr and "at base" in result.stderr
    assert trace.exists() and '"child_start"' not in trace.read_text(encoding="utf-8")
