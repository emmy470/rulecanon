"""Conservative intersection checks for repository-relative glob scopes."""

from dataclasses import dataclass

_MAX_CODE_POINT = 0x10FFFF
_SLASH = ord("/")
_ALLOWED_CHARACTERS: tuple[tuple[int, int], ...] = (
    (1, _SLASH - 1),
    (_SLASH + 1, _MAX_CODE_POINT),
)

_Intervals = tuple[tuple[int, int], ...]


@dataclass(frozen=True)
class _Star:
    pass


@dataclass(frozen=True)
class _Character:
    intervals: _Intervals


_Atom = _Star | _Character


@dataclass(frozen=True)
class _Segment:
    atoms: tuple[_Atom, ...]


@dataclass(frozen=True)
class _WildcardSegment:
    """A segment with unsupported glob syntax; treated conservatively as any."""


@dataclass(frozen=True)
class _GlobStar:
    """A whole `**` segment matching zero or more path segments."""


_PathToken = _Segment | _WildcardSegment | _GlobStar


def _normalize(ranges: list[tuple[int, int]]) -> _Intervals:
    clamped = sorted(
        (max(start, 0), min(end, _MAX_CODE_POINT))
        for start, end in ranges
        if start <= end and end >= 0 and start <= _MAX_CODE_POINT
    )
    merged: list[list[int]] = []
    for start, end in clamped:
        if merged and start <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return tuple((start, end) for start, end in merged)


def _intersect(left: _Intervals, right: _Intervals) -> _Intervals:
    result: list[tuple[int, int]] = []
    left_index = 0
    right_index = 0
    while left_index < len(left) and right_index < len(right):
        left_start, left_end = left[left_index]
        right_start, right_end = right[right_index]
        start = max(left_start, right_start)
        end = min(left_end, right_end)
        if start <= end:
            result.append((start, end))
        if left_end < right_end:
            left_index += 1
        else:
            right_index += 1
    return tuple(result)


def _subtract(left: _Intervals, right: _Intervals) -> _Intervals:
    result: list[tuple[int, int]] = []
    for left_start, left_end in left:
        cursor = left_start
        for right_start, right_end in right:
            if right_end < cursor:
                continue
            if right_start > left_end:
                break
            if right_start > cursor:
                result.append((cursor, min(left_end, right_start - 1)))
            cursor = max(cursor, right_end + 1)
            if cursor > left_end:
                break
        if cursor <= left_end:
            result.append((cursor, left_end))
    return tuple(result)


def _allowed(ranges: list[tuple[int, int]]) -> _Intervals:
    return _intersect(_normalize(ranges), _ALLOWED_CHARACTERS)


def _character_class(segment: str, start: int) -> tuple[_Intervals, int] | None:
    index = start + 1
    negated = False
    if index < len(segment) and segment[index] in "!^":
        negated = True
        index += 1

    ranges: list[tuple[int, int]] = []
    first = True
    closed = False
    while index < len(segment):
        char = segment[index]
        if char == "]" and not first:
            closed = True
            index += 1
            break
        first = False
        if char == "[" and index + 1 < len(segment) and segment[index + 1] in ":.":
            # POSIX classes and collating symbols are richer than our model.
            return None
        if (
            index + 2 < len(segment)
            and segment[index + 1] == "-"
            and segment[index + 2] != "]"
        ):
            end = segment[index + 2]
            if ord(char) > ord(end):
                return None
            ranges.append((ord(char), ord(end)))
            index += 3
            continue
        ranges.append((ord(char), ord(char)))
        index += 1

    if not closed:
        return None
    included = _allowed(ranges)
    return (_subtract(_ALLOWED_CHARACTERS, included) if negated else included, index)


def _segment_atoms(segment: str) -> tuple[_Atom, ...] | None:
    if not segment or any(char in segment for char in "{}\\"):
        return None
    atoms: list[_Atom] = []
    index = 0
    while index < len(segment):
        char = segment[index]
        if char == "*":
            atoms.append(_Star())
            index += 1
        elif char == "?":
            atoms.append(_Character(_ALLOWED_CHARACTERS))
            index += 1
        elif char == "[":
            parsed = _character_class(segment, index)
            if parsed is None:
                return None
            ranges, index = parsed
            atoms.append(_Character(ranges))
        else:
            code_point = ord(char)
            if code_point == 0 or code_point == _SLASH:
                return None
            atoms.append(_Character(((code_point, code_point),)))
            index += 1
    return tuple(atoms)


def _parse_glob(pattern: str) -> tuple[_PathToken, ...] | None:
    if not pattern:
        return None
    segments = pattern.split("/")
    if any(not segment for segment in segments):
        return None
    tokens: list[_PathToken] = []
    for segment in segments:
        if segment == "**":
            tokens.append(_GlobStar())
            continue
        atoms = _segment_atoms(segment)
        tokens.append(_WildcardSegment() if atoms is None else _Segment(atoms))
    return tuple(tokens)


def _segment_matchable(segment: _Segment) -> bool:
    return all(atom.intervals for atom in segment.atoms if isinstance(atom, _Character))


def _token_matchable(token: _PathToken) -> bool:
    if isinstance(token, _Segment):
        return _segment_matchable(token)
    return not isinstance(token, _GlobStar)


def _segment_overlap(left: tuple[_Atom, ...], right: tuple[_Atom, ...]) -> bool:
    stack = [(0, 0, False)]
    seen: set[tuple[int, int, bool]] = set()
    while stack:
        left_index, right_index, consumed = stack.pop()
        state = (left_index, right_index, consumed)
        if state in seen:
            continue
        seen.add(state)
        if left_index == len(left) and right_index == len(right):
            if consumed:
                return True
            continue

        left_star = left_index < len(left) and isinstance(left[left_index], _Star)
        right_star = right_index < len(right) and isinstance(right[right_index], _Star)
        if left_star:
            stack.append((left_index + 1, right_index, consumed))
        if right_star:
            stack.append((left_index, right_index + 1, consumed))
        if left_index == len(left) or right_index == len(right):
            continue

        if left_star and right_star:
            stack.append((left_index, right_index, True))
        elif left_star:
            right_atom = right[right_index]
            if isinstance(right_atom, _Character) and right_atom.intervals:
                stack.append((left_index, right_index + 1, True))
        elif right_star:
            left_atom = left[left_index]
            if isinstance(left_atom, _Character) and left_atom.intervals:
                stack.append((left_index + 1, right_index, True))
        else:
            left_atom = left[left_index]
            right_atom = right[right_index]
            if (
                isinstance(left_atom, _Character)
                and isinstance(right_atom, _Character)
                and _intersect(left_atom.intervals, right_atom.intervals)
            ):
                stack.append((left_index + 1, right_index + 1, True))
    return False


def _tokens_overlap(left: _PathToken, right: _PathToken) -> bool:
    if isinstance(left, _WildcardSegment):
        return _token_matchable(right)
    if isinstance(right, _WildcardSegment):
        return _token_matchable(left)
    if isinstance(left, _Segment) and isinstance(right, _Segment):
        return _segment_overlap(left.atoms, right.atoms)
    return False


def scopes_overlap(left: str, right: str) -> bool:
    """Return whether two relative globs can match a common file path.

    Supported syntax includes whole-segment ``**``, ``*``, ``?``, and
    character classes. Unsupported or malformed patterns fall back to a
    conservative overlap so a conflict is not silently missed.
    """
    left_tokens = _parse_glob(left)
    right_tokens = _parse_glob(right)
    if left_tokens is None or right_tokens is None:
        return True

    stack = [(0, 0, False)]
    seen: set[tuple[int, int, bool]] = set()
    while stack:
        left_index, right_index, consumed = stack.pop()
        state = (left_index, right_index, consumed)
        if state in seen:
            continue
        seen.add(state)
        if left_index == len(left_tokens) and right_index == len(right_tokens):
            if consumed:
                return True
            continue

        left_star = left_index < len(left_tokens) and isinstance(
            left_tokens[left_index], _GlobStar
        )
        right_star = right_index < len(right_tokens) and isinstance(
            right_tokens[right_index], _GlobStar
        )
        if left_star:
            stack.append((left_index + 1, right_index, consumed))
        if right_star:
            stack.append((left_index, right_index + 1, consumed))
        if left_index == len(left_tokens) or right_index == len(right_tokens):
            continue

        if left_star and right_star:
            stack.append((left_index, right_index, True))
        elif left_star:
            if _token_matchable(right_tokens[right_index]):
                stack.append((left_index, right_index + 1, True))
        elif right_star:
            if _token_matchable(left_tokens[left_index]):
                stack.append((left_index + 1, right_index, True))
        elif _tokens_overlap(left_tokens[left_index], right_tokens[right_index]):
            stack.append((left_index + 1, right_index + 1, True))
    return False


def is_global_scope(scope: str) -> bool:
    """Return whether a scope applies to every repository file path."""
    return scope in {"**/*", "**"}
