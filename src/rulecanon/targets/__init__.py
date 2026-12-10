"""Registry of supported target formats."""

from rulecanon.models import TargetName
from rulecanon.targets.base import MarkdownAdapter, TargetAdapter
from rulecanon.targets.native import (
    AiderAdapter,
    CursorAdapter,
    StructuredAdapter,
    WindsurfAdapter,
)

TARGETS: dict[TargetName, TargetAdapter] = {
    "agents": MarkdownAdapter("agents", "AGENTS.md"),
    "claude": MarkdownAdapter("claude", "CLAUDE.md"),
    "cursor": CursorAdapter(),
    "copilot": MarkdownAdapter("copilot", ".github/copilot-instructions.md"),
    "gemini": MarkdownAdapter("gemini", "GEMINI.md"),
    "windsurf": WindsurfAdapter(),
    "aider": AiderAdapter(),
    "agents-yaml": StructuredAdapter(),
}
