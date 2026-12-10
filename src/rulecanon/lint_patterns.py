"""Conservative text signatures for the first release; no text is executed."""

import re

_CONFLICT_PREFIXES = {
    "always": ("obligation", True),
    "must": ("obligation", True),
    "required": ("obligation", True),
    "never": ("obligation", False),
    "must not": ("obligation", False),
    "do not": ("obligation", False),
    "optional": ("obligation", False),
    "enable": ("feature", True),
    "disable": ("feature", False),
    "allow": ("permission", True),
    "forbid": ("permission", False),
    "prohibit": ("permission", False),
    "必须": ("obligation", True),
    "始终": ("obligation", True),
    "不得": ("obligation", False),
    "绝不": ("obligation", False),
    "启用": ("feature", True),
    "禁用": ("feature", False),
    "允许": ("permission", True),
    "禁止": ("permission", False),
}
_PREFIX = re.compile(
    r"^(must[ _-]+not|do\s+not|always|never|must|required|optional|enable|disable|"
    r"allow|forbid|prohibit)(?:\s*:\s*|\s+)(.+)$"
)
_PREFIX_ZH = re.compile(r"^(必须|始终|不得|绝不|启用|禁用|允许|禁止)\s*[:：]?\s*(.+)$")
_REQUIRED = re.compile(r"^(.+?)\s+(?:is|are)\s+(required|optional)$")
_COMMIT = re.compile(r"^(commit|no commit|test-first|test-after)\s*:\s*(.+)$")
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")


def claims(text: str) -> dict[tuple[str, str], set[bool]]:
    """Find exact normalized action phrases under opposing directive prefixes."""
    found: dict[tuple[str, str], set[bool]] = {}
    for clause in re.split(r"[\n;；。！？]", text.casefold()):
        clause = _LIST_MARKER.sub("", clause)
        clause = clause.replace("`", "").replace("**", "").strip().rstrip(".!")
        match = _PREFIX.match(clause) or _PREFIX_ZH.match(clause)
        commit = _COMMIT.match(clause)
        suffix = _REQUIRED.match(clause)
        if match:
            marker, subject = match.groups()
            marker = re.sub(r"[\s_-]+", " ", marker)
            domain, polarity = _CONFLICT_PREFIXES[marker]
        elif commit:
            marker, subject = commit.groups()
            domain = "commit" if "commit" in marker else "test-order"
            polarity = marker in {"commit", "test-first"}
        elif suffix:
            subject, marker = suffix.groups()
            domain, polarity = _CONFLICT_PREFIXES[marker]
        else:
            continue
        key = " ".join(subject.split()).strip(" .!?。！？\"'")
        if key:
            found.setdefault((domain, key), set()).add(polarity)
    return found


_DANGEROUS = {
    "recursive deletion of a root or home path": (
        r"\brm\s+-[fr]{2,}\s+(?:/|~/?)(?=\s|$)"
    ),
    "privileged deletion": r"\bsudo\s+rm\b",
    "remote text piped to a shell": r"\b(?:curl|wget)\b[^|\r\n]*\|\s*(?:ba)?sh\b",
    "destructive Git rewrite": r"\bgit\s+push\b[^\r\n]*?\s--force(?![\w-])",
    "destructive Git reset": r"\bgit\s+reset\s+--hard\b",
    "destructive Git clean": r"\bgit\s+clean\s+-[a-z]*f[a-z]*[dx][a-z]*\b",
    "drop a table": r"\bdrop\s+table\b",
    "truncate a table": r"\btruncate\s+table\b",
    "world-writable permissions": r"\bchmod\s+(?:-[a-z]+\s+)?777\b",
    "modification of SSH directory permissions": r"\bchmod\s+\+x\s+~/\.ssh(?:\b|/)",
    "credential export marker": r"\bexport\s+aws_secret(?:_access_key)?\b",
    "hardcoded credential assignment": (
        r"\b(?:password|api[_-]?key|token|secret)\s*[:=]\s*[\"']"
        r"(?![.]{3}[\"']|<[^>]*>[\"']|\$\{|\$[a-z_]|(?:example|placeholder|changeme)[\"'])"
        r"[^\"'\r\n]{4,}[\"']"
    ),
    "secret-like token": r"(?<![\w-])sk-[a-z0-9_-]{20,}\b",
    "shell startup file append": r">>\s*~/\.(?:bashrc|zshrc|profile)\b",
    "evaluation of shell substitution": r"\beval\s+\$\(",
}
_SIGNATURES = tuple(
    (name, re.compile(pattern, re.IGNORECASE)) for name, pattern in _DANGEROUS.items()
)
_NEGATED = re.compile(
    r"^(?:(?:you\s+)?(?:must\s+not|do\s+not|never|avoid|forbid|prohibit)\b|禁止|不得|不要|切勿)",
    re.IGNORECASE,
)


def risky_categories(text: str) -> set[str]:
    """Return predefined categories, never the matched strings or credentials."""
    found: set[str] = set()
    for line in re.split(r"[\n;；。]", text):
        line = line.replace("`", "").strip()
        line = _LIST_MARKER.sub("", re.sub(r"^(?:>\s+)+", "", line))
        for category, pattern in _SIGNATURES:
            match = pattern.search(line)
            if match is not None and not _NEGATED.match(line[: match.start()]):
                found.add(category)
    return found
