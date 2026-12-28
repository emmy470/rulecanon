"""Render diagnostic metadata without rule bodies, diffs, or matched strings."""

import json
import re
from collections.abc import Collection, Sequence
from html import escape

from rulecanon.checks import Finding, is_blocking
from rulecanon.models import LintRule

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


def json_report(
    findings: Sequence[Finding],
    fail_on: Collection[LintRule],
    *,
    input_error: bool = False,
) -> str:
    """Render the v1 contract using only public diagnostic fields."""
    entries = []
    counts = {"total": len(findings), "error": 0, "warn": 0, "blocking": 0}
    for item in findings:
        blocks = is_blocking(item, fail_on)
        counts[item.severity] += 1
        counts["blocking"] += int(blocks)
        entries.append(
            {
                "rule": item.rule,
                "severity": item.severity,
                "path": visible(item.path),
                "line": item.line,
                "message": visible(item.message),
                "blocking": blocks,
            }
        )
    return json.dumps(
        {
            "schema_version": 1,
            "blocking": input_error or counts["blocking"] > 0,
            "counts": counts,
            "findings": entries,
            "error": "invalid_input" if input_error else None,
        },
        indent=2,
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
