import codecs
from pathlib import Path

import pytest
from typer.testing import CliRunner

from rulecanon.cli import app
from rulecanon.config import load_source

runner = CliRunner()


def _write(path: Path, text: str) -> Path:
    path.write_bytes(text.encode("utf-8"))
    return path


def test_preview_is_deterministic_and_does_not_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    agents = _write(Path("AGENTS.md"), "## Tests\n\nRun the checks.\n")
    claude = _write(Path("CLAUDE.md"), "## Checks\n\nRun the smoke test.\n")
    baseline = {
        path: (path.read_bytes(), path.stat().st_mtime_ns) for path in (agents, claude)
    }
    nested = Path("nested/agents.yaml")
    first = runner.invoke(app, ["import", "--source", str(nested)])
    assert first.exit_code == 0, first.output
    assert first.stdout.startswith("version: 1\n")
    assert set(tmp_path.iterdir()) == {tmp_path / agents, tmp_path / claude}

    existing = _write(Path("agents.yaml"), "original rule source\n")
    second = runner.invoke(app, ["import"])
    assert second.exit_code == 0, second.output
    assert second.stdout == first.stdout
    assert existing.read_bytes() == b"original rule source\n"
    assert all((p.read_bytes(), p.stat().st_mtime_ns) == baseline[p] for p in baseline)


def test_import_generate_check_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    agents = Path("AGENTS.md")
    agents.write_bytes(
        codecs.BOM_UTF8
        + "# 规则\r\n\r\n## 测试\r\n\r\n- 运行测试。\r\n"
        "\r\n## 评审 ##\r\n\r\n- 检查变更。\r\n".encode()
    )
    claude = _write(Path("CLAUDE.md"), "## Notes\n\n- Keep Claude notes.\n")
    baseline = {path: path.read_bytes() for path in (agents, claude)}

    preview = runner.invoke(app, ["import"])
    assert preview.exit_code == 0, preview.output
    created = runner.invoke(app, ["import", "--write"])
    assert created.exit_code == 0, created.output
    source = Path("agents.yaml")
    assert source.read_bytes() == preview.stdout.encode("utf-8")
    config = load_source(source).config
    assert config.targets == ["agents", "claude"]
    assert len({rule.id for rule in config.rules}) == len(config.rules) == 4
    assert [rule.applies_to for rule in config.rules] == [["agents"]] * 3 + [["claude"]]
    assert config.rules[0].body == "# 规则"
    assert [rule.title for rule in config.rules[1:3]] == ["测试", "评审"]

    preview_dir = tmp_path / "review output"
    for name, flags in (
        ("generate", []),
        ("generate", ["--check"]),
        ("check", []),
    ):
        result = runner.invoke(app, [name, "--out-dir", str(preview_dir), *flags])
        assert result.exit_code == 0, result.output
    generated_agents = (preview_dir / agents).read_text(encoding="utf-8")
    assert generated_agents.index("## 测试") < generated_agents.index("## 评审")
    assert "- 运行测试。" in generated_agents
    assert "Keep Claude notes" not in generated_agents
    generated_claude = (preview_dir / claude).read_text(encoding="utf-8")
    assert "- Keep Claude notes." in generated_claude
    assert "运行测试" not in generated_claude
    guarded = runner.invoke(app, ["generate"])
    assert guarded.exit_code == 2 and "unmanaged file" in guarded.stderr
    assert all(path.read_bytes() == baseline[path] for path in baseline)


def test_check_finds_conflict_in_one_imported_section(tmp_path: Path) -> None:
    original = _write(
        tmp_path / "AGENTS.md",
        "## Testing\n\nMust run tests before merging.\n\n"
        "Must not run tests before merging.\n",
    )
    source = tmp_path / "agents.yaml"
    imported = runner.invoke(app, ["import", str(original), "--write"])
    assert imported.exit_code == 0, imported.output
    assert len(load_source(source).config.rules) == 1
    flags = ["--source", str(source), "--out-dir", str(tmp_path / "review")]
    generated = runner.invoke(app, ["generate", *flags])
    assert generated.exit_code == 0, generated.output

    advisory = runner.invoke(app, ["check", *flags])
    assert advisory.exit_code == 0, advisory.output
    assert (
        "warn [conflict] Rule agents-001 gives opposing instructions."
        in advisory.output
    )
    enforced = runner.invoke(app, ["check", *flags, "--fail-on", "conflict"])
    assert enforced.exit_code == 1 and "[conflict]" in enforced.output


@pytest.mark.parametrize(
    ("filename", "target"), [("AGENTS.md", "agents"), ("CLAUDE.md", "claude")]
)
def test_explicit_single_input_beside_source_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, filename: str, target: str
) -> None:
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "project with spaces"
    project.mkdir()
    legacy = _write(project / filename, "Keep this whole paragraph.\n")
    other = "CLAUDE.md" if target == "agents" else "AGENTS.md"
    _write(project / other, "Leave the unselected file out.\n")
    result = runner.invoke(app, ["import", str(legacy), "--write"])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "agents.yaml").exists()
    config = load_source(project / "agents.yaml").config
    assert config.project.name == "project with spaces"
    assert config.targets == [target]
    assert [(r.title, r.body, r.applies_to) for r in config.rules] == [
        (filename, "Keep this whole paragraph.", [target])
    ]


def test_copilot_explicit_import_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    project = tmp_path / "project with spaces"
    original = project / ".github/copilot-instructions.md"
    original.parent.mkdir(parents=True)
    original.write_bytes(codecs.BOM_UTF8 + "## 测试\r\n\r\n- 核对输出。\r\n".encode())
    before = (original.read_bytes(), original.stat().st_mtime_ns)
    source = project / "agents.yaml"
    args = ["import", str(original)]
    preview = runner.invoke(app, args)
    assert preview.exit_code == 0, preview.output
    assert not source.exists()
    created = runner.invoke(app, [*args, "--write"])
    assert created.exit_code == 0, created.output
    assert source.read_bytes() == preview.stdout.encode("utf-8")
    assert not (original.parent / "agents.yaml").exists()
    config = load_source(source).config
    assert config.project.name == project.name and config.targets == ["copilot"]
    (rule,) = config.rules
    assert (rule.id, rule.title, rule.body, rule.applies_to) == (
        "copilot-001",
        "测试",
        "- 核对输出。",
        ["copilot"],
    )

    view = project / "review output"
    flags = ["--source", str(source), "--out-dir", str(view)]
    for command in (["generate"], ["generate", "--check"], ["check"]):
        result = runner.invoke(app, [*command, *flags])
        assert result.exit_code == 0, result.output
    generated = view / ".github/copilot-instructions.md"
    assert generated.is_file() and "- 核对输出。" in generated.read_text(
        encoding="utf-8"
    )
    assert not (view / "AGENTS.md").exists()
    assert runner.invoke(app, [*args, "--write"]).exit_code == 2
    assert source.read_bytes() == preview.stdout.encode("utf-8")
    assert (original.read_bytes(), original.stat().st_mtime_ns) == before


@pytest.mark.parametrize(
    ("relative", "generated_relative", "target"),
    [
        (".clinerules/rulecanon.md", ".clinerules/rulecanon.md", "cline"),
        (".cline/rules/rulecanon.md", ".clinerules/rulecanon.md", "cline"),
        (".roo/rules/rulecanon.md", ".roo/rules/rulecanon.md", "roo"),
        (".continue/rules/rulecanon.md", ".continue/rules/rulecanon.md", "continue"),
        (".amazonq/rules/rulecanon.md", ".amazonq/rules/rulecanon.md", "amazonq"),
    ],
)
def test_new_native_import_and_round_trip(
    tmp_path: Path, relative: str, generated_relative: str, target: str
) -> None:
    project = tmp_path / "project with spaces"
    original = project / relative
    original.parent.mkdir(parents=True)
    original.write_text("## Tests\n\n- Run the checks.\n", encoding="utf-8")
    result = runner.invoke(app, ["import", str(original), "--write"])
    assert result.exit_code == 0, result.output
    source = project / "agents.yaml"
    config = load_source(source).config
    assert config.targets == [target]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Tests", "- Run the checks.")
    ]
    generated = project / "review"
    flags = ["--source", str(source), "--out-dir", str(generated)]
    assert runner.invoke(app, ["generate", *flags]).exit_code == 0
    assert runner.invoke(app, ["check", *flags]).exit_code == 0
    assert original.read_text(encoding="utf-8") in (
        generated / generated_relative
    ).read_text(encoding="utf-8")

    reimport = runner.invoke(
        app,
        [
            "import",
            str(generated / generated_relative),
            "--source",
            str(project / "round-trip.yaml"),
            "--write",
        ],
    )
    assert reimport.exit_code == 0, reimport.output
    round_trip = load_source(project / "round-trip.yaml").config
    assert [(rule.title, rule.body) for rule in round_trip.rules] == [
        ("Tests", "- Run the checks.")
    ]


@pytest.mark.parametrize(
    ("filename", "target"), [(".clinerules", "cline"), (".roorules", "roo")]
)
def test_legacy_single_file_agent_import(
    tmp_path: Path, filename: str, target: str
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    original = project / filename
    original.write_text("## Tests\n\n- Run the checks.\n", encoding="utf-8")
    result = runner.invoke(app, ["import", str(original), "--write"])
    assert result.exit_code == 0, result.output
    config = load_source(project / "agents.yaml").config
    assert config.targets == [target]
    assert [(rule.title, rule.body) for rule in config.rules] == [
        ("Tests", "- Run the checks.")
    ]


@pytest.mark.parametrize("copilot_first", [False, True])
def test_explicit_copilot_and_root_files_share_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, copilot_first: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    agents = _write(Path("AGENTS.md"), "Must run tests before merging.\n")
    claude = _write(Path("CLAUDE.md"), "Keep Claude notes.\n")
    github = Path(".github")
    github.mkdir()
    copilot = _write(
        github / "copilot-instructions.md", "Must not run tests before merging.\n"
    )
    default = runner.invoke(app, ["import"])
    legacy = runner.invoke(app, ["import", str(agents), str(claude)])
    assert default.exit_code == legacy.exit_code == 0
    assert default.stdout == legacy.stdout and "\n- copilot\n" not in default.stdout

    chosen = (copilot, agents, claude) if copilot_first else (agents, claude, copilot)
    result = runner.invoke(app, ["import", *map(str, chosen), "--write"])
    assert result.exit_code == 0, result.output
    config = load_source(Path("agents.yaml")).config
    targets = (
        ["copilot", "agents", "claude"]
        if copilot_first
        else ["agents", "claude", "copilot"]
    )
    assert config.targets == targets
    assert [rule.applies_to for rule in config.rules] == [[name] for name in targets]
    out_dir = Path("review")
    assert runner.invoke(app, ["generate", "--out-dir", str(out_dir)]).exit_code == 0
    for path in chosen:
        own = (out_dir / path).read_text(encoding="utf-8")
        assert path.read_text(encoding="utf-8").strip() in own
        assert all(
            other.read_text(encoding="utf-8").strip() not in own
            for other in chosen
            if other != path
        )
    checked = runner.invoke(
        app, ["check", "--out-dir", str(out_dir), "--fail-on", "conflict"]
    )
    assert checked.exit_code == 0, checked.output


def test_copilot_inputs_must_use_the_same_project_layout(tmp_path: Path) -> None:
    agents = _write(tmp_path / "AGENTS.md", "Keep this rule.\n")
    wrong = _write(tmp_path / "copilot-instructions.md", "Not a native Copilot path.\n")
    other = tmp_path / "elsewhere" / ".github/copilot-instructions.md"
    other.parent.mkdir(parents=True)
    _write(other, "Rules in a different project.\n")
    for paths, error in (
        ((wrong,), "import supports only"),
        ((agents, other), "must share one project directory"),
        ((other, other), "only one input file per target"),
    ):
        result = runner.invoke(app, ["import", *map(str, paths), "--write"])
        assert result.exit_code == 2 and error in result.stderr, result.output
    assert not list(tmp_path.rglob("agents.yaml"))


def test_copilot_github_directory_cannot_redirect_to_another_project(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    other = tmp_path / "other" / ".github"
    other.mkdir(parents=True)
    _write(other / "copilot-instructions.md", "Rules outside the project.\n")
    try:
        (project / ".github").symlink_to(other, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    path = project / ".github/copilot-instructions.md"
    result = runner.invoke(app, ["import", str(path), "--write"])
    assert result.exit_code == 2 and ".github must be inside" in result.stderr
    assert not list(tmp_path.rglob("agents.yaml"))


def test_markdown_blocks_are_not_split_or_expanded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(Path("private.md"), "this fixture was not selected\n")
    preamble = "---\n# Front matter comment\npaths: [src/**]\n---\n@./private.md"
    block = (
        "- Keep this block.\n\n"
        "````md\n## In the code\n```\n# Still in the code\n````` \n\n"
        "~~~\n## In the tilde block\n~~~\n\n"
        "<!--\n## In the comment\n-->\n\n"
        "### Nested subheading\n\n| Header | Value |\n| --- | --- |\n| key | value |"
    )
    _write(Path("CLAUDE.md"), preamble + "\n\n## Real section ##\n\n" + block + "\n")
    result = runner.invoke(app, ["import", "--write", "--source", "review draft.yaml"])
    assert result.exit_code == 0, result.output
    assert not Path("agents.yaml").exists()
    source = load_source(Path("review draft.yaml"))
    assert "this fixture was not selected" not in source.text
    assert [(r.title, r.body) for r in source.config.rules] == [
        ("CLAUDE.md", preamble),
        ("Real section", block),
    ]


def test_unclosed_fence_stays_in_one_section(tmp_path: Path) -> None:
    body = "```md\n## A heading inside the unfinished code block"
    path = _write(tmp_path / "AGENTS.md", f"## Example\n\n{body}\n")
    result = runner.invoke(app, ["import", str(path), "--write"])
    assert result.exit_code == 0, result.output
    rules = load_source(tmp_path / "agents.yaml").config.rules
    assert [(r.title, r.body) for r in rules] == [("Example", body)]


@pytest.mark.parametrize("write", [False, True])
def test_missing_default_inputs_does_not_search_subdirectories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    subdir = tmp_path / "nested"
    subdir.mkdir()
    _write(subdir / "AGENTS.md", "Nested instructions.\n")
    result = runner.invoke(app, ["import", *("--write",) * write])
    assert result.exit_code == 2 and "AGENTS.md" in result.stderr
    assert not (tmp_path / "agents.yaml").exists()


@pytest.mark.parametrize("bad_input", [b" \n\t", b"\xfflocal bytes", None])
def test_invalid_input_fails_before_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_input: bytes | None
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(Path("AGENTS.md"), "Valid rules in the first input.\n")
    broken = Path("CLAUDE.md")
    if bad_input is None:
        broken.mkdir()
    else:
        broken.write_bytes(bad_input)
    result = runner.invoke(app, ["import", "--write"])
    assert result.exit_code == 2, result.output
    assert "CLAUDE.md" in result.stderr
    assert "local bytes" not in result.output
    assert not Path("agents.yaml").exists()


@pytest.mark.parametrize(
    "kind", ["unknown", "duplicate", "different-directories", "missing"]
)
def test_invalid_explicit_paths_do_not_write(tmp_path: Path, kind: str) -> None:
    agents = _write(tmp_path / "AGENTS.md", "Instructions.\n")
    if kind == "unknown":
        inputs = [str(_write(tmp_path / "README.md", "Not a rule file.\n"))]
    elif kind == "duplicate":
        inputs = [str(agents), str(agents)]
    elif kind == "different-directories":
        nested = tmp_path / "nested"
        nested.mkdir()
        inputs = [str(agents), str(_write(nested / "CLAUDE.md", "Other scope.\n"))]
    else:
        inputs = [str(tmp_path / "CLAUDE.md")]
    result = runner.invoke(app, ["import", *inputs, "--write"])
    assert result.exit_code == 2, result.output
    assert not (tmp_path / "agents.yaml").exists()


@pytest.mark.parametrize("destination", ["agents.yaml", "AGENTS.md", "directory"])
def test_write_cannot_replace_any_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, destination: str
) -> None:
    monkeypatch.chdir(tmp_path)
    agents = _write(Path("AGENTS.md"), "Existing input.\n")
    source = Path(destination)
    if destination == "directory":
        source.mkdir()
    elif destination == "agents.yaml":
        _write(source, "Existing YAML.\n")
    before = {p: p.read_bytes() for p in (agents, source) if p.is_file()}
    flags = [] if destination == "agents.yaml" else ["--source", destination]
    result = runner.invoke(app, ["import", "--write", *flags])
    assert result.exit_code == 2 and "rule source" in result.stderr
    assert all(path.read_bytes() == content for path, content in before.items())
    if destination == "directory":
        assert source.is_dir() and not any(source.iterdir())


def test_write_missing_parent_reports_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(Path("AGENTS.md"), "Existing input.\n")
    result = runner.invoke(
        app, ["import", "--write", "--source", "missing/agents.yaml"]
    )
    assert result.exit_code == 2, result.output
    assert "could not create the rule source" in result.stderr
    assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize("target_exists", [False, True])
def test_write_does_not_follow_destination_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, target_exists: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    _write(Path("AGENTS.md"), "Existing input.\n")
    link = Path("agents.yaml")
    target = Path("elsewhere.yaml")
    if target_exists:
        _write(target, "Keep the link target intact.\n")
    try:
        link.symlink_to(target)
    except OSError as exc:
        pytest.skip(f"symlinks unavailable: {exc}")
    before = set(tmp_path.iterdir())
    result = runner.invoke(app, ["import", "--write"])
    assert result.exit_code == 2 and "rule source" in result.stderr
    assert link.is_symlink() and target.exists() == target_exists
    assert set(tmp_path.iterdir()) == before
    if target_exists:
        assert target.read_bytes() == b"Keep the link target intact.\n"
