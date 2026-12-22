"""Local desktop interface for inspecting, importing, and generating rules."""

from __future__ import annotations

import argparse
import base64
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import TYPE_CHECKING, Literal, TextIO

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ModuleNotFoundError:  # pragma: no cover - exercised only without Tk
    tk = None  # type: ignore[assignment]
    filedialog = None  # type: ignore[assignment]
    messagebox = None  # type: ignore[assignment]
    ttk = None  # type: ignore[assignment]

if TYPE_CHECKING:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

from rulecanon.checks import (
    ALL_RULES,
    Finding,
    blocking,
    inspect,
)
from rulecanon.config import DEFAULT_SOURCE, ConfigError, load_source
from rulecanon.generation import Drift, find_drift, plan_files, write_files
from rulecanon.importer import import_markdown
from rulecanon.report import text_report, visible
from rulecanon.scaffold import create_source, initialize_source

APP_NAME = "rulecanon"
APP_TITLE_SUFFIX = "AI 规则控制台"
WINDOW_SIZE = "1240x820"
MIN_SIZE = (1040, 680)
TEXT_WRAP: Literal["word"] = "word"
CONFIG_FILETYPES = [
    ("YAML 规则源", "*.yaml *.yml"),
    ("所有文件", "*.*"),
]
MARKDOWN_FILETYPES = [
    ("规则文件", "*.md *.markdown *.mdc *.yaml *.yml"),
    ("所有文件", "*.*"),
]


@dataclass(frozen=True)
class WorkspaceInfo:
    """Read-only summary rendered after a project path is opened."""

    root: Path
    source: Path
    revision: str
    project_name: str
    rules: int
    targets: tuple[str, ...]
    findings: tuple[Finding, ...]
    drift: tuple[Drift, ...]
    source_text: str = ""
    blocked: bool = True
    error: str | None = None


@dataclass(frozen=True)
class GenerateResult:
    written: tuple[str, ...]
    drifts: tuple[Drift, ...]


def _resolve_source(root: Path, source_name: str) -> Path:
    candidate = Path(source_name).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    return candidate.resolve()


def load_workspace(
    root: Path,
    source_name: str = DEFAULT_SOURCE.name,
    *,
    out_dir: Path | None = None,
) -> WorkspaceInfo:
    """Load a project and compute diagnostics without changing any file."""
    try:
        base = root.expanduser().resolve()
        source_path = _resolve_source(base, source_name)
    except (OSError, RuntimeError) as exc:
        return WorkspaceInfo(
            root=Path(str(root)),
            source=Path(source_name),
            revision="0",
            project_name="",
            rules=0,
            targets=(),
            findings=(),
            drift=(),
            error=str(exc),
        )
    revision = "0"
    try:
        revision = str(source_path.stat().st_mtime_ns)
    except OSError:
        pass
    try:
        source = load_source(source_path)
        planned = plan_files(source, out_dir)
        drifts = find_drift(planned, preview=True)
        findings = inspect(source, planned, ALL_RULES)
        is_blocked = blocking(findings, source.config.lint.fail_on)
    except (ConfigError, OSError, RuntimeError) as exc:
        return WorkspaceInfo(
            root=base,
            source=source_path,
            revision=revision,
            project_name="",
            rules=0,
            targets=(),
            findings=(),
            drift=(),
            error=str(exc),
        )
    return WorkspaceInfo(
        root=base,
        source=source_path,
        revision=revision,
        project_name=source.config.project.name,
        rules=len(source.config.rules),
        targets=tuple(source.config.targets),
        findings=tuple(findings),
        drift=tuple(drifts),
        source_text=source.text,
        blocked=is_blocked,
    )


def diff_text(drifts: Sequence[Drift], *, limit: int | None = 12_000) -> str:
    """Join drift previews with a hard display cap so huge projects stay responsive."""
    if not drifts:
        return ""
    chunks: list[str] = []
    remaining = limit if limit is not None else None
    for item in drifts:
        header = f"{item.path}: {item.status}\n"
        body = visible(item.diff or "")
        block = header + (body + "\n" if body else "")
        if remaining is not None and len(block) >= remaining:
            marker = "\n… 预览已截断，请保存完整报告或使用命令行查看。\n"
            chunks.append(block[: max(0, remaining - len(marker))] + marker)
            break
        chunks.append(block)
        if remaining is not None:
            remaining -= len(block)
    return "".join(chunks)


def report_text(
    workspace: WorkspaceInfo,
    drifts: Sequence[Drift],
    *,
    limit: int | None = 12_000,
) -> str:
    if workspace.error:
        return f"配置错误：\n{workspace.error}"
    sections = [text_report(workspace.findings)]
    if drifts:
        rendered = diff_text(drifts, limit=limit)
        if rendered:
            sections.append(rendered)
    return "\n\n".join(sections).strip()


def generate_project(
    root: Path,
    source_name: str = DEFAULT_SOURCE.name,
    *,
    out_dir: Path | None = None,
    force: bool = False,
) -> GenerateResult:
    """Render and write configured targets, returning written paths and drift."""
    source_path = _resolve_source(root.expanduser().resolve(), source_name)
    source = load_source(source_path)
    planned = plan_files(source, out_dir)
    written = tuple(path.as_posix() for path in write_files(planned, force=force))
    drifts = tuple(find_drift(planned, preview=True))
    return GenerateResult(written=written, drifts=drifts)


def import_project(
    root: Path,
    import_paths: Sequence[Path],
    *,
    source_name: str = "agents.yaml",
    write: bool = False,
) -> tuple[Path, str]:
    """Preview or create a rule source from one or more selected files."""
    base = root.expanduser().resolve()
    destination = _resolve_source(base, source_name)
    _, content = import_markdown(import_paths)
    if write:
        create_source(destination, content)
    return destination, content


def init_project(root: Path, source_name: str, targets: str | None) -> Path:
    destination = _resolve_source(root.expanduser().resolve(), source_name)
    initialize_source(destination, targets)
    return destination


def app_version() -> str:
    try:
        return version("rulecanon")
    except PackageNotFoundError:
        return "dev"


def app_title() -> str:
    return f"{APP_NAME} {app_version()} · {APP_TITLE_SUFFIX}"


def icon_bytes() -> bytes | None:
    path = Path(__file__).resolve().parent / "assets" / "logo.png"
    try:
        return path.read_bytes()
    except OSError:
        return None


def _style(window: tk.Misc) -> dict[str, str]:
    colors = {
        "bg": "#171a26",
        "panel": "#202435",
        "raised": "#2a3046",
        "line": "#3a415d",
        "text": "#e8eaf5",
        "muted": "#9ca5c2",
        "accent": "#79e5bc",
        "accent_dark": "#2f6f61",
        "warning": "#f6c86b",
        "danger": "#ff8e9e",
    }
    if isinstance(window, (tk.Tk, tk.Toplevel)):
        window.configure(bg=colors["bg"])
    style = ttk.Style(window)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(
        ".",
        background=colors["bg"],
        foreground=colors["text"],
        fieldbackground=colors["panel"],
        bordercolor=colors["line"],
        lightcolor=colors["line"],
        darkcolor=colors["line"],
        font=("TkDefaultFont", 10),
    )
    style.configure("TFrame", background=colors["bg"])
    style.configure("Panel.TFrame", background=colors["panel"])
    style.configure("TLabel", background=colors["bg"], foreground=colors["text"])
    style.configure("Muted.TLabel", background=colors["bg"], foreground=colors["muted"])
    style.configure("Title.TLabel", background=colors["bg"], foreground=colors["text"])
    style.configure(
        "TButton",
        background=colors["raised"],
        foreground=colors["text"],
        padding=(12, 7),
        borderwidth=1,
    )
    style.map(
        "TButton",
        background=[("active", colors["line"]), ("pressed", colors["accent_dark"])],
        foreground=[("disabled", colors["muted"])],
    )
    style.configure(
        "Accent.TButton",
        background=colors["accent"],
        foreground="#12201c",
        padding=(12, 7),
    )
    style.map(
        "Accent.TButton",
        background=[("active", "#a7f5dc"), ("pressed", colors["accent_dark"])],
    )
    style.configure(
        "TEntry", fieldbackground=colors["panel"], foreground=colors["text"]
    )
    style.configure("TCheckbutton", background=colors["bg"], foreground=colors["text"])
    style.configure(
        "Treeview",
        background=colors["panel"],
        fieldbackground=colors["panel"],
        foreground=colors["text"],
        rowheight=26,
        borderwidth=0,
    )
    style.configure(
        "Treeview.Heading",
        background=colors["raised"],
        foreground=colors["text"],
    )
    style.map(
        "Treeview",
        background=[("selected", colors["accent_dark"])],
        foreground=[("selected", colors["text"])],
    )
    return colors


def _restore_std_streams() -> None:
    """Give windowed bundles usable stdio streams when launched without a console."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")


class RulecanonApp:
    """Tkinter shell around the same core APIs used by the CLI."""

    def __init__(
        self,
        root: tk.Tk,
        *,
        initial_root: Path | None = None,
        initial_source: str = DEFAULT_SOURCE.name,
        dialogs: bool = True,
    ) -> None:
        if tk is None or ttk is None:
            raise RuntimeError(
                "Tkinter is not available in this Python installation; "
                "install a Python build with Tk support or use the standalone GUI"
            )
        self.root = root
        self.dialogs = dialogs
        self.colors = _style(root)
        root.title(app_title())
        root.geometry(WINDOW_SIZE)
        root.minsize(*MIN_SIZE)
        self._icon: tk.PhotoImage | None = None
        icon = icon_bytes()
        if icon is not None:
            try:
                self._icon = tk.PhotoImage(
                    master=root, data=base64.b64encode(icon).decode("ascii")
                )
                root.iconphoto(True, self._icon)
            except tk.TclError:
                self._icon = None
        self.project_var = tk.StringVar(
            value=str((initial_root or Path.cwd()).resolve())
        )
        self.source_var = tk.StringVar(value=initial_source)
        self.out_var = tk.StringVar(value="")
        self.force_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="就绪")
        self.summary_var = tk.StringVar(value="未打开项目")
        self.workspace: WorkspaceInfo | None = None
        self._build()
        self._bind_shortcuts()
        if initial_root is not None:
            root.after(0, self.refresh)

    def _build(self) -> None:
        root = self.root
        header = ttk.Frame(root, padding=(20, 16, 20, 10))
        header.pack(fill="x")
        title = ttk.Label(
            header,
            text="rulecanon",
            style="Title.TLabel",
            font=("TkDefaultFont", 21, "bold"),
        )
        title.pack(side="left")
        ttk.Label(
            header,
            text="  AI 助手规则同步与校验",
            style="Muted.TLabel",
            font=("TkDefaultFont", 12),
        ).pack(side="left", padx=(8, 0))
        ttk.Label(header, textvariable=self.status_var, style="Muted.TLabel").pack(
            side="right"
        )

        toolbar = ttk.Frame(root, padding=(20, 6, 20, 8))
        toolbar.pack(fill="x")
        self.action_buttons: dict[str, ttk.Button] = {}

        def add_button(
            key: str, label: str, command: Callable[[], None], *, style: str = "TButton"
        ) -> None:
            button = ttk.Button(toolbar, text=label, command=command, style=style)
            button.pack(side="left", padx=(0, 8))
            self.action_buttons[key] = button

        add_button("open_project", "打开项目", self.choose_project)
        add_button("refresh", "重新检查", self.refresh)
        add_button("generate", "生成文件", self.generate, style="Accent.TButton")
        add_button("import", "导入规则…", self.import_rules)
        add_button("init", "新建规则源…", self.new_source)
        add_button("save_report", "保存报告…", self.save_report)

        paths = ttk.Frame(root, padding=(20, 0, 20, 12))
        paths.pack(fill="x")
        self._path_row(paths, 0, "项目目录", self.project_var, self.choose_project)
        self._path_row(paths, 1, "规则源", self.source_var, self.choose_source)
        self._path_row(paths, 2, "输出目录", self.out_var, self.choose_output)
        paths.columnconfigure(1, weight=1)

        summary = ttk.Frame(root, padding=(20, 0, 20, 10))
        summary.pack(fill="x")
        ttk.Label(summary, textvariable=self.summary_var, style="Muted.TLabel").pack(
            side="left"
        )
        ttk.Checkbutton(
            summary,
            text="允许替换未托管文件（--force）",
            variable=self.force_var,
        ).pack(side="right")

        body = ttk.Panedwindow(root, orient="vertical")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        findings_box = ttk.Frame(body)
        columns = ("severity", "rule", "location", "message")
        self.findings_tree = ttk.Treeview(
            findings_box, columns=columns, show="headings", selectmode="browse"
        )
        columns_spec: tuple[tuple[str, str, int, str], ...] = (
            ("severity", "级别", 72, "center"),
            ("rule", "规则", 130, "w"),
            ("location", "位置", 220, "w"),
            ("message", "发现", 640, "w"),
        )
        for column, heading_text, width, anchor in columns_spec:
            self.findings_tree.heading(column, text=heading_text)
            self.findings_tree.column(
                column,
                width=width,
                stretch=column == "message",
            )
            if anchor == "center":
                self.findings_tree.column(column, anchor="center")
            else:
                self.findings_tree.column(column, anchor="w")
        findings_scroll = ttk.Scrollbar(
            findings_box, orient="vertical", command=self.findings_tree.yview
        )
        self.findings_tree.configure(yscrollcommand=findings_scroll.set)
        self.findings_tree.pack(side="left", fill="both", expand=True)
        findings_scroll.pack(side="right", fill="y")
        self.findings_tree.tag_configure("error", foreground=self.colors["danger"])
        self.findings_tree.tag_configure("warn", foreground=self.colors["warning"])
        body.add(findings_box, weight=3)

        detail_box = ttk.Frame(body)
        self.detail_tabs = ttk.Notebook(detail_box)
        self.detail_tabs.pack(fill="both", expand=True)
        self.diff_widget = self._text_tab(self.detail_tabs, "差异预览")
        self.yaml_widget = self._text_tab(self.detail_tabs, "规则源")
        self.report_widget = self._text_tab(self.detail_tabs, "诊断报告")
        body.add(detail_box, weight=2)

        ttk.Label(
            root,
            text=(
                "快捷操作：Ctrl+O 打开项目 · F5 重新检查 · "
                "Ctrl+G 生成 · Ctrl+S 保存报告"
            ),
            style="Muted.TLabel",
            padding=(20, 0, 20, 10),
        ).pack(fill="x")

    def _path_row(
        self,
        parent: ttk.Frame,
        row: int,
        label: str,
        variable: tk.StringVar,
        action: Callable[[], None],
    ) -> None:
        ttk.Label(parent, text=label, width=10).grid(
            row=row, column=0, sticky="w", pady=3
        )
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=(8, 8), pady=3)
        ttk.Button(parent, text="选择…", command=action).grid(
            row=row, column=2, sticky="e", pady=3
        )

    def _text_tab(self, notebook: ttk.Notebook, title: str) -> tk.Text:
        frame = ttk.Frame(notebook, padding=8)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        widget = tk.Text(
            frame,
            wrap=TEXT_WRAP,
            bg=self.colors["panel"],
            fg=self.colors["text"],
            insertbackground=self.colors["text"],
            selectbackground=self.colors["accent_dark"],
            relief="flat",
            borderwidth=0,
            padx=10,
            pady=8,
            font=("TkFixedFont", 10),
        )
        widget.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scroll.set)
        scroll.grid(row=0, column=1, sticky="ns")
        notebook.add(frame, text=title)
        widget.configure(state="disabled")
        return widget

    def _set_text(self, widget: tk.Text, value: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", value)
        widget.configure(state="disabled")

    def _select_tab(self, index: int) -> None:
        self.detail_tabs.tk.call(str(self.detail_tabs), "select", index)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-o>", lambda _event: self.choose_project())
        self.root.bind("<F5>", lambda _event: self.refresh())
        self.root.bind("<Control-g>", lambda _event: self.generate())
        self.root.bind("<Control-s>", lambda _event: self.save_report())

    def _path_values(self) -> tuple[Path, str, Path | None]:
        root = Path(self.project_var.get().strip() or ".").expanduser()
        source = self.source_var.get().strip() or DEFAULT_SOURCE.name
        out_text = self.out_var.get().strip()
        return root, source, Path(out_text).expanduser() if out_text else None

    def _current_source_path(self) -> Path:
        root, source, _ = self._path_values()
        return _resolve_source(root, source)

    def choose_project(self) -> None:
        chosen = filedialog.askdirectory(
            title="选择项目目录",
            initialdir=self.project_var.get() or str(Path.cwd()),
        )
        if chosen:
            self.project_var.set(chosen)
            self.refresh()

    def choose_source(self) -> None:
        root, source, _ = self._path_values()
        initial = self._current_source_path()
        chosen = filedialog.askopenfilename(
            title="选择 YAML 规则源",
            initialdir=str(initial.parent) if initial.parent.exists() else str(root),
            filetypes=CONFIG_FILETYPES,
        )
        if chosen:
            self.source_var.set(chosen)
            self.refresh()

    def choose_output(self) -> None:
        chosen = filedialog.askdirectory(
            title="选择输出目录（留空则输出到规则源目录）",
            initialdir=str(
                Path(self.out_var.get() or self.project_var.get() or Path.cwd())
            ),
        )
        if chosen:
            self.out_var.set(chosen)
            self.refresh()

    def refresh(self) -> None:
        root, source, out_dir = self._path_values()
        workspace = load_workspace(root, source, out_dir=out_dir)
        self.workspace = workspace
        self._render_workspace(workspace)

    def _render_workspace(self, workspace: WorkspaceInfo) -> None:
        tree = self.findings_tree
        for item in tree.get_children():
            tree.delete(item)
        for finding in workspace.findings:
            tree.insert(
                "",
                "end",
                values=(
                    finding.severity,
                    finding.rule,
                    visible(finding.location),
                    visible(finding.message),
                ),
                tags=(finding.severity,),
            )
        if workspace.error:
            self.summary_var.set("配置错误 · 详见诊断报告")
            self.status_var.set("检查失败")
            self._set_text(self.diff_widget, "")
            self._set_text(self.yaml_widget, "")
            self._set_text(self.report_widget, f"配置错误：\n{workspace.error}")
            self._select_tab(2)
            return
        error_count = sum(item.severity == "error" for item in workspace.findings)
        warn_count = sum(item.severity == "warn" for item in workspace.findings)
        state = "需要处理" if workspace.blocked else "通过"
        self.summary_var.set(
            f"{workspace.project_name} · {workspace.rules} 条规则 · "
            f"{len(workspace.targets)} 个目标 · {error_count} 错误 / {warn_count} 告警"
        )
        self.status_var.set(state)
        self._set_text(self.yaml_widget, workspace.source_text)
        self._set_text(self.diff_widget, diff_text(workspace.drift) or "No drift.")
        self._set_text(self.report_widget, report_text(workspace, workspace.drift))
        self._select_tab(0 if workspace.drift else 2)

    def _run_action(self, handler: Callable[[], None]) -> None:
        self.status_var.set("处理中…")
        try:
            handler()
        except (ConfigError, OSError, RuntimeError) as exc:
            self.status_var.set("操作失败")
            self._set_text(self.report_widget, f"操作失败：\n{visible(str(exc))}")
            self._select_tab(2)
        finally:
            if self.status_var.get() == "处理中…":
                self.status_var.set("完成")

    def generate(self) -> None:
        root, source, out_dir = self._path_values()

        def work() -> None:
            result = generate_project(
                root, source, out_dir=out_dir, force=self.force_var.get()
            )
            self.refresh()
            if result.written:
                self.status_var.set(f"已生成 {len(result.written)} 个文件")
            else:
                self.status_var.set("文件已是最新")

        self._run_action(work)

    def import_rules(self) -> None:
        root, source, _ = self._path_values()
        chosen = filedialog.askopenfilenames(
            title="选择已有规则文件",
            initialdir=str(root),
            filetypes=MARKDOWN_FILETYPES,
        )
        if not chosen:
            return
        selected = [Path(item) for item in chosen]
        target_source = source if source != DEFAULT_SOURCE.name else "agents.yaml"

        def work() -> None:
            destination, content = import_project(
                root, selected, source_name=target_source, write=False
            )
            self._set_text(self.yaml_widget, content)
            self._select_tab(1)
            if self.confirm(
                "导入规则", f"将规则写入 {destination}？\n不会覆盖已有文件。"
            ):
                import_project(root, selected, source_name=target_source, write=True)
                self.refresh()
                self.status_var.set(f"已导入到 {destination.name}")

        self._run_action(work)

    def new_source(self) -> None:
        root, source, _ = self._path_values()
        target_source = source if source != DEFAULT_SOURCE.name else "agents.yaml"

        def work() -> None:
            if not self.confirm(
                "新建规则源", f"在 {root / target_source} 创建初始规则源？"
            ):
                return
            init_project(root, target_source, None)
            self.refresh()
            self.status_var.set(f"已创建 {target_source}")

        self._run_action(work)

    def save_report(self) -> None:
        if self.workspace is None:
            self.refresh()
        workspace = self.workspace
        if workspace is None:
            return
        destination = filedialog.asksaveasfilename(
            title="保存诊断报告",
            defaultextension=".txt",
            initialfile="rulecanon-report.txt",
            filetypes=[("文本报告", "*.txt"), ("Markdown", "*.md")],
        )
        if not destination:
            return

        def work() -> None:
            Path(destination).write_text(
                report_text(workspace, workspace.drift, limit=None) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            self.status_var.set(f"已保存 {Path(destination).name}")

        self._run_action(work)

    def confirm(self, title: str, message: str) -> bool:
        if not self.dialogs:
            return True
        return messagebox.askyesno(title, message, parent=self.root)


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="rulecanon-gui")
    parser.add_argument("project", nargs="?", help="Project directory to open.")
    parser.add_argument(
        "--source", default=DEFAULT_SOURCE.name, help="Rule source file name."
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Start, verify the window initializes, then exit automatically.",
    )
    return parser.parse_args(argv)


def _emit(message: str, stream: TextIO | None = None) -> None:
    target: TextIO | None = stream
    if target is None:
        target = sys.stdout if sys.stdout is not None else sys.stderr
    if target is not None:
        print(message, file=target)


def main(argv: Sequence[str] | None = None, *, stdout: TextIO | None = None) -> int:
    _restore_std_streams()
    args = _parse_args(argv)
    if tk is None:
        _emit(
            "rulecanon-gui: Tkinter is not available in this Python installation",
            stdout,
        )
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        _emit(f"rulecanon-gui: cannot open the desktop display: {exc}", stdout)
        return 2
    project = Path(args.project).expanduser() if args.project else Path.cwd()
    if not project.is_dir():
        root.destroy()
        _emit(f"rulecanon-gui: project directory does not exist: {project}", stdout)
        return 2
    app = RulecanonApp(
        root,
        initial_root=project,
        initial_source=args.source,
    )
    if args.smoke:
        try:
            app.refresh()
            workspace = app.workspace
            root.update_idletasks()
        except Exception as exc:
            root.destroy()
            _emit(f"rulecanon-gui smoke: failed: {visible(str(exc))}", stdout)
            return 1
        root.destroy()
        if workspace is None or workspace.error is not None:
            detail = "no workspace" if workspace is None else workspace.error
            _emit(f"rulecanon-gui smoke: failed: {visible(detail or '')}", stdout)
            return 1
        _emit(f"rulecanon-gui smoke: ok ({app_version()})", stdout)
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
