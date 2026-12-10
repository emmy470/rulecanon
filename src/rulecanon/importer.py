"""Convert existing Markdown rules into a previewable rule source."""

import re
from collections.abc import Iterator, Sequence
from itertools import chain
from pathlib import Path

import yaml
from yaml.nodes import ScalarNode

from rulecanon.config import DEFAULT_SOURCE, ConfigError
from rulecanon.models import Project, Rule, RuleConfig, TargetName

_INPUT_TARGETS: dict[str, TargetName] = {"AGENTS.MD": "agents", "CLAUDE.MD": "claude"}
_DEFAULT_INPUTS = (Path("AGENTS.md"), Path("CLAUDE.md"))
_HEADING = re.compile(r"^#{1,2}[ \t]+(.+)$")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


class _ImportDumper(yaml.SafeDumper):
    """Prefer readable literal blocks for multi-line Markdown bodies."""


def _yaml_text(dumper: yaml.SafeDumper, text: str) -> ScalarNode:
    return dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    )


_ImportDumper.add_representer(str, _yaml_text)


def _headings(lines: list[str]) -> Iterator[tuple[int, str]]:
    start = 0
    if lines[0] == "---":
        # Retain leading front matter as text; do not interpret its metadata.
        start = next(
            (i + 1 for i in range(1, len(lines)) if lines[i] in {"---", "..."}),
            0,
        )
    fence = ""
    in_comment = False
    for index in range(start, len(lines)):
        line = lines[index]
        marker = _FENCE.fullmatch(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip(" \t"):
                fence = ""
            continue
        if in_comment or line.lstrip(" \t").startswith("<!--"):
            in_comment = "-->" not in line
            continue
        if marker and (marker[1].startswith("~") or "`" not in marker[2]):
            fence = marker[1]
            continue
        heading = _HEADING.fullmatch(line)
        if heading and (title := _CLOSING_HASHES.sub("", heading[1]).strip()):
            yield index, title


def _sections(text: str, filename: str) -> Iterator[tuple[str, str]]:
    lines = text.split("\n")
    start, title = 0, filename
    for end, next_title in chain(_headings(lines), ((len(lines), ""),)):
        body = "\n".join(lines[start:end]).strip("\n")
        if body.strip():
            yield title, body
        elif start:
            # A heading can be an instruction even without a following paragraph.
            yield filename, lines[start - 1]
        start, title = end + 1, next_title


def _input_location(path: Path) -> tuple[TargetName, Path]:
    """Identify the target and its project root from the native input path."""
    target = _INPUT_TARGETS.get(path.name.upper())
    if (
        path.name.casefold() == "copilot-instructions.md"
        and path.parent.name.casefold() == ".github"
    ):
        target = "copilot"
    if target is None:
        raise ConfigError(
            f"{path}: import supports only AGENTS.md, CLAUDE.md, "
            "and .github/copilot-instructions.md"
        )
    try:
        parent = path.parent.resolve()
        if target == "copilot":
            root = path.parent.parent.resolve()
            if parent != root / path.parent.name:
                raise ConfigError(
                    f"{path}: .github must be inside its project directory"
                )
            return target, root
        return target, parent
    except (OSError, RuntimeError) as exc:
        raise ConfigError(f"{path}: could not resolve the input directory") from exc


def _read_markdown(path: Path) -> str:
    try:
        if not path.is_file():
            raise ConfigError(f"{path}: expected an existing Markdown file")
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"{path}: could not read UTF-8 Markdown") from exc
    if not text.strip():
        raise ConfigError(f"{path}: Markdown file is empty")
    return text


def import_markdown(paths: Sequence[Path]) -> tuple[Path, str]:
    """Return the default destination and YAML content, without writing either."""
    if not paths:
        try:
            paths = [p for p in _DEFAULT_INPUTS if p.exists() or p.is_symlink()]
        except OSError as exc:
            raise ConfigError("could not inspect AGENTS.md or CLAUDE.md") from exc
    if not paths:
        raise ConfigError("no AGENTS.md or CLAUDE.md in the current directory")

    entries = [(path, *_input_location(path)) for path in paths]
    root = entries[0][2]
    targets: list[TargetName] = []
    rules: list[Rule] = []
    for path, target, project_root in entries:
        if project_root != root:
            raise ConfigError(f"{path}: input files must share one project directory")
        if target in targets:
            raise ConfigError(f"{path}: only one input file per target is supported")
        targets.append(target)
        sections = _sections(_read_markdown(path), path.name)
        rules.extend(
            Rule(
                id=f"{target}-{index:03d}",
                title=title,
                body=body,
                priority=100 + index - 1,
                applies_to=[target],
            )
            for index, (title, body) in enumerate(sections, start=1)
        )

    project_name = " ".join(root.name.splitlines()).strip() or "imported-rules"
    config = RuleConfig(
        version=1, project=Project(name=project_name), targets=targets, rules=rules
    )
    data = config.model_dump(mode="json", exclude_defaults=True)
    data["targets"] = targets
    content = yaml.dump(
        data, Dumper=_ImportDumper, sort_keys=False, allow_unicode=True, width=100
    )
    return root / DEFAULT_SOURCE, content
