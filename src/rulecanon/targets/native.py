"""Multi-file and structured target formats."""

from collections.abc import Sequence
from pathlib import PurePosixPath

import yaml

from rulecanon.models import CursorOverride, RuleConfig, TargetName
from rulecanon.targets.base import (
    MARKDOWN_HEADER,
    YAML_HEADER,
    Artifact,
    applicable_rules,
    markdown_document,
    selected_body,
)


def dump_yaml(data: object) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)


def frontmatter(attributes: dict[str, object], markdown: str) -> str:
    return f"---\n{dump_yaml(attributes)}---\n{markdown}"


class CursorAdapter:
    name: TargetName = "cursor"
    default_path = ".cursor/rules/*.mdc"
    managed_patterns = (".cursor/rules/rulecanon-*.mdc",)

    def render(self, config: RuleConfig) -> Sequence[Artifact]:
        directory = PurePosixPath(".cursor/rules")
        context = config.model_copy(update={"rules": []})
        project = frontmatter(
            {"alwaysApply": True}, markdown_document(context, self.name)
        )
        artifacts = [Artifact(directory / "rulecanon-project.mdc", project)]
        for rule in applicable_rules(config, self.name):
            override = config.overrides.get(self.name, {}).get(rule.id)
            always_apply = rule.scope == "**/*"
            description = rule.title
            if isinstance(override, CursorOverride):
                if override.always_apply is not None:
                    always_apply = override.always_apply
                description = override.description or description
            attributes: dict[str, object] = {"description": description}
            if not always_apply and rule.scope != "**/*":
                attributes["globs"] = rule.scope
            attributes["alwaysApply"] = always_apply
            body = selected_body(config, self.name, rule).strip("\r\n")
            markdown = f"{MARKDOWN_HEADER}\n\n# {rule.title}\n\n{body}\n"
            artifacts.append(
                Artifact(
                    directory / f"rulecanon-rule-{rule.id}.mdc",
                    frontmatter(attributes, markdown),
                )
            )
        return artifacts


class WindsurfAdapter:
    name: TargetName = "windsurf"
    default_path = ".windsurf/rules/rulecanon.md"
    managed_patterns = (default_path,)

    def render(self, config: RuleConfig) -> Sequence[Artifact]:
        markdown = markdown_document(config, self.name)
        return [
            Artifact(
                PurePosixPath(self.default_path),
                frontmatter({"trigger": "always_on"}, markdown),
            )
        ]


class ContinueAdapter:
    name: TargetName = "continue"
    default_path = ".continue/rules/rulecanon.md"
    managed_patterns = (default_path,)

    def render(self, config: RuleConfig) -> Sequence[Artifact]:
        markdown = markdown_document(config, self.name)
        return [
            Artifact(
                PurePosixPath(self.default_path),
                frontmatter(
                    {
                        "description": f"{config.project.name} project rules",
                        "alwaysApply": True,
                    },
                    markdown,
                ),
            )
        ]


class AiderAdapter:
    name: TargetName = "aider"
    default_path = ".aider.conf.yml"
    conventions_path = "RULECANON.CONVENTIONS.md"
    managed_patterns = (default_path, conventions_path)

    def render(self, config: RuleConfig) -> Sequence[Artifact]:
        conventions = self.conventions_path
        settings = f"{YAML_HEADER}\n{dump_yaml({'read': [conventions]})}"
        return [
            Artifact(PurePosixPath(self.default_path), settings),
            Artifact(PurePosixPath(conventions), markdown_document(config, self.name)),
        ]


class StructuredAdapter:
    name: TargetName = "agents-yaml"
    default_path = "AGENTS.generated.yaml"
    managed_patterns = (default_path,)

    def render(self, config: RuleConfig) -> Sequence[Artifact]:
        data = config.model_dump(mode="json", by_alias=True, exclude_none=True)
        data["rules"] = sorted(
            data["rules"], key=lambda rule: (rule["priority"], rule["id"])
        )
        return [
            Artifact(
                PurePosixPath(self.default_path), f"{YAML_HEADER}\n{dump_yaml(data)}"
            )
        ]
