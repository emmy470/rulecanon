"""Render diagnostic metadata without rule bodies, diffs, or matched strings."""

import re
from collections.abc import Sequence
from html import escape

from rulecanon.checks import Finding

_CONTROL = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060\u2066-\u2069\ufeff]"
)


def visible(text: str) -> str:
    """Keep report text on its own line and make controls visible."""
    return _CONTROL.sub(lambda match: f"\\u{ord(match[0]):04x}", text)


def text_report(findings: Sequence[Finding]) -> str:
    if not findings:
        return "No findings."
    return "\n".join(
        f"{visible(item.location)}: {item.severity} [{item.rule}] {item.message}"
        for item in findings
    )


def _cell(text: str) -> str:
    return escape(visible(text)).replace("|", "&#124;").replace("`", "&#96;")


def markdown_report(findings: Sequence[Finding], *, is_blocking: bool) -> str:
    title = "## rulecanon check"
    status = "Blocking findings" if is_blocking else "No blocking findings"
    if not findings:
        return f"{title}\n\nNo findings."
    lines = [
        title,
        "",
        f"**{status}.**",
        "",
        "| Location | Level | Rule | Finding |",
        "| --- | --- | --- | --- |",
    ]
    for item in findings:
        lines.append(
            f"| `{_cell(item.location)}` | {item.severity} | `{item.rule}` | "
            f"{_cell(item.message)} |"
        )
    return "\n".join(lines)


def markdown_error() -> str:
    return (
        "## rulecanon check\n\n"
        "**Configuration or input error.** Run `rulecanon check` locally for details."
    )
