"""Registry of supported target formats."""

from rulecanon.models import TargetName
from rulecanon.targets.base import MarkdownAdapter, TargetAdapter
from rulecanon.targets.native import (
    AiderAdapter,
    ContinueAdapter,
    CursorAdapter,
    StructuredAdapter,
    WindsurfAdapter,
)

TARGETS: dict[TargetName, TargetAdapter] = {
    "agents": MarkdownAdapter("agents", "AGENTS.md"),
    "claude": MarkdownAdapter("claude", "CLAUDE.md"),
    "cursor": CursorAdapter(),
    "copilot": MarkdownAdapter("copilot", ".github/copilot-instructions.md"),
    "cline": MarkdownAdapter("cline", ".clinerules/rulecanon.md"),
    "roo": MarkdownAdapter("roo", ".roo/rules/rulecanon.md"),
    "continue": ContinueAdapter(),
    "amazonq": MarkdownAdapter("amazonq", ".amazonq/rules/rulecanon.md"),
    "gemini": MarkdownAdapter("gemini", "GEMINI.md"),
    "windsurf": WindsurfAdapter(),
    "aider": AiderAdapter(),
    "agents-yaml": StructuredAdapter(),
}
