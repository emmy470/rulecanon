"""Load a UTF-8 rule source without executing rule content."""

from collections.abc import Hashable
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from rulecanon.models import CursorOverride, RuleConfig

DEFAULT_SOURCE = Path("agents.yaml")


class ConfigError(Exception):
    """Invalid rule source or output location; the CLI reports exit status 2."""


class RuleLoader(yaml.SafeLoader):
    """Reject ambiguous mapping keys and aliases in a rule manifest."""

    def compose_node(self, parent: Node | None, index: int) -> Node | None:
        if self.check_event(AliasEvent):
            raise ConfigError("YAML aliases are not supported")
        node = super().compose_node(parent, index)
        if isinstance(node, ScalarNode) and node.style == '"':
            # Escaped surrogates can survive YAML decoding but break UTF-8 output.
            node.value.encode("utf-8")
        return node

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[Hashable, object]:
        mapping: dict[Hashable, object] = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ConfigError(
                    f"line {key_node.start_mark.line + 1}: expected a text key"
                )
            if key in mapping:
                raise ConfigError(
                    f"line {key_node.start_mark.line + 1}: duplicate YAML key"
                )
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping


@dataclass(frozen=True)
class Source:
    path: Path
    text: str
    config: RuleConfig
    lines: dict[tuple[str | int, ...], int]


def _index_lines(
    node: Node, prefix: tuple[str | int, ...], lines: dict[tuple[str | int, ...], int]
) -> None:
    if isinstance(node, MappingNode):
        for key, value in node.value:
            if isinstance(key, ScalarNode):
                field = (*prefix, key.value)
                lines[field] = key.start_mark.line + 1
                _index_lines(value, field, lines)
    elif isinstance(node, SequenceNode):
        for index, item in enumerate(node.value):
            _index_lines(item, (*prefix, index), lines)


def _read_yaml(text: str) -> tuple[object, dict[tuple[str | int, ...], int]]:
    loader = RuleLoader(text)
    try:
        node = loader.get_single_node()
        lines: dict[tuple[str | int, ...], int] = {}
        if node is None:
            return None, lines
        data: object = loader.construct_document(node)
    except (ValueError, OverflowError, LookupError, AttributeError) as exc:
        # PyYAML also raises built-in exceptions for invalid dates and typed scalars.
        raise ConfigError("invalid YAML") from exc
    finally:
        loader.dispose()
    _index_lines(node, (), lines)
    return data, lines


def validate_references(config: RuleConfig) -> None:
    seen: set[str] = set()
    for index, rule in enumerate(config.rules):
        if rule.id in seen:
            raise ConfigError(f"rules.{index}.id: duplicate rule id {rule.id!r}")
        seen.add(rule.id)
    for target, overrides in config.overrides.items():
        for rule_id, override in overrides.items():
            field = f"overrides.{target}.{rule_id}"
            if rule_id not in seen:
                raise ConfigError(f"{field}: unknown rule id")
            if isinstance(override, CursorOverride) and target != "cursor":
                raise ConfigError(f"{field}: only Cursor supports mapping overrides")
            if isinstance(override, str) and not override.strip():
                raise ConfigError(f"{field}: override body must contain text")


def load_source(path: Path = DEFAULT_SOURCE) -> Source:
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            text = stream.read()
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"{path}: could not read a UTF-8 rule source") from exc
    return parse_source(text, path)


def parse_source(text: str, path: Path) -> Source:
    """Validate a rule source in memory; the path labels the diagnostics."""
    try:
        data, lines = _read_yaml(text)
        config = RuleConfig.model_validate(data)
        validate_references(config)
    except ValidationError as exc:
        fields = []
        for error in exc.errors(
            include_url=False, include_context=False, include_input=False
        ):
            field = ".".join(str(part) for part in error["loc"]) or "document"
            fields.append(f"{field}: {error['msg']}")
        raise ConfigError(f"{path}:\n" + "\n".join(fields)) from exc
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        location = f":{mark.line + 1}:{mark.column + 1}" if mark is not None else ""
        raise ConfigError(f"{path}{location}: invalid YAML") from exc
    except (yaml.YAMLError, RecursionError) as exc:
        raise ConfigError(f"{path}: invalid or excessively nested YAML") from exc
    except ConfigError as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    return Source(path=path, text=text, config=config, lines=lines)
