"""Version 1 of the rule source schema."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

TargetName = Literal[
    "agents",
    "claude",
    "cursor",
    "copilot",
    "cline",
    "roo",
    "continue",
    "amazonq",
    "gemini",
    "windsurf",
    "aider",
    "agents-yaml",
]
Applicability = TargetName | Literal["*"]
DEFAULT_TARGETS: tuple[TargetName, ...] = ("agents", "claude")
Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\r\n]+$")
]
RuleId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9_-]*$"),
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Project(StrictModel):
    name: Label
    description: str = ""


class Defaults(StrictModel):
    language: Label | None = None
    tone: Label | None = None
    commit: Label | None = None


class CursorOverride(StrictModel):
    description: Label | None = None
    always_apply: bool | None = Field(default=None, alias="alwaysApply")


class Rule(StrictModel):
    id: RuleId
    title: Label
    body: str
    priority: int = 100
    scope: Label = "**/*"
    applies_to: list[Applicability] = Field(default=["*"], min_length=1)

    @field_validator("body")
    @classmethod
    def nonblank_body(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("body must contain text")
        return value

    @field_validator("scope")
    @classmethod
    def relative_scope(cls, value: str) -> str:
        if value.startswith("/") or "\\" in value or ":" in value:
            raise ValueError("scope must be a relative glob using forward slashes")
        if ".." in value.split("/"):
            raise ValueError("scope must stay within the repository")
        return value

    @field_validator("applies_to")
    @classmethod
    def unique_applicability(cls, values: list[Applicability]) -> list[Applicability]:
        if len(set(values)) != len(values) or ("*" in values and len(values) > 1):
            raise ValueError("use unique targets or a single '*'")
        return values


StaticRule = Literal[
    "conflict", "duplicate", "dangerous", "hidden_char", "bloat", "scope_conflict"
]
LintRule = StaticRule | Literal["drift"]
Severity = Literal["warn", "error"]


class LintSettings(StrictModel):
    fail_on: list[LintRule] = Field(default_factory=list)
    severity: dict[StaticRule, Severity] = Field(default_factory=dict)
    token_limit: int = Field(default=4000, gt=0)


class RuleConfig(StrictModel):
    version: int = Field(ge=1, le=1)
    lint: LintSettings = Field(default_factory=LintSettings)
    project: Project
    defaults: Defaults = Field(default_factory=Defaults)
    rules: list[Rule]
    targets: list[TargetName] = Field(
        default_factory=lambda: list(DEFAULT_TARGETS), min_length=1
    )
    overrides: dict[TargetName, dict[RuleId, str | CursorOverride]] = Field(
        default_factory=dict
    )

    @field_validator("targets")
    @classmethod
    def unique_targets(cls, values: list[TargetName]) -> list[TargetName]:
        if len(set(values)) != len(values):
            raise ValueError("targets must be unique")
        return values
