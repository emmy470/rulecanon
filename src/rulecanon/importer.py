"""Convert existing Markdown rules into a previewable rule source."""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

import yaml
from pydantic import ValidationError
from yaml.nodes import ScalarNode

from rulecanon.config import (
    DEFAULT_SOURCE,
    ConfigError,
    parse_source,
    validate_references,
)
from rulecanon.models import CursorOverride, Project, Rule, RuleConfig, TargetName
from rulecanon.targets.base import MARKDOWN_HEADER, owns_content

_INPUT_TARGETS: dict[str, TargetName] = {
    "AGENTS.MD": "agents",
    "CLAUDE.MD": "claude",
    ".CLINERULES": "cline",
    ".ROORULES": "roo",
    ".WINDSURFRULES": "windsurf",
    "GEMINI.MD": "gemini",
    "CONVENTIONS.MD": "aider",
    "RULECANON.CONVENTIONS.MD": "aider",
    ".AIDER.CONF.YML": "aider",
    "AGENTS.GENERATED.YAML": "agents-yaml",
}
_NESTED_INPUTS: dict[tuple[str, ...], TargetName] = {
    (".github", "copilot-instructions.md"): "copilot",
    (".clinerules", "rulecanon.md"): "cline",
    (".cline", "rules", "rulecanon.md"): "cline",
    (".roo", "rules", "rulecanon.md"): "roo",
    (".continue", "rules", "rulecanon.md"): "continue",
    (".amazonq", "rules", "rulecanon.md"): "amazonq",
    (".windsurf", "rules", "rulecanon.md"): "windsurf",
}
_DEFAULT_INPUTS = (Path("AGENTS.md"), Path("CLAUDE.md"))
_HEADING = re.compile(r"^#{1,2}[ \t]+(.+)$")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+[ \t]*$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_CURSOR_MANAGED_RULE = re.compile(r"^rulecanon-rule-(.+)\.mdc$", re.IGNORECASE)
_RULE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
_MARKDOWN_SUFFIXES = {".md", ".markdown"}


@dataclass(frozen=True)
class _RuleInput:
    source: Path
    title: str
    body: str
    scope: str = "**/*"
    rule_id: str | None = None
    cursor_description: str | None = None
    cursor_always_apply: bool | None = None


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
    if owns_content(text):
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        start = next(
            (
                index
                for index, line in enumerate(lines)
                if line.startswith("## ") and _HEADING.fullmatch(line)
            ),
            None,
        )
        if start is not None:
            text = "\n".join(lines[start:])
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


def _cursor_location(path: Path) -> tuple[TargetName, Path] | None:
    if len(path.parts) < 3 or path.suffix.casefold() != ".mdc":
        return None
    if path.parts[-3].casefold() != ".cursor" or path.parts[-2].casefold() != "rules":
        return None
    try:
        root = path.parents[2].resolve()
        expected_parent = root / ".cursor" / "rules"
        if path.parent.resolve() != expected_parent:
            raise ConfigError(f"{path}: .cursor must be inside its project directory")
        return "cursor", root
    except (OSError, RuntimeError) as exc:
        raise ConfigError(f"{path}: could not resolve the input directory") from exc


def _input_location(path: Path) -> tuple[TargetName, Path]:
    """Identify the target and its project root from the native input path."""
    cursor = _cursor_location(path)
    if cursor is not None:
        return cursor

    parts = tuple(part.casefold() for part in path.parts)
    for layout, nested_target in _NESTED_INPUTS.items():
        if parts[-len(layout) :] == layout:
            try:
                resolved_parent = path.parent.resolve()
                root_path = path.parent
                for _ in range(len(layout) - 1):
                    root_path = root_path.parent
                root = root_path.resolve()
                expected_parent = root.joinpath(*layout[:-1])
                if resolved_parent != expected_parent:
                    raise ConfigError(
                        f"{path}: {layout[0]} must be inside its project directory"
                    )
                return nested_target, root
            except (OSError, RuntimeError) as exc:
                raise ConfigError(
                    f"{path}: could not resolve the input directory"
                ) from exc

    root_target = _INPUT_TARGETS.get(path.name.upper())
    if root_target is None:
        raise ConfigError(
            f"{path}: import supports only AGENTS.md, CLAUDE.md, GEMINI.md, "
            "CONVENTIONS.md, RULECANON.CONVENTIONS.md, .aider.conf.yml, "
            "AGENTS.generated.yaml, and canonical Copilot, Cline, Roo Code, "
            "Continue, Amazon Q, Windsurf, or Cursor rule files"
        )
    try:
        parent = path.parent.resolve()
        return root_target, parent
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


def _read_yaml_text(path: Path, label: str) -> str:
    try:
        if not path.is_file():
            raise ConfigError(f"{path}: expected an existing {label} file")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return stream.read()
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"{path}: could not read UTF-8 {label}") from exc


def _split_frontmatter(text: str, path: Path) -> tuple[dict[str, object], str]:
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return {}, text
    closing = next(
        (index for index in range(1, len(lines)) if lines[index] in {"---", "..."}),
        None,
    )
    if closing is None:
        raise ConfigError(f"{path}: unterminated YAML frontmatter")
    raw = "\n".join(lines[1:closing])
    try:
        loaded: object = yaml.safe_load(raw) if raw.strip() else {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML frontmatter") from exc
    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise ConfigError(f"{path}: frontmatter must be a YAML mapping")
    metadata: dict[str, object] = {}
    for key, value in loaded.items():
        if not isinstance(key, str):
            raise ConfigError(f"{path}: frontmatter keys must be text")
        metadata[key] = value
    return metadata, "\n".join(lines[closing + 1 :]).lstrip("\n")


def _validation_error(path: Path, exc: ValidationError) -> ConfigError:
    fields = []
    for error in exc.errors(
        include_url=False, include_context=False, include_input=False
    ):
        field = ".".join(str(part) for part in error["loc"]) or "document"
        fields.append(f"{field}: {error['msg']}")
    return ConfigError(f"{path}:\n" + "\n".join(fields))


def _cursor_rule(path: Path, text: str) -> _RuleInput | None:
    metadata, body = _split_frontmatter(text, path)
    body = body.lstrip("\n")
    managed = body.split("\n", 1)[0] == MARKDOWN_HEADER
    if managed and path.name.casefold() == "rulecanon-project.mdc":
        return None
    if managed:
        body = body[len(MARKDOWN_HEADER) :].lstrip("\n")

    description_raw = metadata.get("description")
    if description_raw is not None and not isinstance(description_raw, str):
        raise ConfigError(f"{path}: frontmatter description must be text")
    description = (
        description_raw.strip()
        if isinstance(description_raw, str) and description_raw.strip()
        else None
    )

    globs_raw = metadata.get("globs")
    if globs_raw is None:
        scope = "**/*"
    elif isinstance(globs_raw, str):
        scope = globs_raw.strip() or "**/*"
    else:
        raise ConfigError(f"{path}: frontmatter globs must be text")

    always_raw = metadata.get("alwaysApply")
    if always_raw is not None and not isinstance(always_raw, bool):
        raise ConfigError(f"{path}: frontmatter alwaysApply must be a boolean")
    always_apply = always_raw if isinstance(always_raw, bool) else scope == "**/*"

    lines = body.split("\n")
    title: str | None = None
    if lines and lines[0].startswith("# "):
        candidate = lines[0][2:].strip()
        if candidate:
            title = candidate
            body = "\n".join(lines[1:]).lstrip("\n")
    if title is None:
        title = description or path.stem or "Cursor rule"
    body = body.strip("\n")
    if not body.strip():
        raise ConfigError(f"{path}: rule contains no text")

    rule_id: str | None = None
    managed_name = _CURSOR_MANAGED_RULE.fullmatch(path.name)
    if managed_name is not None:
        candidate_id = managed_name.group(1).casefold()
        if _RULE_ID.fullmatch(candidate_id):
            rule_id = candidate_id
    return _RuleInput(
        source=path,
        title=title,
        body=body,
        scope=scope,
        rule_id=rule_id,
        cursor_description=description,
        cursor_always_apply=always_apply,
    )


def _aider_config_rules(path: Path) -> list[_RuleInput]:
    text = _read_yaml_text(path, "YAML")
    try:
        loaded: object = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path}: invalid YAML") from exc
    if not isinstance(loaded, dict):
        raise ConfigError(f"{path}: expected a YAML mapping")
    read_value = loaded.get("read")
    if isinstance(read_value, str):
        entries = [read_value]
    elif isinstance(read_value, list) and all(
        isinstance(entry, str) for entry in read_value
    ):
        entries = list(read_value)
    else:
        raise ConfigError(f"{path}: read must be a path or list of paths")
    if not entries:
        raise ConfigError(f"{path}: read must contain at least one Markdown file")

    root = path.parent.resolve()
    items: list[_RuleInput] = []
    seen: set[Path] = set()
    for entry in entries:
        if (
            not entry.strip()
            or "\x00" in entry
            or Path(entry).is_absolute()
            or any(char in entry for char in "*?[~")
        ):
            raise ConfigError(f"{path}: read must reference local Markdown files")
        try:
            candidate = (root / entry).resolve()
            candidate.relative_to(root)
        except ValueError as exc:
            raise ConfigError(
                f"{path}: read path must stay inside the project directory"
            ) from exc
        except (OSError, RuntimeError) as exc:
            raise ConfigError(f"{path}: could not resolve the read path") from exc
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.suffix.casefold() not in _MARKDOWN_SUFFIXES:
            raise ConfigError(f"{path}: read entry {entry!r} is not a Markdown file")
        markdown = _read_markdown(candidate)
        _, markdown = _split_frontmatter(markdown, candidate)
        for title, body in _sections(markdown, candidate.name):
            items.append(_RuleInput(source=candidate, title=title, body=body))
    if not items:
        raise ConfigError(f"{path}: no Markdown rules found in read entries")
    return items


def _structured_import(path: Path) -> str:
    text = _read_yaml_text(path, "YAML")
    config = parse_source(text, path).config
    data = config.model_dump(
        mode="json",
        by_alias=True,
        exclude_none=True,
        exclude_defaults=True,
    )
    data["targets"] = list(config.targets)
    return yaml.dump(
        data, Dumper=_ImportDumper, sort_keys=False, allow_unicode=True, width=100
    )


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
    for path, _, project_root in entries:
        if project_root != root:
            raise ConfigError(f"{path}: input files must share one project directory")
    structured = [path for path, target, _ in entries if target == "agents-yaml"]
    if structured:
        if len(entries) != 1:
            raise ConfigError(
                f"{structured[0]}: AGENTS.generated.yaml must be imported alone"
            )
        return root / DEFAULT_SOURCE, _structured_import(structured[0])

    collected: list[tuple[TargetName, list[_RuleInput]]] = []
    seen_targets: set[TargetName] = set()
    seen_paths: set[Path] = set()
    for path, target, _ in entries:
        if target in seen_targets and target != "cursor":
            raise ConfigError(f"{path}: only one input file per target is supported")
        if target == "cursor":
            try:
                resolved = path.resolve()
            except (OSError, RuntimeError) as exc:
                raise ConfigError(f"{path}: could not resolve the input file") from exc
            if resolved in seen_paths:
                raise ConfigError(f"{path}: duplicate input file")
            seen_paths.add(resolved)
            item = _cursor_rule(path, _read_markdown(path))
            items = [] if item is None else [item]
        elif target == "aider" and path.name.casefold() == ".aider.conf.yml":
            items = _aider_config_rules(path)
        else:
            text = _read_markdown(path)
            if target == "continue" or (
                target == "windsurf" and path.suffix.casefold() == ".md"
            ):
                _, text = _split_frontmatter(text, path)
            items = [
                _RuleInput(source=path, title=title, body=body)
                for title, body in _sections(text, path.name)
            ]
        seen_targets.add(target)
        if items:
            collected.append((target, items))

    if not collected:
        raise ConfigError(f"{root}: no importable rules found in selected inputs")

    reserved_ids: set[str] = set()
    for _, items in collected:
        for item in items:
            if item.rule_id is None:
                continue
            if item.rule_id in reserved_ids:
                raise ConfigError(
                    f"{item.source}: duplicate Cursor rule id {item.rule_id!r}"
                )
            reserved_ids.add(item.rule_id)

    targets: list[TargetName] = []
    rules: list[Rule] = []
    overrides: dict[TargetName, dict[str, str | CursorOverride]] = {}
    used_ids: set[str] = set()
    target_indexes: dict[TargetName, int] = {}
    for target, items in collected:
        if target not in targets:
            targets.append(target)
        for item in items:
            index = target_indexes.get(target, 0)
            target_indexes[target] = index + 1
            rule_id = item.rule_id
            if rule_id is None:
                number = index + 1
                rule_id = f"{target}-{number:03d}"
                while rule_id in used_ids or rule_id in reserved_ids:
                    number += 1
                    rule_id = f"{target}-{number:03d}"
            if rule_id in used_ids:
                raise ConfigError(f"{item.source}: duplicate rule id {rule_id!r}")
            used_ids.add(rule_id)
            try:
                rule = Rule(
                    id=rule_id,
                    title=item.title,
                    body=item.body,
                    priority=100 + index,
                    scope=item.scope,
                    applies_to=[target],
                )
            except ValidationError as exc:
                raise _validation_error(item.source, exc) from exc
            rules.append(rule)
            if target == "cursor":
                default_always = item.scope == "**/*"
                description = (
                    item.cursor_description
                    if item.cursor_description is not None
                    and item.cursor_description != item.title
                    else None
                )
                always_apply = (
                    item.cursor_always_apply
                    if item.cursor_always_apply is not None
                    and item.cursor_always_apply != default_always
                    else None
                )
                if description is not None or always_apply is not None:
                    try:
                        override = CursorOverride(
                            description=description,
                            alwaysApply=always_apply,
                        )
                    except ValidationError as exc:
                        raise _validation_error(item.source, exc) from exc
                    overrides.setdefault("cursor", {})[rule_id] = override

    project_name = " ".join(root.name.splitlines()).strip() or "imported-rules"
    try:
        config = RuleConfig(
            version=1,
            project=Project(name=project_name),
            targets=targets,
            rules=rules,
            overrides=overrides,
        )
    except ValidationError as exc:
        raise _validation_error(root / DEFAULT_SOURCE, exc) from exc
    validate_references(config)
    data = config.model_dump(
        mode="json",
        by_alias=True,
        exclude_none=True,
        exclude_defaults=True,
    )
    data["targets"] = targets
    content = yaml.dump(
        data, Dumper=_ImportDumper, sort_keys=False, allow_unicode=True, width=100
    )
    return root / DEFAULT_SOURCE, content
