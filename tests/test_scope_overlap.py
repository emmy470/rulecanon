import pytest

from rulecanon.scopes import is_global_scope, scopes_overlap


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("src/**", "src/**", True),
        ("src/**", "src/api/**", True),
        ("src/**/*.py", "**/*.py", True),
        ("src/**/*.py", "src/*.py", True),
        ("src/**/*.py", "tests/**/*.py", False),
        ("src/**", "tests/**", False),
        ("src/*.py", "src/**/*.ts", False),
        ("src/*.py", "src/app.py", True),
        ("src/app?.py", "src/app1.py", True),
        ("src/app?.py", "src/app12.py", False),
        ("src/[ab].py", "src/[bc].py", True),
        ("src/[!ab].py", "src/[ab].py", False),
        ("src/[!ab].py", "src/c.py", True),
        ("src/[]a].py", "src/].py", True),
        ("docs/**/*.md", "docs/README.md", True),
        ("docs/*", "docs/README.md", True),
        ("docs/*", "docs/api/README.md", False),
        ("**/*", "src/main.py", True),
        ("**", "src/main.py", True),
        ("src/**", "src", True),
        ("src/*", "src", False),
        ("src/f*", "src/*bar", True),
        ("src/a?c", "src/b*c", False),
        ("src/[a-z].py", "src/[!a-z].py", False),
        ("src/**.py", "src/a.py", True),
        ("src/**.py", "src/a/b.py", False),
        ("src/{a,b}.py", "src/a.py", True),
        ("src/{a,b}.py", "tests/a.py", False),
        ("src/{a,b}.py", "src/{c,d}.py", True),
        ("src/[abc", "src/a.py", True),
        ("src/[z-a]", "src/a", True),
        ("src/[[:alpha:]]", "src/a", True),
        ("src/a\\.py", "src/a.py", True),
        ("src/A.py", "src/a.py", False),
        ("", "src/a.py", True),
        ("src//a.py", "src/a.py", True),
    ],
)
def test_scope_overlap_matrix(left: str, right: str, expected: bool) -> None:
    assert scopes_overlap(left, right) is expected
    assert scopes_overlap(right, left) is expected


def test_unmatchable_segment_does_not_overlap_globstar() -> None:
    all_allowed = f"[!{chr(1)}-{chr(46)}{chr(48)}-{chr(0x10FFFF)}]"
    assert scopes_overlap(f"src/{all_allowed}", "**") is False


@pytest.mark.parametrize(
    ("scope", "expected"),
    [("**/*", True), ("**", True), ("src/**", False), ("src/*.py", False)],
)
def test_global_scope_detection(scope: str, expected: bool) -> None:
    assert is_global_scope(scope) is expected
