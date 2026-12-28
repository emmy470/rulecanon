"""Read-only, deterministic lint and drift diagnostics."""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from itertools import combinations
from math import ceil
from typing import get_args

from rulecanon.config import ConfigError, Source
from rulecanon.generation import PlannedFile, compare_file
from rulecanon.lint_patterns import claims, risky_categories
from rulecanon.models import LintRule, Rule, Severity, StaticRule, TargetName
from rulecanon.scopes import is_global_scope, scopes_overlap
from rulecanon.targets import TARGETS

STATIC_RULES: tuple[StaticRule, ...] = get_args(StaticRule)
ALL_RULES: tuple[LintRule, ...] = ("drift", *STATIC_RULES)
DEFAULT_SEVERITIES: dict[LintRule, Severity] = {
    "drift": "error",
    "conflict": "warn",
    "scope_conflict": "warn",
    "duplicate": "warn",
    "dangerous": "error",
    "hidden_char": "error",
    "bloat": "warn",
}
_HIDDEN = re.compile(r"[\u061c\u200b-\u200f\u202a-\u202e\u2060\u2066-\u2069\ufeff]")
_WORD = re.compile(r"[\u3400-\u9fff]|[^\W\u3400-\u9fff]+")


@dataclass(frozen=True)
class Finding:
    rule: LintRule
    severity: Severity
    path: str
    message: str
    line: int | None = None

    @property
    def location(self) -> str:
        return f"{self.path}:{self.line}" if self.line is not None else self.path


@dataclass(frozen=True)
class _RuleText:
    rule: Rule
    body: str
    tools: frozenset[TargetName]
    line: int | None


def select_rules(value: str | None, default: Sequence[LintRule]) -> list[LintRule]:
    if value is None:
        return list(default)
    by_name = {name: name for name in ALL_RULES}
    selected: list[LintRule] = []
    for entry in value.split(","):
        name = entry.strip()
        if name not in by_name:
            raise ConfigError(
                f"unknown lint rule {name!r}; choose from {', '.join(ALL_RULES)}"
            )
        code = by_name[name]
        if code not in selected:
            selected.append(code)
    return selected


def is_blocking(item: Finding, fail_on: Collection[LintRule]) -> bool:
    return (
        item.severity == "error"
        or item.rule in fail_on
        or (item.rule == "scope_conflict" and "conflict" in fail_on)
    )


def blocking(findings: Sequence[Finding], fail_on: Collection[LintRule]) -> bool:
    return any(is_blocking(item, fail_on) for item in findings)


def _rule_texts(source: Source) -> list[_RuleText]:
    texts: list[_RuleText] = []
    for index, rule in enumerate(source.config.rules):
        tools: set[TargetName] = set(TARGETS)
        if "*" not in rule.applies_to:
            tools = {name for name in rule.applies_to if name != "*"}
        for target in sorted(tools):
            override = source.config.overrides.get(target, {}).get(rule.id)
            if isinstance(override, str):
                line = source.lines.get(("overrides", target, rule.id))
                texts.append(_RuleText(rule, override, frozenset({target}), line))
                tools.remove(target)
        line = source.lines.get(("rules", index, "body"))
        texts.append(_RuleText(rule, rule.body, frozenset(tools), line))
    return texts


def _at(
    source: Source,
    code: StaticRule,
    message: str,
    *,
    line: int | None = None,
    path: str | None = None,
) -> Finding:
    severity = source.config.lint.severity.get(code, DEFAULT_SEVERITIES[code])
    return Finding(
        code, severity, source.path.name if path is None else path, message, line
    )


def _rule_findings(source: Source, rules: Collection[LintRule]) -> list[Finding]:
    result: list[Finding] = []
    texts = _rule_texts(source)
    if "dangerous" in rules:
        for text in texts:
            for category in sorted(risky_categories(text.body)):
                result.append(
                    _at(
                        source,
                        "dangerous",
                        f"Rule {text.rule.id}: {category}.",
                        line=text.line,
                    )
                )
    compare_claims = "conflict" in rules or "scope_conflict" in rules
    compare_duplicates = "duplicate" in rules
    if not compare_claims and not compare_duplicates:
        return result
    statements = [claims(text.body) for text in texts] if compare_claims else []
    if "conflict" in rules:
        for text, statement in zip(texts, statements, strict=True):
            if text.tools and any(
                len(polarities) > 1 for polarities in statement.values()
            ):
                result.append(
                    _at(
                        source,
                        "conflict",
                        f"Rule {text.rule.id} gives opposing instructions.",
                        line=text.line,
                    )
                )
    words = (
        [set(_WORD.findall(text.body.casefold())) for text in texts]
        if compare_duplicates
        else []
    )
    reported: set[tuple[StaticRule, str, str]] = set()
    for left_id, right_id in combinations(range(len(texts)), 2):
        left, right = texts[left_id], texts[right_id]
        a, b = left.rule, right.rule
        if a.id == b.id or not left.tools & right.tools:
            continue
        if not scopes_overlap(a.scope, b.scope):
            continue
        both_scoped = not is_global_scope(a.scope) and not is_global_scope(b.scope)
        names = tuple(sorted((a.id, b.id)))
        label = f"Rules {names[0]} and {names[1]}"
        if compare_claims:
            first, second = statements[left_id], statements[right_id]
            opposing = any(
                any(x != y for x in first[key] for y in second[key])
                for key in first.keys() & second.keys()
            )
            if opposing:
                code: StaticRule = (
                    "scope_conflict"
                    if both_scoped and a.priority == b.priority
                    else "conflict"
                )
                identity = (code, names[0], names[1])
                if code not in rules and code == "scope_conflict":
                    code = "conflict"
                    identity = (code, names[0], names[1])
                if code in rules and identity not in reported:
                    reported.add(identity)
                    result.append(
                        _at(
                            source,
                            code,
                            f"{label} give opposing instructions.",
                            line=right.line,
                        )
                    )
                continue
        if compare_duplicates:
            first_words, second_words = words[left_id], words[right_id]
            union = first_words | second_words
            identity = ("duplicate", names[0], names[1])
            if (
                union
                and len(first_words & second_words) / len(union) >= 0.8
                and identity not in reported
            ):
                reported.add(identity)
                result.append(
                    _at(
                        source,
                        "duplicate",
                        f"{label} are very similar.",
                        line=right.line,
                    )
                )
    return result


def _hidden_findings(source: Source, path: str, text: str) -> list[Finding]:
    findings = []
    for line_number, line in enumerate(text.split("\n"), 1):
        codes = sorted({f"U+{ord(char):04X}" for char in _HIDDEN.findall(line)})
        if codes:
            findings.append(
                _at(
                    source,
                    "hidden_char",
                    f"Contains {', '.join(codes)}.",
                    path=path,
                    line=line_number,
                )
            )
    return findings


def _hidden_source(source: Source) -> list[Finding]:
    findings = _hidden_findings(source, source.path.name, source.text)
    raw_codes = set(_HIDDEN.findall(source.text))
    data = source.config.model_dump(mode="json", by_alias=True)

    def visit(value: object, field: tuple[str | int, ...] = ()) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                visit(child, (*field, key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, (*field, index))
        elif isinstance(value, str):
            chars = set(_HIDDEN.findall(value)) - raw_codes
            if chars:
                codes = ", ".join(f"U+{ord(char):04X}" for char in sorted(chars))
                findings.append(
                    _at(
                        source,
                        "hidden_char",
                        f"Contains {codes} after YAML decoding.",
                        line=source.lines.get(field),
                    )
                )

    visit(data)
    return findings


def inspect(
    source: Source, planned: Sequence[PlannedFile], rules: Collection[LintRule]
) -> list[Finding]:
    findings = _rule_findings(source, rules)
    if "hidden_char" in rules:
        findings.extend(_hidden_source(source))
    for item in planned:
        path = item.artifact.path.as_posix()
        current = item.read()
        if "drift" in rules and (drift := compare_file(item, current)) is not None:
            findings.append(
                Finding("drift", "error", path, f"Generated file is {drift.status}.")
            )
        if current is not None and "hidden_char" in rules:
            findings.extend(_hidden_findings(source, path, current))
        if "bloat" in rules:
            count = ceil(max(len(item.artifact.content), len(current or "")) / 3.2)
            limit = source.config.lint.token_limit
            if count > limit:
                findings.append(
                    _at(
                        source,
                        "bloat",
                        f"Estimated {count} tokens (limit {limit}).",
                        path=path,
                    )
                )
    return sorted(
        set(findings),
        key=lambda item: (item.path, item.line or 0, item.rule, item.message),
    )
