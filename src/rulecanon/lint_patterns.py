"""Conservative text signatures and semantic claims; no text is executed."""

import re

_OBLIGATION_POLARITY: dict[str, bool] = {
    "always": True,
    "must": True,
    "require": True,
    "required": True,
    "should": True,
    "shall": True,
    "will": True,
    "never": False,
    "must not": False,
    "mustn't": False,
    "must never": False,
    "should not": False,
    "shouldn't": False,
    "should never": False,
    "shall not": False,
    "shan't": False,
    "shall never": False,
    "will not": False,
    "won't": False,
    "will never": False,
    "do not": False,
    "don't": False,
    "dont": False,
    "cannot": False,
    "can not": False,
    "can't": False,
    "cant": False,
    "optional": False,
    "avoid": False,
    "not required": False,
    "必须": True,
    "务必": True,
    "应当": True,
    "应该": True,
    "始终": True,
    "总是": True,
    "需要": True,
    "不得": False,
    "绝不": False,
    "不要": False,
    "不能": False,
    "不可": False,
    "切勿": False,
    "勿": False,
    "无需": False,
    "不必": False,
    "不需要": False,
}
_FEATURE_POLARITY: dict[str, bool] = {
    "enable": True,
    "turn on": True,
    "activate": True,
    "enabled": True,
    "activated": True,
    "turned on": True,
    "disable": False,
    "turn off": False,
    "deactivate": False,
    "disabled": False,
    "deactivated": False,
    "turned off": False,
    "启用": True,
    "开启": True,
    "激活": True,
    "禁用": False,
    "关闭": False,
    "停用": False,
}
_PERMISSION_POLARITY: dict[str, bool] = {
    "allow": True,
    "permit": True,
    "authorize": True,
    "may": True,
    "allowed": True,
    "permitted": True,
    "forbid": False,
    "prohibit": False,
    "disallow": False,
    "deny": False,
    "ban": False,
    "may not": False,
    "not allowed": False,
    "not permitted": False,
    "forbidden": False,
    "prohibited": False,
    "允许": True,
    "准许": True,
    "禁止": False,
    "严禁": False,
    "不允许": False,
    "不准": False,
}
_OPTIONAL_MARKERS = {
    "optional",
    "not required",
    "无需",
    "不必",
    "不需要",
}
_TOGGLE_KINDS: dict[str, tuple[str, bool]] = {
    "enable": ("feature", True),
    "turn on": ("feature", True),
    "activate": ("feature", True),
    "disable": ("feature", False),
    "turn off": ("feature", False),
    "deactivate": ("feature", False),
    "allow": ("permission", True),
    "permit": ("permission", True),
    "authorize": ("permission", True),
    "forbid": ("permission", False),
    "prohibit": ("permission", False),
    "disallow": ("permission", False),
    "deny": ("permission", False),
    "ban": ("permission", False),
    "启用": ("feature", True),
    "开启": ("feature", True),
    "激活": ("feature", True),
    "禁用": ("feature", False),
    "关闭": ("feature", False),
    "停用": ("feature", False),
    "允许": ("permission", True),
    "准许": ("permission", True),
    "禁止": ("permission", False),
    "严禁": ("permission", False),
    "不允许": ("permission", False),
    "不准": ("permission", False),
}
_PREFIX = re.compile(
    r"^(?:(?:please|you)\s+)*(?P<marker>"
    r"must[ _-]+(?:not|never)|mustn't|should[ _-]+(?:not|never)|shouldn't|"
    r"shall[ _-]+(?:not|never)|shan't|will[ _-]+(?:not|never)|won't|"
    r"do[ _-]+not|don't|dont|may[ _-]+not|"
    r"not[ _-]+(?:allowed|permitted|required)|cannot|can[ _-]+not|can't|cant|"
    r"turn[ _-]+(?:on|off)|"
    r"always|never|must|should|shall|will|required|require|optional|avoid|"
    r"enable|disable|activate|deactivate|allow|permit|authorize|may|"
    r"forbid|prohibit|disallow|deny|ban)"
    r"(?:\s*[:：]\s*|\s+)(?P<subject>.+)$"
)
_PREFIX_ZH = re.compile(
    r"^(?:请\s*)?(?P<marker>"
    r"不允许|不需要|禁止|严禁|不得|绝不|不要|不能|不可|切勿|无需|不必|勿|"
    r"必须|务必|应当|应该|始终|总是|需要|启用|开启|激活|禁用|关闭|停用|"
    r"允许|准许|不准)"
    r"\s*[:：]?\s*(?P<subject>.+)$"
)
_SUFFIX = re.compile(
    r"^(?P<subject>.+?)\s+(?:is|are)\s+(?P<marker>"
    r"not\s+allowed|not\s+permitted|not\s+required|"
    r"required|optional|allowed|permitted|forbidden|prohibited|"
    r"enabled|disabled|activated|deactivated|turned\s+(?:on|off))$"
)
_PASSIVE_FEATURE = re.compile(
    r"^(?P<subject>.+?)\s+"
    r"(?:(?:is|are)\s+)?"
    r"(?P<marker>"
    r"must[ _-]+(?:not|never)|mustn't|should[ _-]+(?:not|never)|shouldn't|"
    r"shall[ _-]+(?:not|never)|shan't|will[ _-]+(?:not|never)|won't|"
    r"may[ _-]+not|cannot|can[ _-]+not|can't|cant|"
    r"must|should|shall|will|may|"
    r"required|optional|allowed|permitted|forbidden|prohibited)"
    r"\s+(?:to\s+)?"
    r"be\s+(?P<state>enabled|disabled|activated|deactivated|turned[ _-]+(?:on|off))$"
)
_COMMIT = re.compile(
    r"^(?P<marker>no[ _-]+commit|commit|test[ _-]first|test[ _-]after)"
    r"\s*:\s*(?P<subject>.+)$"
)
_PASSIVE_STATES = {
    "enabled": True,
    "activated": True,
    "turned on": True,
    "disabled": False,
    "deactivated": False,
    "turned off": False,
}
_IMPERATIVE = re.compile(
    r"^(?P<verb>"
    r"use|run|read|write|commit|push|merge|delete|remove|add|include|exclude|"
    r"keep|store|log|format|test|check|build|install|publish|create|update|"
    r"edit|modify|configure|document|generate|import|export|prefer|follow|"
    r"preserve|maintain)"
    r"\b(?:\s+.+)$"
)
_IMPERATIVE_ZH = re.compile(
    r"^(?:请\s*)?(?P<verb>"
    r"使用|采用|运用|运行|执行|保留|保持|添加|新增|删除|移除|检查|校验|"
    r"记录|保存|读取|写入|提交|推送|合并|格式化|安装|发布|配置|测试|构建)"
    r"(?P<rest>.+)$"
)
_LIST_MARKER = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)")
_BLOCKQUOTE = re.compile(r"^(?:>\s*)+")
_CLAIM_CLAUSE = re.compile(r"[\n;；。！？,，]+|[.!?]\s+")
_LEADING_CONJUNCTION = re.compile(
    r"^(?:(?:and|but|also)\b|并且|而且|但是|但|同时)\s*", re.IGNORECASE
)
_CJK = re.compile(r"[\u3400-\u9fff]")
_EN_VERB_FORMS = {
    "using": "use",
    "uses": "use",
    "running": "run",
    "runs": "run",
    "reading": "read",
    "reads": "read",
    "writing": "write",
    "writes": "write",
    "committing": "commit",
    "commits": "commit",
    "pushing": "push",
    "pushes": "push",
    "merging": "merge",
    "merges": "merge",
    "deleting": "delete",
    "deletes": "delete",
    "removing": "remove",
    "removes": "remove",
    "adding": "add",
    "adds": "add",
    "including": "include",
    "includes": "include",
    "excluding": "exclude",
    "excludes": "exclude",
    "keeping": "keep",
    "keeps": "keep",
    "storing": "store",
    "stores": "store",
    "enabling": "enable",
    "enables": "enable",
    "disabling": "disable",
    "disables": "disable",
    "activating": "activate",
    "activates": "activate",
    "deactivating": "deactivate",
    "deactivates": "deactivate",
    "turn_on": "turn on",
    "turn-off": "turn off",
    "turn_off": "turn off",
    "logging": "log",
    "logs": "log",
    "formatting": "format",
    "formats": "format",
    "testing": "test",
    "tests": "test",
    "checking": "check",
    "checks": "check",
    "building": "build",
    "builds": "build",
    "installing": "install",
    "installs": "install",
    "publishing": "publish",
    "publishes": "publish",
    "creating": "create",
    "creates": "create",
    "updating": "update",
    "updates": "update",
    "editing": "edit",
    "edits": "edit",
    "modifying": "modify",
    "modifies": "modify",
    "configuring": "configure",
    "configures": "configure",
    "documenting": "document",
    "documents": "document",
    "generating": "generate",
    "generates": "generate",
    "importing": "import",
    "imports": "import",
    "exporting": "export",
    "exports": "export",
    "preferring": "prefer",
    "prefers": "prefer",
    "following": "follow",
    "follows": "follow",
    "preserving": "preserve",
    "preserves": "preserve",
    "maintaining": "maintain",
    "maintains": "maintain",
    "requiring": "require",
    "requires": "require",
    "allowing": "allow",
    "allows": "allow",
    "permitting": "permit",
    "permits": "permit",
    "authorizing": "authorize",
    "authorizes": "authorize",
    "forbidding": "forbid",
    "forbids": "forbid",
    "prohibiting": "prohibit",
    "prohibits": "prohibit",
    "disallowing": "disallow",
    "disallows": "disallow",
    "denying": "deny",
    "denies": "deny",
    "banning": "ban",
    "bans": "ban",
    "avoiding": "avoid",
    "avoids": "avoid",
}
_EN_NOUN_FORMS = {
    "tests": "test",
    "files": "file",
    "changes": "change",
    "rules": "rule",
    "docs": "doc",
    "commits": "commit",
    "dependencies": "dependency",
    "packages": "package",
    "functions": "function",
    "classes": "class",
    "methods": "method",
    "variables": "variable",
    "constants": "constant",
    "instructions": "instruction",
    "errors": "error",
    "warnings": "warning",
    "reviews": "review",
    "checks": "check",
    "builds": "build",
    "logs": "log",
    "configs": "config",
}
_ZH_VERB_FORMS = (
    ("采用", "使用"),
    ("运用", "使用"),
    ("运行", "执行"),
    ("保持", "保留"),
    ("移除", "删除"),
    ("新增", "添加"),
    ("开启", "启用"),
    ("关闭", "禁用"),
    ("停用", "禁用"),
)


def _normalize_marker(marker: str) -> str:
    return re.sub(r"[\s_-]+", " ", marker).strip()


def _is_chinese(text: str) -> bool:
    return bool(_CJK.search(text))


def _normalize_subject(subject: str) -> str:
    cleaned = (
        subject.replace("`", "")
        .replace("**", "")
        .strip(" \t\r\n.!?;:。！？；：\"'“”‘’")
    )
    if not cleaned:
        return ""
    if _CJK.search(cleaned):
        cleaned = re.sub(r"\s+", " ", cleaned)
        cleaned = re.sub(r"(?<=[\u3400-\u9fff])\s+|\s+(?=[\u3400-\u9fff])", "", cleaned)
        for source, target in _ZH_VERB_FORMS:
            if cleaned.startswith(source):
                cleaned = target + cleaned[len(source) :]
                break
        return cleaned.strip(" \t\r\n.!?;:。！？；：\"'“”‘’")

    tokens = cleaned.split()
    if len(tokens) > 1 and tokens[0] in {"a", "an", "the"}:
        tokens.pop(0)
    if tokens:
        first = _EN_VERB_FORMS.get(tokens[0], tokens[0])
        tokens[0] = first
        if len(tokens) > 1 and tokens[1] in {"a", "an", "the"}:
            del tokens[1]
    tokens = [
        _EN_NOUN_FORMS.get(token, token) if token.isalpha() else token
        for token in tokens
    ]
    return " ".join(tokens).strip(" .!?;:\"'")


def _record(
    found: dict[tuple[str, str], set[bool]],
    domain: str,
    subject: str,
    polarity: bool,
) -> None:
    if subject:
        found.setdefault((domain, subject), set()).add(polarity)


def _feature_action(subject: str, *, chinese: bool) -> str:
    return f"启用{subject}" if chinese else f"enable {subject}"


def _split_toggle(subject: str) -> tuple[str, str] | None:
    if _is_chinese(subject):
        verbs = sorted(
            (verb for verb in _TOGGLE_KINDS if _is_chinese(verb)),
            key=len,
            reverse=True,
        )
        for verb in verbs:
            if subject.startswith(verb) and len(subject) > len(verb):
                return verb, subject[len(verb) :].strip()
        return None
    for verb in ("turn on", "turn off"):
        prefix = f"{verb} "
        if subject.startswith(prefix) and subject[len(prefix) :].strip():
            return verb, subject[len(prefix) :].strip()
    first, separator, rest = subject.partition(" ")
    if separator and first in _TOGGLE_KINDS and rest.strip():
        return first, rest.strip()
    return None


def _record_feature(
    found: dict[tuple[str, str], set[bool]],
    subject: str,
    state: bool,
    *,
    chinese: bool,
) -> None:
    normalized = _normalize_subject(subject)
    if not normalized:
        return
    action = _feature_action(normalized, chinese=chinese)
    _record(found, "feature", normalized, state)
    _record(found, "obligation", action, state)
    _record(found, "permission", action, state)


def _record_permission(
    found: dict[tuple[str, str], set[bool]],
    subject: str,
    allowed: bool,
) -> None:
    normalized = _normalize_subject(subject)
    if not normalized:
        return
    toggle = _split_toggle(normalized)
    if toggle is not None:
        verb, target = toggle
        kind, inner_positive = _TOGGLE_KINDS[verb]
        if kind == "feature":
            target = _normalize_subject(target)
            if not target:
                return
            enable_allowed = allowed if inner_positive else not allowed
            if not allowed:
                _record_feature(
                    found,
                    target,
                    enable_allowed,
                    chinese=_is_chinese(verb),
                )
                return
            action = _feature_action(target, chinese=_is_chinese(verb))
            _record(found, "permission", action, enable_allowed)
            if not enable_allowed:
                _record(found, "obligation", action, False)
            return
        _record_permission(found, target, allowed if inner_positive else not allowed)
        return
    _record(found, "permission", normalized, allowed)
    if not allowed:
        _record(found, "obligation", normalized, False)


def _record_obligation(
    found: dict[tuple[str, str], set[bool]],
    subject: str,
    polarity: bool,
    *,
    strong: bool,
) -> None:
    normalized = _normalize_subject(subject)
    if not normalized:
        return
    _record(found, "obligation", normalized, polarity)
    if not strong:
        return
    _record(found, "permission", normalized, polarity)
    toggle = _split_toggle(normalized)
    if toggle is None:
        return
    verb, target = toggle
    kind, inner_positive = _TOGGLE_KINDS[verb]
    if kind == "feature":
        state = polarity if inner_positive else not polarity
        _record_feature(
            found,
            target,
            state,
            chinese=_is_chinese(verb),
        )
    else:
        allowed = polarity if inner_positive else not polarity
        _record_permission(found, target, allowed)


def _apply_marker(
    found: dict[tuple[str, str], set[bool]],
    marker: str,
    subject: str,
) -> None:
    if marker in _FEATURE_POLARITY:
        _record_feature(
            found,
            subject,
            _FEATURE_POLARITY[marker],
            chinese=_is_chinese(marker),
        )
    elif marker in _PERMISSION_POLARITY:
        _record_permission(found, subject, _PERMISSION_POLARITY[marker])
    else:
        _record_obligation(
            found,
            subject,
            _OBLIGATION_POLARITY[marker],
            strong=marker not in _OPTIONAL_MARKERS,
        )


def _record_passive_feature(
    found: dict[tuple[str, str], set[bool]],
    subject: str,
    marker: str,
    state: str,
) -> None:
    normalized_marker = _normalize_marker(marker)
    normalized_state = _normalize_marker(state)
    normalized_subject = _normalize_subject(subject)
    if not normalized_subject:
        return
    verb = "enable" if _PASSIVE_STATES[normalized_state] else "disable"
    action = f"{verb} {normalized_subject}"
    if normalized_marker in _PERMISSION_POLARITY:
        _record_permission(found, action, _PERMISSION_POLARITY[normalized_marker])
        return
    _record_obligation(
        found,
        action,
        _OBLIGATION_POLARITY[normalized_marker],
        strong=normalized_marker not in _OPTIONAL_MARKERS,
    )


def claims(text: str) -> dict[tuple[str, str], set[bool]]:
    """Find normalized opposing claims without executing rule text.

    The parser normalizes common directive markers, passive forms, gerunds,
    articles, and a small set of action and noun synonyms. It remains
    intentionally conservative and compares only complete action phrases.
    """
    found: dict[tuple[str, str], set[bool]] = {}
    normalized_text = text.casefold().replace("’", "'")
    for raw_clause in _CLAIM_CLAUSE.split(normalized_text):
        clause = _BLOCKQUOTE.sub("", raw_clause)
        clause = _LIST_MARKER.sub("", clause)
        clause = _LEADING_CONJUNCTION.sub("", clause)
        clause = re.sub(r"^请\s*", "", clause)
        clause = re.sub(r"^please\s+", "", clause)
        clause = clause.replace("`", "").replace("**", "").strip().rstrip(" .!")
        if not clause:
            continue

        passive = _PASSIVE_FEATURE.match(clause)
        if passive:
            _record_passive_feature(
                found,
                passive.group("subject"),
                passive.group("marker"),
                passive.group("state"),
            )
            continue

        suffix = _SUFFIX.match(clause)
        if suffix:
            marker = _normalize_marker(suffix.group("marker"))
            _apply_marker(found, marker, suffix.group("subject"))
            continue

        match = _PREFIX.match(clause) or _PREFIX_ZH.match(clause)
        if match:
            marker, subject = match.groups()
            _apply_marker(found, _normalize_marker(marker), subject)
            continue

        commit = _COMMIT.match(clause)
        if commit:
            marker = _normalize_marker(commit.group("marker"))
            subject = _normalize_subject(commit.group("subject"))
            if not subject:
                continue
            if marker == "commit":
                _record(found, "commit", subject, True)
                _record_obligation(found, f"commit {subject}", True, strong=True)
            elif marker == "no commit":
                _record(found, "commit", subject, False)
                _record_obligation(found, f"commit {subject}", False, strong=True)
            elif marker == "test first":
                _record(found, "test-order", subject, True)
                _record_obligation(found, f"test first {subject}", True, strong=True)
            else:
                _record(found, "test-order", subject, False)
                _record_obligation(found, f"test first {subject}", False, strong=True)
            continue

        if _IMPERATIVE.match(clause) or _IMPERATIVE_ZH.match(clause):
            _record_obligation(found, clause, True, strong=True)
            continue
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
