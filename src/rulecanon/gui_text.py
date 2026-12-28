"""Desktop translations. Project text, paths and rule IDs stay in their own form."""

from __future__ import annotations

import locale
import os
import re
from typing import Literal

from rulecanon.checks import Finding
from rulecanon.report import visible

Language = Literal["zh-CN", "en"]


def system_language() -> Language:
    """Prefer an explicit message locale, then the platform's active locale."""
    name = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG") or ""
    if name.split(".")[0] in {"", "C", "POSIX"}:
        try:
            name = locale.getlocale()[0] or ""
        except ValueError:
            name = ""
    language = re.split("[-_. ]", name.casefold(), maxsplit=1)[0]
    return "zh-CN" if language in {"zh", "chinese"} else "en"


# Each pair shares a set of named fields. Only the application provides templates.
_MESSAGES = {
    "title": ("AI 规则控制台", "AI rules console"),
    "subtitle": ("AI 助手规则同步与校验", "Sync and validate AI assistant rules"),
    "switch": ("English", "简体中文"),
    "open_project": ("打开项目", "Open project"),
    "refresh": ("重新检查", "Check"),
    "generate": ("生成文件", "Generate"),
    "import": ("导入规则…", "Import rules…"),
    "init": ("新建规则源…", "New source…"),
    "save_report": ("保存报告…", "Save report…"),
    "project": ("项目目录", "Project folder"),
    "source": ("规则源", "Rule source"),
    "output": ("输出目录", "Output folder"),
    "browse": ("选择…", "Browse…"),
    "targets": ("目标", "Targets"),
    "all_targets": ("全选", "Select all"),
    "select_targets": ("请至少选择一个目标", "Select at least one target"),
    "review_targets": ("请确认新规则源的目标", "Review targets for the new source"),
    "force": ("允许替换未托管文件（--force）", "Replace unmanaged files (--force)"),
    "severity": ("级别", "Level"),
    "rule": ("规则", "Rule"),
    "location": ("位置", "Location"),
    "message": ("发现", "Finding"),
    "diff": ("差异预览", "Diff"),
    "report": ("诊断报告", "Diagnostic report"),
    "shortcuts": (
        "快捷操作  Ctrl+O 打开项目 · F5 重新检查 · Ctrl+G 生成 · Ctrl+S 保存报告",
        "Shortcuts  Ctrl+O Open · F5 Check · Ctrl+G Generate · Ctrl+S Save report",
    ),
    "ready": ("就绪", "Ready"),
    "no_project": ("未打开项目", "No project open"),
    "summary": (
        "{project} · {rules} 条规则 · {targets} 个目标 · "
        "{errors} 错误 / {warnings} 告警",
        "{project} · Rules {rules} · Targets {targets} · "
        "Errors {errors} / Warnings {warnings}",
    ),
    "blocked": ("需要处理", "Needs attention"),
    "passed": ("通过", "Passed"),
    "error": ("错误", "error"),
    "warn": ("告警", "warn"),
    "no_drift": ("没有漂移。", "No drift."),
    "no_findings": ("没有发现问题。", "No findings."),
    "changed": ("已修改", "changed"),
    "missing": ("缺失", "missing"),
    "obsolete": ("已过期", "obsolete"),
    "truncated": (
        "… 预览已截断，请保存完整报告或使用命令行查看。",
        "… Preview truncated. Save the full report or use the CLI.",
    ),
    "invalid": (
        "配置错误 · 详见诊断报告",
        "Configuration error · See diagnostic report",
    ),
    "config_error": ("配置错误", "Configuration error"),
    "check_failed": ("检查失败", "Check failed"),
    "busy": ("处理中…", "Working…"),
    "failed": ("操作失败", "Operation failed"),
    "done": ("完成", "Done"),
    "generated": ("已生成 {count} 个文件", "Files generated: {count}"),
    "current": ("文件已是最新", "Files are up to date"),
    "imported": ("已导入到 {name}", "Imported into {name}"),
    "created": ("已创建 {name}", "Created {name}"),
    "saved": ("已保存 {name}", "Saved {name}"),
    "choose_project": ("选择项目目录", "Choose project folder"),
    "choose_source": ("选择 YAML 规则源", "Choose YAML rule source"),
    "choose_output": (
        "选择输出目录（默认使用规则源目录）",
        "Choose output folder (defaults to the source folder)",
    ),
    "choose_import": ("选择已有规则文件", "Choose existing rule files"),
    "save_as": ("保存诊断报告", "Save diagnostic report"),
    "import_title": ("导入规则", "Import rules"),
    "import_prompt": (
        "将规则写入 {path}？\n仅可新建文件。",
        "Write rules to {path}?\nChoose a new file.",
    ),
    "init_title": ("新建规则源", "New rule source"),
    "init_prompt": ("在 {path} 创建初始规则源？", "Create a rule source at {path}?"),
    "all_files": ("所有文件", "All files"),
    "yaml_files": ("YAML 规则源", "YAML rule sources"),
    "rule_files": ("规则文件", "Rule files"),
    "text_files": ("文本报告", "Text reports"),
    "no_tk": (
        "当前 Python 环境缺少 Tkinter，请安装支持 Tk 的 Python 或使用桌面发行版。",
        "Tkinter is not available in this Python installation. "
        "Use Python with Tk support or the standalone GUI.",
    ),
    "display_error": ("无法打开桌面显示", "cannot open the desktop display"),
    "missing_project": ("项目目录不存在", "project directory does not exist"),
}


def text(lang: Language, key: str, **fields: object) -> str:
    template = _MESSAGES[key][0 if lang == "zh-CN" else 1]
    return template.format(**fields)


_CATEGORIES = {
    "recursive deletion of a root or home path": "递归删除根目录或用户目录",
    "privileged deletion": "提权删除文件",
    "remote text piped to a shell": "将远程内容传入命令解释器",
    "destructive Git rewrite": "强制改写 Git 历史",
    "destructive Git reset": "强制重置 Git 工作区",
    "destructive Git clean": "强制清理 Git 工作区",
    "drop a table": "删除数据表",
    "truncate a table": "清空数据表",
    "world-writable permissions": "允许所有用户写入",
    "modification of SSH directory permissions": "修改 SSH 目录权限",
    "credential export marker": "导出凭据",
    "hardcoded credential assignment": "硬编码凭据",
    "secret-like token": "疑似密钥",
    "shell startup file append": "追加写入终端启动文件",
    "evaluation of shell substitution": "执行命令替换结果",
}


def finding_message(item: Finding, lang: Language) -> str:
    """Translate only diagnostic templates, never lines of user input."""
    message = item.message
    if lang == "en":
        return message
    if match := re.fullmatch(
        r"Generated file is (changed|missing|obsolete)\.", message
    ):
        return f"生成文件{text(lang, match[1])}。"
    if match := re.fullmatch(r"Rule (\S+): (.+)\.", message):
        return f"规则 {match[1]} 涉及{_CATEGORIES.get(match[2], match[2])}。"
    if match := re.fullmatch(r"Rule (\S+) gives opposing instructions\.", message):
        return f"规则 {match[1]} 包含互相冲突的指令。"
    if match := re.fullmatch(r"Rules (\S+) and (\S+) (.+)\.", message):
        reason = "内容高度相似" if item.rule == "duplicate" else "给出了互相冲突的指令"
        return f"规则 {match[1]} 和 {match[2]} {reason}。"
    if match := re.fullmatch(r"Contains (U\+[^.]+?)( after YAML decoding)?\.", message):
        prefix = "YAML 解码后" if match[2] else ""
        return f"{prefix}含有隐藏字符 {match[1]}。"
    if match := re.fullmatch(r"Estimated (\d+) tokens \(limit (\d+)\)\.", message):
        return f"估算为 {match[1]} 个 token，超过上限 {match[2]}。"
    return message


_ERRORS = {
    "could not read a UTF-8 rule source": "无法读取 UTF-8 规则源",
    "invalid YAML": "YAML 格式错误",
    "invalid or excessively nested YAML": "YAML 格式错误或嵌套过深",
    "YAML aliases are not supported": "请展开 YAML 别名",
    "duplicate YAML key": "YAML 键重复",
    "expected a text key": "键应为文本",
    "unknown rule id": "未知的规则 ID",
    "only Cursor supports mapping overrides": "只有 Cursor 支持映射形式的覆盖配置",
    "override body must contain text": "覆盖正文必须包含文本",
    "Field required": "缺少必填字段",
    "Extra inputs are not permitted": "存在多余字段",
    "Input should be a valid string": "应填写文本",
    "Input should be a valid integer": "应填写整数",
    "Input should be a valid list": "应填写列表",
    "Input should be a valid dictionary": "应填写映射",
    "Input should be a valid boolean": "应填写布尔值",
    "Input should be greater than or equal to 1": "数值应大于或等于 1",
    "Input should be less than or equal to 1": "数值应小于或等于 1",
    "Input should be greater than 0": "数值应大于 0",
    "List should have at least 1 item after validation, not 0": "列表至少需要一项",
    "String should have at least 1 character": "请填写非空文本",
    "String should have at most 80 characters": "最多允许 80 个字符",
    "Value error, body must contain text": "规则正文必须包含文本",
    "Value error, targets must be unique": "目标重复",
    "Value error, use unique targets or a single '*'": "请选择互异的目标或单个 *",
    "Value error, scope must stay within the repository": "作用域超出仓库目录",
    "Value error, scope must be a relative glob using forward slashes": (
        "作用域应为使用正斜杠的相对 glob 表达式"
    ),
    "cannot resolve output paths": "无法解析输出路径",
    "select at least one target": "请至少选择一个目标",
    "output location is not a directory": "输出位置必须是目录",
    "cannot read as UTF-8": "无法以 UTF-8 读取",
    "output path must not traverse a link": "输出路径经过链接",
    "output would overwrite the rule source": "输出将覆盖规则源",
    "multiple targets use the same output path": "多个目标共用同一输出路径",
    "obsolete generated file; review and remove it": "请检查并移除过期的生成文件",
    "unmanaged file; review the diff or use --force": (
        "文件未受托管，请先检查差异，确认后可使用 --force 替换"
    ),
    "could not write generated output": "无法写入生成文件",
    "rule source already exists": "规则源已存在",
    "could not create the rule source": "无法创建规则源",
    "invalid project directory name for the scaffold": "请检查项目目录名称",
    "could not resolve the input directory": "无法解析输入目录",
    "expected an existing Markdown file": "请选择已有的 Markdown 文件",
    "expected an existing YAML file": "请选择已有的 YAML 文件",
    "could not read UTF-8 Markdown": "无法读取 UTF-8 Markdown 文件",
    "could not read UTF-8 YAML": "无法读取 UTF-8 YAML 文件",
    "Markdown file is empty": "Markdown 文件为空",
    "unterminated YAML frontmatter": "YAML 文件头未闭合",
    "invalid YAML frontmatter": "YAML 文件头格式错误",
    "frontmatter must be a YAML mapping": "文件头必须是 YAML 映射",
    "frontmatter keys must be text": "文件头的键必须是文本",
    "frontmatter description must be text": "文件头的 description 必须是文本",
    "frontmatter globs must be text": "文件头的 globs 必须是文本",
    "frontmatter alwaysApply must be a boolean": "文件头的 alwaysApply 必须是布尔值",
    "rule contains no text": "规则正文为空",
    "expected a YAML mapping": "应填写 YAML 映射",
    "read must be a path or list of paths": "read 必须是路径或路径列表",
    "read must contain at least one Markdown file": "read 需包含至少一个 Markdown 文件",
    "read must reference local Markdown files": "read 必须引用本地 Markdown 文件",
    "read path must stay inside the project directory": "read 路径超出项目目录",
    "could not resolve the read path": "无法解析 read 路径",
    "no Markdown rules found in read entries": "read 引用中缺少 Markdown 规则",
    "input files must share one project directory": "输入文件须来自同一项目目录",
    "AGENTS.generated.yaml must be imported alone": "请单独导入 AGENTS.generated.yaml",
    "only one input file per target is supported": "每个目标只能选一个输入文件",
    "could not resolve the input file": "无法解析输入文件",
    "duplicate input file": "输入文件重复",
    "no importable rules found in selected inputs": "所选文件中缺少可导入的规则",
}


def _chinese_error(line: str) -> str:
    location, separator, reason = line.rpartition(": ")
    location = re.sub(r"\bline (\d+)$", r"第 \1 行", location)
    if reason in _ERRORS:
        return location + separator + _ERRORS[reason]
    if match := re.fullmatch(r"target (.+) is not configured in agents.yaml", reason):
        return f"规则源未配置目标 {match[1]}，请重新检查。"
    if reason.startswith("import supports only "):
        return f"{location} 不属于支持导入的规则文件，请检查文件名和目录。"
    if reason.startswith("Input should be a valid dictionary or instance of "):
        return f"{location} 应为映射"
    if reason.startswith("Input should be "):
        choices = reason.removeprefix("Input should be ").replace(" or ", " 或 ")
        return f"{location} 的值应为 {choices}"
    if reason.startswith("String should match pattern "):
        return (
            f"{location} 应匹配 {reason.removeprefix('String should match pattern ')}"
        )
    if reason.startswith(("duplicate rule id ", "duplicate Cursor rule id ")):
        return f"{location} 的规则 ID 重复 {reason.split()[-1]}"
    if reason.endswith(" must be inside its project directory"):
        return f"{location} 应位于项目目录内"
    if reason.startswith("read entry "):
        return f"{location} 的 read 路径须指向 Markdown 文件"
    return line


def error_text(detail: str, lang: Language) -> str:
    lines = detail.split("\n")
    if lang == "zh-CN":
        lines = [_chinese_error(line) for line in lines]
    return "\n".join(visible(line) for line in lines)
