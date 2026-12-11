"""Compare a locally available Git version of the rule source with the worktree."""

import os
import re
import subprocess
from pathlib import Path

from rulecanon.config import ConfigError, load_source, parse_source
from rulecanon.models import RuleConfig

_RULE_FIELDS = ("title", "body", "priority", "scope", "applies_to")
_CONFIG_FIELDS = ("project", "defaults", "targets", "lint")


def _git(directory: Path, *args: str, error: str) -> bytes:
    # Disable lazy object fetches and disallow transports on older Git as well.
    env = os.environ | {
        "GIT_ALLOW_PROTOCOL": "",
        "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        result = subprocess.run(
            ["git", "-C", str(directory), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=True,
            timeout=15,
            env=env,
        )
    except FileNotFoundError:
        raise ConfigError("Git executable not found in PATH") from None
    except subprocess.TimeoutExpired:
        raise ConfigError(f"{error}: local Git command timed out") from None
    except (OSError, subprocess.CalledProcessError):
        raise ConfigError(error) from None
    return result.stdout


def _relative_source(source: Path) -> tuple[Path, str]:
    error = "Rule history requires a Git worktree containing the rule source"
    try:
        directory = source.parent.resolve()
        top = _git(directory, "rev-parse", "--show-toplevel", error=error)
        root = Path(os.fsdecode(top.removesuffix(b"\n"))).resolve()
        relative = (directory / source.name).relative_to(root).as_posix()
    except (OSError, RuntimeError, ValueError):
        raise ConfigError(error) from None
    return root, relative


def _changes(before: RuleConfig, after: RuleConfig) -> list[str]:
    old_rules = {rule.id: rule for rule in before.rules}
    new_rules = {rule.id: rule for rule in after.rules}
    changes = []
    for rule_id in sorted(old_rules.keys() | new_rules.keys()):
        old_rule = old_rules.get(rule_id)
        new_rule = new_rules.get(rule_id)
        if old_rule is None:
            changes.append(f"Added rule: {rule_id}")
        elif new_rule is None:
            changes.append(f"Removed rule: {rule_id}")
        else:
            fields = [
                name
                for name in _RULE_FIELDS
                if getattr(old_rule, name) != getattr(new_rule, name)
            ]
            if fields:
                changes.append(f"Modified rule: {rule_id} ({', '.join(fields)})")

    for name in _CONFIG_FIELDS:
        if getattr(before, name) != getattr(after, name):
            changes.append(f"Modified config: {name}")
    for target in sorted(before.overrides.keys() | after.overrides.keys()):
        old_overrides = before.overrides.get(target, {})
        new_overrides = after.overrides.get(target, {})
        for rule_id in sorted(old_overrides.keys() | new_overrides.keys()):
            if rule_id not in old_overrides:
                action = "Added"
            elif rule_id not in new_overrides:
                action = "Removed"
            elif old_overrides[rule_id] != new_overrides[rule_id]:
                action = "Modified"
            else:
                continue
            changes.append(f"{action} override: {target}.{rule_id}")
    return changes


def compare_history(source: Path, base: str) -> tuple[str, list[str]]:
    """Return the resolved commit and field names, never rule source text."""
    current = load_source(source)
    root, relative = _relative_source(source)
    invalid_base = "Could not resolve --base to a local Git commit"
    revision = _git(
        root,
        "rev-parse",
        "--verify",
        "--end-of-options",
        f"{base}^{{commit}}",
        error=invalid_base,
    ).strip()
    if re.fullmatch(rb"[0-9a-f]{40}(?:[0-9a-f]{24})?", revision) is None:
        raise ConfigError(invalid_base)
    commit = revision.decode("ascii")
    label = f"{relative} at base {commit}"
    data = _git(
        root,
        "cat-file",
        "blob",
        f"{commit}:{relative}",
        error=f"{label}: no readable rule source in the local Git objects",
    )
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        raise ConfigError(f"{label}: expected a UTF-8 rule source") from None
    try:
        historical = parse_source(text, Path(relative))
    except ConfigError as exc:
        raise ConfigError(f"Invalid rule source at base {commit}: {exc}") from None
    return commit, _changes(historical.config, current.config)
