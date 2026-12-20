import codecs
import os
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from rulecanon.cli import app
from rulecanon.config import load_source
from rulecanon.targets import TARGETS

runner = CliRunner()

ALL_TARGETS = list(TARGETS)
TARGET_INPUTS: dict[str, list[str]] = {
    "agents": ["AGENTS.md"],
    "claude": ["CLAUDE.md"],
    "cursor": [
        ".cursor/rules/rulecanon-project.mdc",
        ".cursor/rules/rulecanon-rule-alpha.mdc",
        ".cursor/rules/rulecanon-rule-beta.mdc",
    ],
    "copilot": [".github/copilot-instructions.md"],
    "cline": [".clinerules/rulecanon.md"],
    "roo": [".roo/rules/rulecanon.md"],
    "continue": [".continue/rules/rulecanon.md"],
    "amazonq": [".amazonq/rules/rulecanon.md"],
    "gemini": ["GEMINI.md"],
    "windsurf": [".windsurf/rules/rulecanon.md"],
    "aider": [".aider.conf.yml"],
    "agents-yaml": ["AGENTS.generated.yaml"],
}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _write_bytes(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _snapshot(paths: list[Path]) -> dict[Path, tuple[bytes, int]]:
    return {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in paths}


def _import(
    source: Path,
    *paths: Path,
) -> object:
    return runner.invoke(
        app,
        ["import", *map(str, paths), "--source", str(source), "--write"],
    )


def _all_targets_source(root: Path) -> Path:
    return _write(
        root / "agents.yaml",
        """version: 1
project:
  name: all-targets
targets:
  - agents
  - claude
  - cursor
  - copilot
  - cline
  - roo
  - continue
  - amazonq
  - gemini
  - windsurf
  - aider
  - agents-yaml
rules:
  - id: alpha
    title: Alpha
    priority: 10
    body: Keep alpha.
  - id: beta
    title: Beta
    priority: 20
    body: Keep beta.
""",
    )


def test_all_targets_generate_and_import_round_trip(tmp_path: Path) -> None:
    original_source = _all_targets_source(tmp_path)
    generated = tmp_path / "generated"
    result = runner.invoke(
        app,
        ["generate", "--source", str(original_source), "--out-dir", str(generated)],
    )
    assert result.exit_code == 0, result.output
    assert (
        runner.invoke(
            app,
            [
                "generate",
                "--source",
                str(original_source),
                "--out-dir",
                str(generated),
                "--check",
            ],
        ).exit_code
        == 0
    )

    original_config = load_source(original_source).config
    for target in ALL_TARGETS:
        source = tmp_path / f"import-{target}.yaml"
        inputs = [generated / relative for relative in TARGET_INPUTS[target]]
        before = _snapshot(inputs)
        imported = _import(source, *inputs)
        assert imported.exit_code == 0, imported.output
        assert _snapshot(inputs) == before
        config = load_source(source).config
        if target == "agents-yaml":
            assert config == original_config
        else:
            assert config.targets == [target]
            assert [(rule.title, rule.body) for rule in config.rules] == [
                ("Alpha", "Keep alpha."),
                ("Beta", "Keep beta."),
            ]
        round_trip = tmp_path / f"round-trip-{target}"
        flags = [
            "--source",
            str(source),
            "--out-dir",
            str(round_trip),
        ]
        generated_again = runner.invoke(app, ["generate", *flags])
        assert generated_again.exit_code == 0, generated_again.output
        checked = runner.invoke(app, ["generate", "--check", *flags])
        assert checked.exit_code == 0, checked.output
        if target == "agents-yaml":
            continue
        if target == "cursor":
            alpha = round_trip / ".cursor/rules/rulecanon-rule-alpha.mdc"
            beta = round_trip / ".cursor/rules/rulecanon-rule-beta.mdc"
            assert "Keep alpha." in alpha.read_text(encoding="utf-8")
            assert "Keep beta." in beta.read_text(encoding="utf-8")
        elif target == "aider":
            text = (round_trip / "RULECANON.CONVENTIONS.md").read_text(encoding="utf-8")
            assert text.index("Keep alpha.") < text.index("Keep beta.")
        else:
            text = (round_trip / TARGET_INPUTS[target][0]).read_text(encoding="utf-8")
            assert text.index("Keep alpha.") < text.index("Keep beta.")


def test_default_discovery_still_only_reads_agents_and_claude(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    gemini = _write(Path("GEMINI.md"), "## Rules\n\n- Keep Gemini rules.\n")
    before = _snapshot([gemini])
    default = runner.invoke(app, ["import"])
    assert default.exit_code == 2
    assert "AGENTS.md or CLAUDE.md" in default.stderr
    assert not Path("agents.yaml").exists()

    explicit = runner.invoke(app, ["import", str(gemini), "--write"])
    assert explicit.exit_code == 0, explicit.output
    config = load_source(Path("agents.yaml")).config
    assert config.targets == ["gemini"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Rules", "- Keep Gemini rules.")
    ]
    assert _snapshot([gemini]) == before


def test_gemini_explicit_import_and_round_trip(tmp_path: Path) -> None:
    project = tmp_path / "gemini project"
    original = _write(
        project / "GEMINI.md",
        codecs.BOM_UTF8.decode("utf-8")
        + "# Gemini\r\n\r\n## Checks\r\n\r\n- Run checks.\r\n",
    )
    source = project / "agents.yaml"
    before = _snapshot([original])
    imported = _import(source, original)
    assert imported.exit_code == 0, imported.output
    config = load_source(source).config
    assert config.project.name == "gemini project"
    assert config.targets == ["gemini"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("GEMINI.md", "# Gemini"),
        ("Checks", "- Run checks."),
    ]
    view = project / "review"
    flags = ["--source", str(source), "--out-dir", str(view)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    assert runner.invoke(app, ["check", *flags]).exit_code == 0
    assert "- Run checks." in (view / "GEMINI.md").read_text(encoding="utf-8")
    assert _snapshot([original]) == before


def test_windsurf_native_and_legacy_import(tmp_path: Path) -> None:
    project = tmp_path / "windsurf-project"
    original = _write(
        project / ".windsurf/rules/rulecanon.md",
        "---\ntrigger: always_on\n---\n\n## Checks\n\n- Run checks.\n",
    )
    source = project / "agents.yaml"
    imported = _import(source, original)
    assert imported.exit_code == 0, imported.output
    config = load_source(source).config
    assert config.targets == ["windsurf"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Checks", "- Run checks.")
    ]
    assert "trigger: always_on" not in source.read_text(encoding="utf-8")

    legacy_project = tmp_path / "legacy-windsurf"
    legacy = _write(
        legacy_project / ".windsurfrules",
        "## Legacy\n\n- Keep legacy rules.\n",
    )
    legacy_source = legacy_project / "agents.yaml"
    imported_legacy = _import(legacy_source, legacy)
    assert imported_legacy.exit_code == 0, imported_legacy.output
    legacy_config = load_source(legacy_source).config
    assert legacy_config.targets == ["windsurf"]
    assert [(rule.title, rule.body) for rule in legacy_config.rules] == [
        ("Legacy", "- Keep legacy rules.")
    ]
    view = legacy_project / "review"
    flags = ["--source", str(legacy_source), "--out-dir", str(view)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    generated = view / ".windsurf/rules/rulecanon.md"
    assert "Keep legacy rules." in generated.read_text(encoding="utf-8")
    assert runner.invoke(app, ["check", *flags]).exit_code == 0


def test_windsurfrules_horizontal_rule_is_not_frontmatter(tmp_path: Path) -> None:
    project = tmp_path / "windsurf-legacy"
    original = _write(
        project / ".windsurfrules",
        "---\n\n## Rules\n\n- Keep this.\n",
    )
    source = project / "agents.yaml"
    imported = _import(source, original)
    assert imported.exit_code == 0, imported.output
    config = load_source(source).config
    assert config.targets == ["windsurf"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        (".windsurfrules", "---"),
        ("Rules", "- Keep this."),
    ]


def test_aider_config_import_round_trip(tmp_path: Path) -> None:
    project = tmp_path / "aider-project"
    config_path = _write(
        project / ".aider.conf.yml",
        "# Generated by rulecanon. Edit the rule source instead.\n"
        "read:\n- RULECANON.CONVENTIONS.md\n",
    )
    conventions = _write(
        project / "RULECANON.CONVENTIONS.md",
        "<!-- Generated by rulecanon. Edit the rule source instead. -->\n\n"
        "# aider-project\n\n"
        "## Checks\n\n- Run checks.\n",
    )
    source = project / "agents.yaml"
    before = _snapshot([config_path, conventions])
    imported = _import(source, config_path)
    assert imported.exit_code == 0, imported.output
    config = load_source(source).config
    assert config.targets == ["aider"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Checks", "- Run checks.")
    ]
    view = project / "review"
    flags = ["--source", str(source), "--out-dir", str(view)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    assert runner.invoke(app, ["check", *flags]).exit_code == 0
    generated_config = yaml.safe_load(
        (view / ".aider.conf.yml").read_text(encoding="utf-8")
    )
    assert generated_config == {"read": ["RULECANON.CONVENTIONS.md"]}
    assert "Run checks." in (view / "RULECANON.CONVENTIONS.md").read_text(
        encoding="utf-8"
    )
    assert _snapshot([config_path, conventions]) == before


def test_aider_config_string_list_and_deduplication(tmp_path: Path) -> None:
    project = tmp_path / "aider-lists"
    _write(project / "STYLE.md", "## Style\n\n- Keep style.\n")
    _write(
        project / "RULES.md",
        "---\ntitle: ignored\n---\n\n## Rules\n\n- Keep rules.\n",
    )
    config_path = _write(
        project / ".aider.conf.yml",
        "read:\n  - STYLE.md\n  - RULES.md\n  - STYLE.md\n",
    )
    source = project / "agents.yaml"
    imported = _import(source, config_path)
    assert imported.exit_code == 0, imported.output
    config = load_source(source).config
    assert config.targets == ["aider"]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Style", "- Keep style."),
        ("Rules", "- Keep rules."),
    ]

    scalar_project = tmp_path / "aider-scalar"
    _write(scalar_project / "CONVENTIONS.md", "## Scalar\n\n- Keep scalar.\n")
    scalar_config = _write(scalar_project / ".aider.conf.yml", "read: CONVENTIONS.md\n")
    scalar_source = scalar_project / "agents.yaml"
    scalar = _import(scalar_source, scalar_config)
    assert scalar.exit_code == 0, scalar.output
    assert [
        (rule.title, rule.body) for rule in load_source(scalar_source).config.rules
    ] == [("Scalar", "- Keep scalar.")]


@pytest.mark.parametrize(
    ("config_text", "expected"),
    [
        ("read: [\n", "invalid YAML"),
        ("- CONVENTIONS.md\n", "expected a YAML mapping"),
        ("model: gpt-4\n", "read must be a path or list of paths"),
        ("read: 42\n", "read must be a path or list of paths"),
        (
            "read: [CONVENTIONS.md, 42]\n",
            "read must be a path or list of paths",
        ),
        ("read: []\n", "read must contain at least one Markdown file"),
        ('read: ""\n', "read must reference local Markdown files"),
        ('read: "  "\n', "read must reference local Markdown files"),
        ('read: "*.md"\n', "read must reference local Markdown files"),
        ('read: "~/CONVENTIONS.md"\n', "read must reference local Markdown files"),
        (
            'read: "../outside.md"\n',
            "read path must stay inside the project directory",
        ),
        ('read: "rules.txt"\n', "not a Markdown file"),
        ('read: "missing.md"\n', "expected an existing Markdown file"),
        ('read: "empty.md"\n', "Markdown file is empty"),
        ('read: "frontmatter.md"\n', "no Markdown rules found in read entries"),
    ],
)
def test_aider_config_rejects_invalid_read_entries(
    tmp_path: Path, config_text: str, expected: str
) -> None:
    project = tmp_path / "aider-invalid"
    _write(project / "CONVENTIONS.md", "## Rules\n\n- Keep rules.\n")
    _write(project / "rules.txt", "Not Markdown.\n")
    _write(project / "empty.md", "")
    _write(project / "frontmatter.md", "---\ntitle: Empty\n---\n")
    config_path = _write(project / ".aider.conf.yml", config_text)
    before = _snapshot([config_path])
    result = _import(project / "agents.yaml", config_path)
    assert result.exit_code == 2
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()
    assert _snapshot([config_path]) == before


@pytest.mark.parametrize("kind", ["absolute", "nul", "symlink", "non-utf8"])
def test_aider_config_rejects_unsafe_paths(tmp_path: Path, kind: str) -> None:
    project = tmp_path / f"aider-{kind}"
    project.mkdir()
    outside = _write(tmp_path / f"outside-{kind}.md", "## Outside\n\n- Nope.\n")
    if kind == "absolute":
        payload = yaml.safe_dump({"read": str(outside)})
        expected = "read must reference local Markdown files"
    elif kind == "nul":
        payload = yaml.safe_dump({"read": "bad\x00.md"})
        expected = "read must reference local Markdown files"
    elif kind == "symlink":
        link = project / "linked.md"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            pytest.skip(f"symlinks unavailable: {exc}")
        payload = "read: linked.md\n"
        expected = "read path must stay inside the project directory"
    else:
        _write_bytes(project / "bad.md", b"\xfflocal bytes")
        payload = "read: bad.md\n"
        expected = "could not read UTF-8 Markdown"
    config_path = _write(project / ".aider.conf.yml", payload)
    result = _import(project / "agents.yaml", config_path)
    assert result.exit_code == 2
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (b"\xffnot yaml", "could not read UTF-8 YAML"),
    ],
)
def test_aider_config_rejects_non_utf8(
    tmp_path: Path, raw: bytes, expected: str
) -> None:
    project = tmp_path / "aider-bytes"
    config_path = _write_bytes(project / ".aider.conf.yml", raw)
    result = _import(project / "agents.yaml", config_path)
    assert result.exit_code == 2
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()


def test_aider_config_must_be_an_existing_file(tmp_path: Path) -> None:
    project = tmp_path / "aider-missing"
    project.mkdir()
    config_path = project / ".aider.conf.yml"
    result = _import(project / "agents.yaml", config_path)
    assert result.exit_code == 2
    assert "expected an existing YAML file" in result.stderr
    assert not (project / "agents.yaml").exists()


def test_cursor_multi_file_import_preserves_ids_scopes_and_overrides(
    tmp_path: Path,
) -> None:
    project = tmp_path / "cursor-project"
    source = _write(
        project / "agents.yaml",
        """version: 1
project:
  name: cursor-project
targets: [cursor]
rules:
  - id: alpha
    title: Alpha
    scope: src/**
    priority: 10
    body: Keep alpha.
  - id: beta
    title: Beta
    priority: 20
    body: Keep beta.
overrides:
  cursor:
    alpha:
      description: Custom alpha
      alwaysApply: true
    beta:
      alwaysApply: false
""",
    )
    generated = project / "generated"
    flags = ["--source", str(source), "--out-dir", str(generated)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    alpha_path = generated / ".cursor/rules/rulecanon-rule-alpha.mdc"
    beta_path = generated / ".cursor/rules/rulecanon-rule-beta.mdc"
    alpha_frontmatter = yaml.safe_load(
        alpha_path.read_text(encoding="utf-8").split("---\n", 2)[1]
    )
    assert alpha_frontmatter == {
        "description": "Custom alpha",
        "globs": "src/**",
        "alwaysApply": True,
    }
    beta_frontmatter = yaml.safe_load(
        beta_path.read_text(encoding="utf-8").split("---\n", 2)[1]
    )
    assert beta_frontmatter == {
        "description": "Beta",
        "alwaysApply": False,
    }

    inputs = [
        generated / ".cursor/rules/rulecanon-project.mdc",
        alpha_path,
        beta_path,
    ]
    before = _snapshot(inputs)
    imported_source = project / "imported.yaml"
    imported = _import(imported_source, *inputs)
    assert imported.exit_code == 0, imported.output
    config = load_source(imported_source).config
    assert config.targets == ["cursor"]
    assert [(rule.id, rule.title, rule.body, rule.scope) for rule in config.rules] == [
        ("alpha", "Alpha", "Keep alpha.", "src/**"),
        ("beta", "Beta", "Keep beta.", "**/*"),
    ]
    overrides = config.overrides["cursor"]
    assert overrides["alpha"].description == "Custom alpha"  # type: ignore[union-attr]
    assert overrides["alpha"].always_apply is True  # type: ignore[union-attr]
    assert overrides["beta"].always_apply is False  # type: ignore[union-attr]

    round_trip = project / "round-trip"
    round_flags = [
        "--source",
        str(imported_source),
        "--out-dir",
        str(round_trip),
    ]
    assert runner.invoke(app, ["generate", *round_flags]).exit_code == 0
    assert runner.invoke(app, ["check", *round_flags]).exit_code == 0
    assert (
        round_trip / ".cursor/rules/rulecanon-rule-alpha.mdc"
    ).read_bytes() == alpha_path.read_bytes()
    assert (
        round_trip / ".cursor/rules/rulecanon-rule-beta.mdc"
    ).read_bytes() == beta_path.read_bytes()
    assert _snapshot(inputs) == before


def test_cursor_project_file_is_ignored_only_when_managed(tmp_path: Path) -> None:
    project = tmp_path / "cursor-project"
    rules = project / ".cursor/rules"
    managed = _write(
        rules / "rulecanon-project.mdc",
        "---\nalwaysApply: true\n---\n"
        "<!-- Generated by rulecanon. Edit the rule source instead. -->\n\n"
        "# cursor-project\n",
    )
    result = _import(project / "agents.yaml", managed)
    assert result.exit_code == 2
    assert "no importable rules found" in result.stderr
    assert not (project / "agents.yaml").exists()

    manual = _write(
        rules / "rulecanon-project.mdc",
        "---\ndescription: Hand-written project rule\n---\n\n"
        "# Project\n\n- Keep manual rules.\n",
    )
    imported = _import(project / "agents.yaml", manual)
    assert imported.exit_code == 0, imported.output
    config = load_source(project / "agents.yaml").config
    assert config.targets == ["cursor"]
    assert [(rule.id, rule.title, rule.body) for rule in config.rules] == [
        ("cursor-001", "Project", "- Keep manual rules.")
    ]


def test_cursor_defaults_and_generated_ids(tmp_path: Path) -> None:
    project = tmp_path / "cursor-defaults"
    rules = project / ".cursor/rules"
    empty_globs = _write(
        rules / "empty-globs.mdc",
        '---\ndescription: ""\nglobs: ""\n---\n\n- Keep defaults.\n',
    )
    no_title = _write(
        rules / "rulecanon-rule-!.mdc",
        "---\ndescription: Description title\n---\n\n- Keep fallback.\n",
    )
    imported = _import(project / "agents.yaml", empty_globs, no_title)
    assert imported.exit_code == 0, imported.output
    config = load_source(project / "agents.yaml").config
    assert config.targets == ["cursor"]
    assert [(rule.id, rule.title, rule.scope) for rule in config.rules] == [
        ("cursor-001", "empty-globs", "**/*"),
        ("cursor-002", "Description title", "**/*"),
    ]
    assert "overrides" not in load_source(project / "agents.yaml").config.model_dump(
        exclude_defaults=True
    )


def test_cursor_managed_rule_without_title_uses_description(tmp_path: Path) -> None:
    project = tmp_path / "cursor-managed"
    rule = _write(
        project / ".cursor/rules/rulecanon-rule-custom.mdc",
        "---\ndescription: Custom description\n---\n\n- Keep custom.\n",
    )
    imported = _import(project / "agents.yaml", rule)
    assert imported.exit_code == 0, imported.output
    config = load_source(project / "agents.yaml").config
    assert [(rule.id, rule.title) for rule in config.rules] == [
        ("custom", "Custom description")
    ]


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("---\ntitle: Missing close\nBody\n", "unterminated YAML frontmatter"),
        ("---\n: bad\n---\nBody\n", "invalid YAML frontmatter"),
        ("---\n- item\n---\nBody\n", "frontmatter must be a YAML mapping"),
        ("---\n1: value\n---\nBody\n", "frontmatter keys must be text"),
        (
            "---\ndescription: [a]\n---\nBody\n",
            "frontmatter description must be text",
        ),
        ("---\nglobs: [a]\n---\nBody\n", "frontmatter globs must be text"),
        (
            '---\nalwaysApply: "yes"\n---\nBody\n',
            "frontmatter alwaysApply must be a boolean",
        ),
        ("---\ndescription: Empty\n---\n# Title\n", "rule contains no text"),
        (
            '---\nglobs: "../outside/**"\n---\n# Title\n\nBody\n',
            "scope must stay within the repository",
        ),
        (
            '---\ndescription: "first\\nsecond"\n---\n# Title\n\nBody\n',
            "description",
        ),
    ],
)
def test_cursor_rejects_invalid_rules(
    tmp_path: Path, content: str, expected: str
) -> None:
    project = tmp_path / "cursor-invalid"
    rule = _write(project / ".cursor/rules/rule.mdc", content)
    result = _import(project / "agents.yaml", rule)
    assert result.exit_code == 2
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()


def test_cursor_rejects_duplicate_inputs_and_wrong_paths(tmp_path: Path) -> None:
    project = tmp_path / "cursor-paths"
    rule = _write(
        project / ".cursor/rules/rule.mdc",
        "## Rule\n\n- Keep rule.\n",
    )
    duplicate = _import(project / "agents.yaml", rule, rule)
    assert duplicate.exit_code == 2
    assert "duplicate input file" in duplicate.stderr

    for wrong in (
        project / "foo/bar/baz.mdc",
        project / ".cursor/rules/nested/rule.mdc",
    ):
        _write(wrong, "## Rule\n\n- Keep rule.\n")
        result = _import(project / "agents.yaml", wrong)
        assert result.exit_code == 2
        assert "import supports only" in result.stderr
    assert not (project / "agents.yaml").exists()


def test_cursor_rules_directory_cannot_redirect_to_another_project(
    tmp_path: Path,
) -> None:
    project = tmp_path / "cursor-link"
    project.mkdir()
    other = tmp_path / "other" / ".cursor" / "rules"
    other.mkdir(parents=True)
    _write(other / "rule.mdc", "## Rule\n\n- Keep rule.\n")
    try:
        (project / ".cursor").symlink_to(other.parent, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    result = _import(project / "agents.yaml", project / ".cursor/rules/rule.mdc")
    assert result.exit_code == 2
    assert ".cursor must be inside its project directory" in result.stderr
    assert not (project / "agents.yaml").exists()


def test_cursor_duplicate_rule_ids_are_rejected(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("case-insensitive file system cannot hold both fixture names")
    project = tmp_path / "cursor-duplicate"
    rules = project / ".cursor/rules"
    first = _write(rules / "rulecanon-rule-dup.mdc", "## One\n\n- Keep one.\n")
    second = _write(rules / "rulecanon-rule-DUP.mdc", "## Two\n\n- Keep two.\n")
    assert not first.samefile(second)
    result = _import(project / "agents.yaml", first, second)
    assert result.exit_code == 2
    assert "duplicate Cursor rule id" in result.stderr
    assert not (project / "agents.yaml").exists()


def test_cursor_ids_avoid_reserved_ids_from_other_targets(tmp_path: Path) -> None:
    project = tmp_path / "cursor-reserved"
    agents = _write(project / "AGENTS.md", "## Agents\n\n- Keep agents.\n")
    cursor = _write(
        project / ".cursor/rules/rulecanon-rule-agents-001.mdc",
        "## Cursor\n\n- Keep cursor.\n",
    )
    imported = _import(project / "agents.yaml", agents, cursor)
    assert imported.exit_code == 0, imported.output
    config = load_source(project / "agents.yaml").config
    assert [(rule.id, rule.applies_to) for rule in config.rules] == [
        ("agents-002", ["agents"]),
        ("agents-001", ["cursor"]),
    ]


def test_continue_frontmatter_variants(tmp_path: Path) -> None:
    project = tmp_path / "continue-project"
    generated = _write(
        project / ".continue/rules/rulecanon.md",
        "---\ndescription: project rules\nalwaysApply: true\n---\n\n"
        "<!-- Generated by rulecanon. Edit the rule source instead. -->\n\n"
        "# continue-project\n\n"
        "## Rules\n\n- Keep rules.\n",
    )
    source = project / "agents.yaml"
    imported = _import(source, generated)
    assert imported.exit_code == 0, imported.output
    assert [(rule.title, rule.body) for rule in load_source(source).config.rules] == [
        ("Rules", "- Keep rules.")
    ]

    manual = _write(
        project / "manual/.continue/rules/rulecanon.md",
        "---\ndescription: manual\nalwaysApply: false\n...\n\n"
        "## Manual\n\n- Keep manual.\n",
    )
    manual_source = project / "manual/agents.yaml"
    imported_manual = _import(manual_source, manual)
    assert imported_manual.exit_code == 0, imported_manual.output
    assert [
        (rule.title, rule.body) for rule in load_source(manual_source).config.rules
    ] == [("Manual", "- Keep manual.")]

    empty_frontmatter = _write(
        project / "empty/.continue/rules/rulecanon.md",
        "---\n---\n\n## Empty\n\n- Keep empty.\n",
    )
    empty_source = project / "empty/agents.yaml"
    imported_empty = _import(empty_source, empty_frontmatter)
    assert imported_empty.exit_code == 0, imported_empty.output
    assert [
        (rule.title, rule.body) for rule in load_source(empty_source).config.rules
    ] == [("Empty", "- Keep empty.")]


def test_structured_snapshot_import_preserves_full_config(tmp_path: Path) -> None:
    project = tmp_path / "structured-project"
    source = _write(
        project / "agents.yaml",
        """version: 1
lint:
  fail_on: [conflict]
  severity:
    duplicate: error
  token_limit: 5000
project:
  name: structured-project
  description: Structured snapshot fixture.
defaults:
  language: en
  tone: concise
targets:
  - agents
  - claude
  - cursor
  - copilot
  - cline
  - roo
  - continue
  - amazonq
  - gemini
  - windsurf
  - aider
  - agents-yaml
rules:
  - id: alpha
    title: Alpha
    priority: 10
    scope: src/**
    applies_to: [agents, cursor]
    body: |
      Keep alpha.
      Keep alpha details.
  - id: beta
    title: Beta
    body: Keep beta.
overrides:
  agents:
    alpha: Agent-specific alpha.
  cursor:
    alpha:
      description: Custom alpha
      alwaysApply: true
""",
    )
    generated = project / "generated"
    flags = ["--source", str(source), "--out-dir", str(generated)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    snapshot = generated / "AGENTS.generated.yaml"
    before = _snapshot([snapshot])
    imported = _import(project / "imported.yaml", snapshot)
    assert imported.exit_code == 0, imported.output
    assert load_source(project / "imported.yaml").config == load_source(source).config
    assert _snapshot([snapshot]) == before

    mixed = runner.invoke(
        app,
        [
            "import",
            str(generated / "AGENTS.md"),
            str(snapshot),
            "--source",
            str(project / "mixed.yaml"),
            "--write",
        ],
    )
    assert mixed.exit_code == 2
    assert f"{snapshot}: AGENTS.generated.yaml must be imported alone" in mixed.stderr
    assert not (project / "mixed.yaml").exists()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("version: [\n", "invalid YAML"),
        ("version: 2\nproject: {name: x}\nrules: []\n", "version"),
        ("", "document"),
    ],
)
def test_structured_snapshot_rejects_invalid_content(
    tmp_path: Path, content: str, expected: str
) -> None:
    project = tmp_path / "structured-invalid"
    snapshot = _write(project / "AGENTS.generated.yaml", content)
    result = _import(project / "agents.yaml", snapshot)
    assert result.exit_code == 2
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()


@pytest.mark.parametrize("kind", ["missing", "non-utf8"])
def test_structured_snapshot_rejects_unreadable_files(
    tmp_path: Path, kind: str
) -> None:
    project = tmp_path / f"structured-{kind}"
    project.mkdir()
    snapshot = project / "AGENTS.generated.yaml"
    if kind == "non-utf8":
        _write_bytes(snapshot, b"\xffnot yaml")
    result = _import(project / "agents.yaml", snapshot)
    assert result.exit_code == 2
    expected = (
        "expected an existing YAML file"
        if kind == "missing"
        else "could not read UTF-8 YAML"
    )
    assert expected in result.stderr
    assert not (project / "agents.yaml").exists()


def test_mixed_targets_preserve_input_order_and_no_overwrite(
    tmp_path: Path,
) -> None:
    project = tmp_path / "mixed-targets"
    agents = _write(project / "AGENTS.md", "## Agents\n\n- Keep agents.\n")
    gemini = _write(project / "GEMINI.md", "## Gemini\n\n- Keep Gemini.\n")
    source = project / "agents.yaml"
    first = _import(source, agents, gemini)
    assert first.exit_code == 0, first.output
    preview = source.read_bytes()
    config = load_source(source).config
    assert config.targets == ["agents", "gemini"]
    assert [rule.applies_to for rule in config.rules] == [["agents"], ["gemini"]]

    second = _import(source, gemini, agents)
    assert second.exit_code == 2
    assert "rule source" in second.stderr
    assert source.read_bytes() == preview

    reordered = _import(project / "reordered.yaml", gemini, agents)
    assert reordered.exit_code == 0, reordered.output
    assert load_source(project / "reordered.yaml").config.targets == [
        "gemini",
        "agents",
    ]
