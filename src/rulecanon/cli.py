"""Command-line entry point for rulecanon."""

from collections.abc import Sequence
from enum import StrEnum
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, NoReturn

import typer

from rulecanon.checks import ALL_RULES, STATIC_RULES, blocking, inspect, select_rules
from rulecanon.config import DEFAULT_SOURCE, ConfigError, load_source
from rulecanon.generation import Drift, find_drift, plan_files, write_files
from rulecanon.history import compare_history
from rulecanon.importer import import_markdown
from rulecanon.models import LintRule
from rulecanon.report import json_report, markdown_error, markdown_report, text_report
from rulecanon.scaffold import create_source, initialize_source
from rulecanon.targets import TARGETS

SourceOption = Annotated[
    Path, typer.Option("--source", help="Path to the YAML rule source.")
]
OutDirOption = Annotated[
    Path | None,
    typer.Option(
        "--out-dir", help="Output directory (defaults to the source directory)."
    ),
]

app = typer.Typer(
    name="rulecanon",
    help="Keep AI assistant rules in sync.",
    add_completion=False,
    invoke_without_command=True,
)


@app.callback()
def main(
    ctx: typer.Context,
    show_version: Annotated[
        bool,
        typer.Option("--version", help="Show the installed version.", is_eager=True),
    ] = False,
) -> None:
    """Show CLI help or version information."""
    if show_version:
        typer.echo(version("rulecanon"))
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())


def _invalid(error: ConfigError) -> NoReturn:
    typer.echo(f"Error: {error}", err=True)
    raise typer.Exit(2) from None


def _show_drift(drifts: Sequence[Drift], *, previews: bool = False) -> None:
    if not drifts:
        typer.echo("No drift.")
    for item in drifts:
        typer.echo(f"{item.path}: {item.status}")
        if previews and item.diff:
            typer.echo(item.diff)


@app.command()
def generate(
    source: SourceOption = DEFAULT_SOURCE,
    out_dir: OutDirOption = None,
    check: Annotated[
        bool, typer.Option("--check", help="Only check for drift.")
    ] = False,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Preview without writing.")
    ] = False,
    force: Annotated[
        bool, typer.Option("--force", help="Allow replacing unmanaged files.")
    ] = False,
) -> None:
    """Generate the target files configured in the rule source."""
    try:
        if (check and dry_run) or (force and (check or dry_run)):
            raise ConfigError("--check, --dry-run and --force are mutually exclusive")
        planned = plan_files(load_source(source), out_dir)
        if check or dry_run:
            drifts = find_drift(planned, preview=dry_run)
            _show_drift(drifts, previews=dry_run)
            if check and drifts:
                raise typer.Exit(1)
            return
        written = write_files(planned, force=force)
    except ConfigError as exc:
        _invalid(exc)
    if not written:
        typer.echo("All generated files are current.")
    for path in written:
        typer.echo(f"Generated {path}")


@app.command()
def diff(
    source: SourceOption = DEFAULT_SOURCE,
    out_dir: OutDirOption = None,
    target: Annotated[
        str | None, typer.Option("--target", help="Only show this target.")
    ] = None,
) -> None:
    """Show a unified diff without writing files."""
    try:
        planned = plan_files(load_source(source), out_dir, target)
        drifts = find_drift(planned, preview=True)
    except ConfigError as exc:
        _invalid(exc)
    _show_drift(drifts, previews=True)


@app.command()
def history(
    base: Annotated[
        str, typer.Option("--base", help="Local Git commit or ref to compare.")
    ],
    source: SourceOption = DEFAULT_SOURCE,
) -> None:
    """Compare a Git version of the rule source with the current worktree."""
    try:
        commit, changes = compare_history(source, base)
    except ConfigError as exc:
        _invalid(exc)
    typer.echo(f"Base: {commit}")
    for line in changes or ["No rule source changes."]:
        typer.echo(line)


@app.command()
def init(
    source: SourceOption = DEFAULT_SOURCE,
    targets: Annotated[
        str | None, typer.Option("--targets", help="Comma-separated target IDs.")
    ] = None,
) -> None:
    """Create a starting rule source without replacing an existing file."""
    try:
        initialize_source(source, targets)
    except ConfigError as exc:
        _invalid(exc)
    typer.echo(f"Created {source}")


@app.command("import")
def import_rules(
    paths: Annotated[
        list[Path] | None,
        typer.Argument(help="An existing rule file for a supported target."),
    ] = None,
    source: Annotated[
        Path | None,
        typer.Option("--source", help="Rule source path (default: the project root)."),
    ] = None,
    write: Annotated[
        bool, typer.Option("--write", help="Create the rule source; never overwrite.")
    ] = False,
) -> None:
    """Preview YAML from existing agent rules.

    Without paths, import AGENTS.md and CLAUDE.md from the current directory.
    Pass native rule files to import those targets explicitly.
    """
    try:
        default_path, content = import_markdown(paths or ())
        destination = source if source is not None else default_path
        if write:
            create_source(destination, content)
    except ConfigError as exc:
        _invalid(exc)
    if write:
        typer.echo(f"Created {destination}")
    else:
        typer.echo(content, nl=False)


@app.command("list")
def list_targets(
    source: SourceOption = DEFAULT_SOURCE, out_dir: OutDirOption = None
) -> None:
    """List target paths and show drift for configured targets."""
    try:
        rules = load_source(source) if source.exists() else None
        for name, adapter in TARGETS.items():
            status = "not configured"
            if rules is not None and name in rules.config.targets:
                drift_count = len(find_drift(plan_files(rules, out_dir, name)))
                status = f"drift ({drift_count})" if drift_count else "current"
            typer.echo(f"{name}\t{adapter.default_path}\t{status}")
    except ConfigError as exc:
        _invalid(exc)


FailOnOption = Annotated[
    str | None, typer.Option("--fail-on", help="Comma-separated rules that block CI.")
]


class ReportFormat(StrEnum):
    text = "text"
    markdown = "markdown"
    json = "json"


def _run_checks(
    source: Path,
    out_dir: Path | None,
    rules: Sequence[LintRule],
    fail_on: str | None,
    report_format: ReportFormat = ReportFormat.text,
) -> None:
    try:
        document = load_source(source)
        enforced = set(document.config.lint.fail_on).union(select_rules(fail_on, ()))
        needs_outputs = any(code in rules for code in ("drift", "hidden_char", "bloat"))
        planned = plan_files(document, out_dir) if needs_outputs else []
        findings = inspect(document, planned, rules)
    except ConfigError as exc:
        if report_format == ReportFormat.text:
            _invalid(exc)
        if report_format == ReportFormat.json:
            typer.echo(json_report((), (), input_error=True))
        else:
            typer.echo(markdown_error())
        raise typer.Exit(2) from None
    is_blocking = blocking(findings, enforced)
    if report_format == ReportFormat.json:
        typer.echo(json_report(findings, enforced))
    elif report_format == ReportFormat.markdown:
        typer.echo(markdown_report(findings, is_blocking=is_blocking))
    else:
        typer.echo(text_report(findings))
    if is_blocking:
        raise typer.Exit(1)


@app.command()
def check(
    source: SourceOption = DEFAULT_SOURCE,
    out_dir: OutDirOption = None,
    fail_on: FailOnOption = None,
    report_format: Annotated[
        ReportFormat, typer.Option("--format", help="Output format for reports.")
    ] = ReportFormat.text,
) -> None:
    """Check drift and static lint together without writing files."""
    _run_checks(source, out_dir, ALL_RULES, fail_on, report_format)


@app.command()
def lint(
    source: SourceOption = DEFAULT_SOURCE,
    out_dir: OutDirOption = None,
    rules: Annotated[
        str | None, typer.Option("--rules", help="Comma-separated rule IDs to run.")
    ] = None,
    fail_on: FailOnOption = None,
) -> None:
    """Run static lint (add --rules drift to check only drift)."""
    try:
        selected = select_rules(rules, STATIC_RULES)
    except ConfigError as exc:
        _invalid(exc)
    _run_checks(source, out_dir, selected, fail_on)
