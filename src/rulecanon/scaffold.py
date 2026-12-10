"""Create a starting rule source only when the destination does not exist."""

from pathlib import Path

from pydantic import ValidationError

from rulecanon.config import ConfigError
from rulecanon.models import DEFAULT_TARGETS, Project, Rule, RuleConfig
from rulecanon.targets import TARGETS
from rulecanon.targets.native import dump_yaml


def initialize_source(path: Path, targets: str | None) -> None:
    names = (
        list(DEFAULT_TARGETS)
        if targets is None
        else [name.strip() for name in targets.split(",")]
    )
    invalid = [name for name in names if name not in TARGETS]
    if invalid:
        raise ConfigError(
            f"unknown target {invalid[0]!r}; choose from {', '.join(TARGETS)}"
        )
    if len(set(names)) != len(names):
        raise ConfigError("targets must be unique")
    project_name = path.resolve().parent.name or "my-project"
    try:
        config = RuleConfig.model_validate(
            {
                "version": 1,
                "project": Project(name=project_name),
                "targets": names,
                "rules": [
                    Rule(
                        id="run-tests",
                        title="Run tests",
                        body="Run the project's tests before committing.",
                    )
                ],
            }
        )
    except ValidationError as exc:
        raise ConfigError("invalid project directory name for the scaffold") from exc
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(
                dump_yaml(
                    config.model_dump(
                        mode="json", exclude_none=True, exclude_defaults=True
                    )
                )
            )
    except FileExistsError as exc:
        raise ConfigError(f"{path}: rule source already exists") from exc
    except OSError as exc:
        raise ConfigError(f"{path}: could not create the rule source") from exc
