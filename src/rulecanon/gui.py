"""Local desktop interface for inspecting, importing, and generating rules."""

from __future__ import annotations

import argparse
import base64
import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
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
from rulecanon.gui_text import (
    Language,
    error_text,
    finding_message,
    system_language,
    text,
)
from rulecanon.importer import import_markdown
from rulecanon.report import text_report, visible
from rulecanon.scaffold import create_source, initialize_source

APP_NAME = "rulecanon"
WINDOW_SIZE = "1240x820"
MIN_SIZE = (1040, 680)
TEXT_WRAP: Literal["word"] = "word"


@dataclass(frozen=True)
class WorkspaceInfo:
    """Read-only summary rendered after a project path is opened."""

    root: Path
    source: Path
    revision: str
    project_name: str = ""
    rules: int = 0
    targets: tuple[str, ...] = ()
    findings: tuple[Finding, ...] = ()
    drift: tuple[Drift, ...] = ()
    source_text: str = ""
    blocked: bool = True
    error: str | None = None
    selected_targets: tuple[str, ...] = ()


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
    targets: tuple[str, ...] | None = None,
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
            error=str(exc),
        )
    revision = "0"
    try:
        revision = str(source_path.stat().st_mtime_ns)
    except OSError:
        pass
    workspace = WorkspaceInfo(root=base, source=source_path, revision=revision)
    try:
        source = load_source(source_path)
        configured = tuple(source.config.targets)
        selected = tuple(
            name for name in configured if targets is None or name in targets
        )
        # Keep the selector usable even if one of the outputs cannot be read.
        workspace = replace(
            workspace,
            project_name=source.config.project.name,
            rules=len(source.config.rules),
            targets=configured,
            selected_targets=selected,
            source_text=source.text,
        )
        scope = None if selected == configured else selected
        planned = plan_files(source, out_dir, scope) if selected else []
        drifts = find_drift(planned, preview=True)
        findings = inspect(source, planned, ALL_RULES)
    except (ConfigError, OSError, RuntimeError) as exc:
        return replace(workspace, error=str(exc))
    return replace(
        workspace,
        findings=tuple(findings),
        drift=tuple(drifts),
        blocked=blocking(findings, source.config.lint.fail_on),
    )


def diff_text(
    drifts: Sequence[Drift], *, limit: int | None = 12_000, lang: Language = "zh-CN"
) -> str:
    """Join drift previews with a hard display cap so huge projects stay responsive."""
    if not drifts:
        return ""
    chunks: list[str] = []
    remaining = limit if limit is not None else None
    for item in drifts:
        header = f"{visible(str(item.path))}: {text(lang, item.status)}\n"
        body = "\n".join(visible(line) for line in item.diff.split("\n"))
        block = header + (body + "\n" if body else "")
        if remaining is not None and len(block) >= remaining:
            marker = f"\n{text(lang, 'truncated')}\n"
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
    lang: Language = "zh-CN",
) -> str:
    if workspace.error:
        return f"{text(lang, 'config_error')}\n{error_text(workspace.error, lang)}"
    if lang == "en":
        report = text_report(workspace.findings)
    else:
        report = "\n".join(
            f"{visible(item.location)}: {text(lang, item.severity)} "
            f"[{item.rule}] {finding_message(item, lang)}"
            for item in workspace.findings
        )
    sections = [report or text(lang, "no_findings")]
    if drifts:
        rendered = diff_text(drifts, limit=limit, lang=lang)
        if rendered:
            sections.append(rendered)
    return "\n\n".join(sections).strip()


def generate_project(
    root: Path,
    source_name: str = DEFAULT_SOURCE.name,
    *,
    out_dir: Path | None = None,
    force: bool = False,
    targets: tuple[str, ...] | None = None,
) -> GenerateResult:
    """Render and write configured targets, returning written paths and drift."""
    source_path = _resolve_source(root.expanduser().resolve(), source_name)
    source = load_source(source_path)
    # All targets also check for managed files from disabled adapters.
    scope = targets
    if targets is not None and set(targets) == set(source.config.targets):
        scope = None
    planned = plan_files(source, out_dir, scope)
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


def app_title(lang: Language = "zh-CN") -> str:
    return f"{APP_NAME} {app_version()} · {text(lang, 'title')}"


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
        lang: Language | None = None,
    ) -> None:
        self.lang: Language = lang or system_language()
        if tk is None or ttk is None:
            raise RuntimeError(text(self.lang, "no_tk"))
        self.root = root
        self.dialogs = dialogs
        self.colors = _style(root)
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
        self.all_targets_var = tk.BooleanVar(value=False)
        self.target_vars: dict[str, tk.BooleanVar] = {}
        self.target_buttons: dict[str, ttk.Checkbutton] = {}
        self._source_input: tuple[Path, str] | None = None
        self.status_var = tk.StringVar()
        self.summary_var = tk.StringVar()
        self._status_key = "ready"
        self._status_fields: dict[str, object] = {}
        self._action_error: str | None = None
        self._labels: dict[str, tk.StringVar] = {}
        self.workspace: WorkspaceInfo | None = None
        self._build()
        self.set_language(self.lang)
        self._bind_shortcuts()
        if initial_root is not None:
            root.after(0, self.refresh)

    def _label(self, key: str) -> tk.StringVar:
        if key not in self._labels:
            self._labels[key] = tk.StringVar(value=text(self.lang, key))
        return self._labels[key]

    def _status(self, key: str, **fields: object) -> None:
        self._status_key = key
        self._status_fields = fields
        self.status_var.set(text(self.lang, key, **fields))

    def set_language(self, lang: Language) -> None:
        """Relabel in place without loading the project or replacing a YAML preview."""
        self.lang = lang
        self.root.title(app_title(lang))
        for key, label in self._labels.items():
            label.set(text(lang, key))
        for column in ("severity", "rule", "location", "message"):
            self.findings_tree.heading(column, text=text(lang, column))
        for index, key in enumerate(("diff", "source", "report")):
            self.detail_tabs.tk.call(
                str(self.detail_tabs), "tab", index, "-text", text(lang, key)
            )
        self._status(self._status_key, **self._status_fields)
        if self.workspace is not None:
            self._render_diagnostics(self.workspace)
        else:
            self.summary_var.set(text(lang, "no_project"))
        if self._action_error is not None:
            self._show_action_error(self._action_error)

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
            textvariable=self._label("subtitle"),
            style="Muted.TLabel",
            font=("TkDefaultFont", 12),
        ).pack(side="left", padx=(8, 0))
        self.language_button = ttk.Button(
            header,
            textvariable=self._label("switch"),
            command=lambda: self.set_language(
                "en" if self.lang == "zh-CN" else "zh-CN"
            ),
        )
        self.language_button.pack(side="right", padx=(12, 0))
        ttk.Label(header, textvariable=self.status_var, style="Muted.TLabel").pack(
            side="right"
        )

        toolbar = ttk.Frame(root, padding=(20, 6, 20, 8))
        toolbar.pack(fill="x")
        self.action_buttons: dict[str, ttk.Button] = {}

        def add_button(
            key: str, command: Callable[[], None], *, style: str = "TButton"
        ) -> None:
            button = ttk.Button(
                toolbar, textvariable=self._label(key), command=command, style=style
            )
            button.pack(side="left", padx=(0, 8))
            self.action_buttons[key] = button

        add_button("open_project", self.choose_project)
        add_button("refresh", self.refresh)
        add_button("generate", self.generate, style="Accent.TButton")
        add_button("import", self.import_rules)
        add_button("init", self.new_source)
        add_button("save_report", self.save_report)

        paths = ttk.Frame(root, padding=(20, 0, 20, 12))
        paths.pack(fill="x")
        self._path_row(paths, 0, "project", self.project_var, self.choose_project)
        self._path_row(paths, 1, "source", self.source_var, self.choose_source)
        self._path_row(paths, 2, "output", self.out_var, self.choose_output)
        paths.columnconfigure(1, weight=1)

        targets = ttk.Frame(root, padding=(20, 0, 20, 8))
        targets.pack(fill="x")
        ttk.Label(targets, textvariable=self._label("targets"), width=14).pack(
            side="left"
        )
        self.all_targets_button = ttk.Checkbutton(
            targets,
            textvariable=self._label("all_targets"),
            variable=self.all_targets_var,
            command=self._toggle_all_targets,
            state="disabled",
        )
        self.all_targets_button.pack(side="left", padx=(8, 14))
        self.target_box = ttk.Frame(targets)
        self.target_box.pack(side="left", fill="x", expand=True)

        summary = ttk.Frame(root, padding=(20, 0, 20, 10))
        summary.pack(fill="x")
        ttk.Checkbutton(
            summary,
            textvariable=self._label("force"),
            variable=self.force_var,
        ).pack(side="right")
        ttk.Label(summary, textvariable=self.summary_var, style="Muted.TLabel").pack(
            side="left"
        )

        body = ttk.Panedwindow(root, orient="vertical")
        body.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        findings_box = ttk.Frame(body)
        columns = ("severity", "rule", "location", "message")
        self.findings_tree = ttk.Treeview(
            findings_box, columns=columns, show="headings", selectmode="browse"
        )
        columns_spec = (
            ("severity", 72, "center"),
            ("rule", 130, "w"),
            ("location", 220, "w"),
            ("message", 640, "w"),
        )
        for column, width, anchor in columns_spec:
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
        self.diff_widget = self._text_tab(self.detail_tabs)
        self.yaml_widget = self._text_tab(self.detail_tabs)
        self.report_widget = self._text_tab(self.detail_tabs)
        body.add(detail_box, weight=2)

        ttk.Label(
            root,
            textvariable=self._label("shortcuts"),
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
        ttk.Label(parent, textvariable=self._label(label), width=14).grid(
            row=row, column=0, sticky="w", pady=3
        )
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", padx=(8, 8), pady=3)
        ttk.Button(parent, textvariable=self._label("browse"), command=action).grid(
            row=row, column=2, sticky="e", pady=3
        )

    def _text_tab(self, notebook: ttk.Notebook) -> tk.Text:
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
        notebook.add(frame)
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
            title=text(self.lang, "choose_project"),
            initialdir=self.project_var.get() or str(Path.cwd()),
        )
        if chosen:
            self.project_var.set(chosen)
            self.refresh()

    def choose_source(self) -> None:
        root, source, _ = self._path_values()
        initial = self._current_source_path()
        chosen = filedialog.askopenfilename(
            title=text(self.lang, "choose_source"),
            initialdir=str(initial.parent) if initial.parent.exists() else str(root),
            filetypes=[
                (text(self.lang, "yaml_files"), "*.yaml *.yml"),
                (text(self.lang, "all_files"), "*.*"),
            ],
        )
        if chosen:
            self.source_var.set(chosen)
            self.refresh()

    def choose_output(self) -> None:
        chosen = filedialog.askdirectory(
            title=text(self.lang, "choose_output"),
            initialdir=str(
                Path(self.out_var.get() or self.project_var.get() or Path.cwd())
            ),
        )
        if chosen:
            self.out_var.set(chosen)
            self.refresh()

    def _selected_targets(self) -> tuple[str, ...]:
        return tuple(name for name, var in self.target_vars.items() if var.get())

    def _toggle_all_targets(self) -> None:
        for var in self.target_vars.values():
            var.set(self.all_targets_var.get())
        self.refresh()

    def _render_targets(self, workspace: WorkspaceInfo) -> None:
        if tuple(self.target_vars) != workspace.targets:
            for button in self.target_buttons.values():
                button.destroy()
            self.target_buttons.clear()
            self.target_vars.clear()
            for index, name in enumerate(workspace.targets):
                var = tk.BooleanVar()
                button = ttk.Checkbutton(
                    self.target_box, text=name, variable=var, command=self.refresh
                )
                button.grid(row=index // 6, column=index % 6, sticky="w", padx=(0, 10))
                self.target_vars[name] = var
                self.target_buttons[name] = button
        for name, var in self.target_vars.items():
            var.set(name in workspace.selected_targets)
        self.all_targets_var.set(
            bool(workspace.targets) and workspace.selected_targets == workspace.targets
        )
        self.all_targets_button.state(
            ["!disabled" if workspace.targets else "disabled"]
        )
        self.action_buttons["generate"].state(
            ["!disabled" if workspace.selected_targets else "disabled"]
        )

    def refresh(self) -> None:
        root, source, out_dir = self._path_values()
        targets = None
        if self._source_input == (root, source) and self.target_vars:
            targets = self._selected_targets()
        workspace = load_workspace(root, source, out_dir=out_dir, targets=targets)
        self._source_input = (root, source)
        self.workspace = workspace
        self._render_workspace(workspace)

    def _render_workspace(self, workspace: WorkspaceInfo) -> None:
        self._action_error = None
        self._render_targets(workspace)
        tree = self.findings_tree
        for item in tree.get_children():
            tree.delete(item)
        for index, finding in enumerate(workspace.findings):
            tree.insert("", "end", iid=str(index), tags=(finding.severity,))
        self._set_text(self.yaml_widget, workspace.source_text)
        self._render_diagnostics(workspace)
        if workspace.error:
            self._status("check_failed")
        elif not workspace.selected_targets:
            self._status("select_targets")
        else:
            self._status("blocked" if workspace.blocked else "passed")
        self._select_tab(0 if workspace.drift else 2)

    def _render_diagnostics(self, workspace: WorkspaceInfo) -> None:
        for index, finding in enumerate(workspace.findings):
            self.findings_tree.item(
                str(index),
                values=(
                    text(self.lang, finding.severity),
                    finding.rule,
                    visible(finding.location),
                    visible(finding_message(finding, self.lang)),
                ),
            )
        self._set_text(
            self.report_widget, report_text(workspace, workspace.drift, lang=self.lang)
        )
        if workspace.error:
            self.summary_var.set(text(self.lang, "invalid"))
            self._set_text(self.diff_widget, "")
            return
        error_count = sum(item.severity == "error" for item in workspace.findings)
        warn_count = sum(item.severity == "warn" for item in workspace.findings)
        self.summary_var.set(
            text(
                self.lang,
                "summary",
                project=workspace.project_name,
                rules=workspace.rules,
                targets=f"{len(workspace.selected_targets)}/{len(workspace.targets)}",
                errors=error_count,
                warnings=warn_count,
            )
        )
        empty = "no_drift" if workspace.selected_targets else "select_targets"
        self._set_text(
            self.diff_widget,
            diff_text(workspace.drift, lang=self.lang) or text(self.lang, empty),
        )

    def _show_action_error(self, detail: str) -> None:
        self._action_error = detail
        self._set_text(
            self.report_widget,
            f"{text(self.lang, 'failed')}\n{error_text(detail, self.lang)}",
        )

    def _run_action(self, handler: Callable[[], None]) -> None:
        self._status("busy")
        try:
            handler()
        except (ConfigError, OSError, RuntimeError) as exc:
            self._status("failed")
            self._show_action_error(str(exc))
            self._select_tab(2)
        else:
            if self._status_key == "busy":
                self._status("done")

    def generate(self) -> None:
        root, source, out_dir = self._path_values()
        if self._source_input != (root, source):
            self.refresh()
            if self.target_vars:
                self._status("review_targets")
            return
        selected = self._selected_targets()
        if self.target_vars and not selected:
            self._status("select_targets")
            return

        def work() -> None:
            result = generate_project(
                root,
                source,
                out_dir=out_dir,
                force=self.force_var.get(),
                targets=selected,
            )
            self.refresh()
            if result.written:
                self._status("generated", count=len(result.written))
            else:
                self._status("current")

        self._run_action(work)

    def import_rules(self) -> None:
        root, source, _ = self._path_values()
        chosen = filedialog.askopenfilenames(
            title=text(self.lang, "choose_import"),
            initialdir=str(root),
            filetypes=[
                (text(self.lang, "rule_files"), "*.md *.markdown *.mdc *.yaml *.yml"),
                (text(self.lang, "all_files"), "*.*"),
            ],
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
                text(self.lang, "import_title"),
                text(self.lang, "import_prompt", path=destination),
            ):
                import_project(root, selected, source_name=target_source, write=True)
                self.refresh()
                self._status("imported", name=destination.name)

        self._run_action(work)

    def new_source(self) -> None:
        root, source, _ = self._path_values()
        target_source = source if source != DEFAULT_SOURCE.name else "agents.yaml"

        def work() -> None:
            if not self.confirm(
                text(self.lang, "init_title"),
                text(self.lang, "init_prompt", path=root / target_source),
            ):
                return
            init_project(root, target_source, None)
            self.refresh()
            self._status("created", name=target_source)

        self._run_action(work)

    def save_report(self) -> None:
        if self.workspace is None:
            self.refresh()
        workspace = self.workspace
        if workspace is None:
            return
        destination = filedialog.asksaveasfilename(
            title=text(self.lang, "save_as"),
            defaultextension=".txt",
            initialfile="rulecanon-report.txt",
            filetypes=[(text(self.lang, "text_files"), "*.txt"), ("Markdown", "*.md")],
        )
        if not destination:
            return

        def work() -> None:
            Path(destination).write_text(
                report_text(workspace, workspace.drift, limit=None, lang=self.lang)
                + "\n",
                encoding="utf-8",
                newline="\n",
            )
            self._status("saved", name=Path(destination).name)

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
        "--lang",
        choices=("zh-CN", "en"),
        default=system_language(),
        help="Interface language (default: system language, English fallback).",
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
    lang: Language = args.lang
    if tk is None:
        _emit(f"rulecanon-gui: {text(lang, 'no_tk')}", stdout)
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        _emit(f"rulecanon-gui: {text(lang, 'display_error')}: {exc}", stdout)
        return 2
    project = Path(args.project).expanduser() if args.project else Path.cwd()
    if not project.is_dir():
        root.destroy()
        _emit(f"rulecanon-gui: {text(lang, 'missing_project')}: {project}", stdout)
        return 2
    app = RulecanonApp(
        root,
        initial_root=project,
        initial_source=args.source,
        lang=lang,
    )
    if args.smoke:
        try:
            app.refresh()
            workspace = app.workspace
            root.update_idletasks()
        except Exception as exc:
            root.destroy()
            _emit(f"rulecanon-gui smoke: failed: {error_text(str(exc), lang)}", stdout)
            return 1
        root.destroy()
        if workspace is None or workspace.error is not None:
            detail = text(lang, "no_project") if workspace is None else workspace.error
            _emit(
                f"rulecanon-gui smoke: failed: {error_text(detail or '', lang)}", stdout
            )
            return 1
        _emit(f"rulecanon-gui smoke: ok ({app_version()})", stdout)
        return 0
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
