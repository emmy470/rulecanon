from pathlib import Path

import pytest

from rulecanon.config import ConfigError, load_source


def test_minimal_configuration(source_file: Path) -> None:
    source = load_source(source_file)
    assert source.config.version == 1
    assert source.config.project.description == "合成项目"
    assert source.config.targets == ["agents", "claude"]
    assert source.config.rules[0].applies_to == ["*"]
    assert source.config.rules[0].scope == "**/*"


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("version: 1", "version: 2", r"version:"),
        ("version: 1", "version: true", r"version:"),
        ("priority: 10", "priority: '10'", r"rules\.0\.priority:"),
        ("id: later", "id: earlier", r"rules\.1\.id: duplicate rule id"),
        ("title: Earlier rule", "title: ''", r"rules\.0\.title:"),
        (
            "body: Keep the instructions clear.",
            "body: '   '",
            r"rules\.0\.body:",
        ),
        ("  - id: earlier", "  - id: '../escape'", r"rules\.0\.id:"),
        ("    priority: 10", "    scope: '../*'", r"rules\.0\.scope:"),
        ("    priority: 10", "    scope: /absolute/*", r"rules\.0\.scope:"),
        ("    priority: 10", "    applies_to: ['*', claude]", r"rules\.0\.applies_to:"),
        ("version: 1", "version: 1\ntargets: [agents, agents]", r"targets:"),
        ("  name: example", "  1: example", r"expected a text key"),
        (
            "  name: example",
            "  name: example\n  name: duplicate",
            r"duplicate YAML key",
        ),
        ("  name: example", "  name: [example", r"invalid YAML"),
        ("  name: example", "  name: !unsupported example", r"invalid YAML"),
        ("name: example", "name: *unresolved", r"YAML aliases are not supported"),
        (
            "name: example",
            "name: example\n  unknown_field: x",
            r"project\.unknown_field:",
        ),
    ],
)
def test_diagnostics(source_file: Path, old: str, new: str, error: str) -> None:
    source_file.write_text(
        source_file.read_text(encoding="utf-8").replace(old, new), encoding="utf-8"
    )
    with pytest.raises(ConfigError, match=error):
        load_source(source_file)


def test_unknown_override_rule_is_rejected(source_file: Path) -> None:
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write("overrides:\n  claude:\n    nonexistent: extra text\n")
    with pytest.raises(
        ConfigError, match=r"overrides\.claude\.nonexistent: unknown rule id"
    ):
        load_source(source_file)


@pytest.mark.parametrize(
    ("override", "error"),
    [
        ("    earlier: '   '\n", r"override body must contain text"),
        (
            "    earlier:\n      description: Scoped override\n",
            r"only Cursor supports mapping overrides",
        ),
    ],
)
def test_invalid_non_cursor_overrides(
    source_file: Path, override: str, error: str
) -> None:
    with source_file.open("a", encoding="utf-8") as stream:
        stream.write(f"overrides:\n  claude:\n{override}")
    with pytest.raises(ConfigError, match=error):
        load_source(source_file)


def test_empty_yaml_document_is_rejected(source_file: Path) -> None:
    source_file.write_text("# comment only\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"document:"):
        load_source(source_file)


def test_non_utf8_source_has_clear_diagnostic(source_file: Path) -> None:
    source_file.write_bytes(bytes([255]))
    with pytest.raises(ConfigError, match="could not read a UTF-8 rule source"):
        load_source(source_file)
