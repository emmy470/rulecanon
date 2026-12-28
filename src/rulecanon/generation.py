"""Compute expected files once for generation and read-only inspection."""

import os
import stat
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from difflib import unified_diff
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile

from rulecanon.config import ConfigError, Source
from rulecanon.targets import TARGETS
from rulecanon.targets.base import Artifact, owns_content


@dataclass(frozen=True)
class PlannedFile:
    artifact: Artifact
    destination: Path
    obsolete: bool = False

    def read(self, *, errors: str = "strict") -> str | None:
        try:
            with self.destination.open(
                encoding="utf-8", errors=errors, newline=""
            ) as stream:
                return stream.read()
        except FileNotFoundError:
            return None
        except (OSError, UnicodeError) as exc:
            raise ConfigError(f"{self.artifact.path}: cannot read as UTF-8") from exc


@dataclass(frozen=True)
class Drift:
    path: PurePosixPath
    status: str
    diff: str


def plan_files(
    source: Source,
    out_dir: Path | None = None,
    target: str | Collection[str] | None = None,
) -> list[PlannedFile]:
    """Limit rendering and obsolete-file discovery to the same target scope."""
    selected = (target,) if isinstance(target, str) else target
    if selected is not None:
        if not selected:
            raise ConfigError("select at least one target")
        for name in selected:
            if name not in source.config.targets:
                raise ConfigError(f"target {name!r} is not configured in agents.yaml")
    try:
        return _plan_files(source, out_dir, selected)
    except (OSError, RuntimeError) as exc:
        raise ConfigError(
            f"{out_dir or source.path.parent}: cannot resolve output paths"
        ) from exc


def _plan_files(
    source: Source, out_dir: Path | None, selected: Collection[str] | None
) -> list[PlannedFile]:
    root = (out_dir or source.path.parent).resolve()
    if root.exists() and not root.is_dir():
        raise ConfigError(f"{root}: output location is not a directory")
    source_path = source.path.resolve()
    source_key = source_path.as_posix().casefold()
    planned: list[PlannedFile] = []
    destinations: set[str] = set()
    for name in source.config.targets:
        if selected is not None and name not in selected:
            continue
        adapter = TARGETS.get(name)
        if adapter is None:
            raise ConfigError(f"target {name!r} is not supported by this version")
        for artifact in adapter.render(source.config):
            destination = root.joinpath(*artifact.path.parts)
            resolved = destination.resolve()
            key = resolved.as_posix().casefold()
            if destination != resolved or not resolved.is_relative_to(root):
                raise ConfigError(
                    f"{artifact.path}: output path must not traverse a link"
                )
            if key == source_key or (
                resolved.exists() and resolved.samefile(source_path)
            ):
                raise ConfigError(
                    f"{artifact.path}: output would overwrite the rule source"
                )
            if key in destinations:
                raise ConfigError(
                    f"{artifact.path}: multiple targets use the same output path"
                )
            destinations.add(key)
            planned.append(PlannedFile(artifact, destination))

    for name, adapter in TARGETS.items():
        if selected is not None and name not in selected:
            continue
        candidates = (
            path for pattern in adapter.managed_patterns for path in root.glob(pattern)
        )
        for candidate in candidates:
            resolved = candidate.resolve()
            if candidate != resolved or not resolved.is_file():
                continue
            key = resolved.as_posix().casefold()
            if (
                key in destinations
                or key == source_key
                or resolved.samefile(source_path)
            ):
                continue
            relative = PurePosixPath(candidate.relative_to(root).as_posix())
            obsolete = PlannedFile(Artifact(relative, ""), candidate, obsolete=True)
            if owns_content(obsolete.read(errors="replace") or ""):
                planned.append(obsolete)
                destinations.add(key)
    return sorted(planned, key=lambda item: item.artifact.path.as_posix())


def normalized_lines(content: str) -> list[str]:
    lines = [
        line.rstrip(" \t")
        for line in content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def compare_file(
    file: PlannedFile, current: str | None, *, preview: bool = False
) -> Drift | None:
    expected_lines = normalized_lines(file.artifact.content)
    actual_lines = normalized_lines(current or "")
    if file.obsolete:
        if current is None:
            return None
        status = "obsolete"
    elif current is None:
        status = "missing"
    elif actual_lines == expected_lines:
        return None
    else:
        status = "changed"
    path = file.artifact.path
    diff = ""
    if preview:
        diff = "\n".join(
            unified_diff(
                actual_lines,
                expected_lines,
                fromfile="/dev/null" if current is None else f"a/{path}",
                tofile="/dev/null" if file.obsolete else f"b/{path}",
                lineterm="",
            )
        )
    return Drift(path=path, status=status, diff=diff)


def find_drift(planned: Sequence[PlannedFile], *, preview: bool = False) -> list[Drift]:
    return [
        drift
        for file in planned
        if (drift := compare_file(file, file.read(), preview=preview)) is not None
    ]


def write_files(
    planned: Sequence[PlannedFile], *, force: bool = False
) -> list[PurePosixPath]:
    updates: list[PlannedFile] = []
    for file in planned:
        current = file.read()
        if file.obsolete:
            if current is not None:
                raise ConfigError(
                    f"{file.artifact.path}: obsolete generated file; "
                    "review and remove it"
                )
            continue
        if current == file.artifact.content:
            continue
        if current is not None and not owns_content(current) and not force:
            raise ConfigError(
                f"{file.artifact.path}: unmanaged file; review the diff or use --force"
            )
        updates.append(file)

    for file in updates:
        try:
            _write_file(file)
        except OSError as exc:
            raise ConfigError(
                f"{file.artifact.path}: could not write generated output"
            ) from exc
    return [file.artifact.path for file in updates]


def _write_file(file: PlannedFile) -> None:
    destination = file.destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        mode = stat.S_IMODE(destination.stat().st_mode)
    except FileNotFoundError:
        mode = 0o644
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(file.artifact.content.encode("utf-8"))
        os.chmod(temporary, mode)
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
