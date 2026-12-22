#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解压工具 Windows 图形界面。"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import extractor_core as core
from windows_drop import WindowsDropTarget

APP_TITLE = "解压工具"
APP_VERSION = "1.0.1"

BG = "#f3f5f9"
CARD = "#ffffff"
TEXT = "#1f2937"
MUTED = "#6b7280"
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
BORDER = "#e5e7eb"
SUCCESS = "#15803d"
DANGER = "#b91c1c"
FONT = "Microsoft YaHei UI"


def enable_high_dpi() -> None:
    if os.name != "nt":
        return
    try:
        from ctypes import windll

        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def resource_path(relative: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, relative)


class CheckRow(tk.Frame):
    """自绘复选框，避免 ttk 主题把勾选显示成叉号。"""

    def __init__(self, parent, text: str, variable: tk.BooleanVar, bg: str = CARD) -> None:
        super().__init__(parent, bg=bg, bd=0, highlightthickness=0, takefocus=1)
        self.variable = variable
        self._enabled = True
        self._bg = bg

        self.canvas = tk.Canvas(
            self, width=18, height=18, bg=bg, bd=0, highlightthickness=0, takefocus=0
        )
        self.canvas.pack(side="left")
        self.label = tk.Label(self, text=text, bg=bg, fg=TEXT, font=(FONT, 9), cursor="hand2")
        self.label.pack(side="left", padx=(6, 0))

        for widget in (self, self.canvas, self.label):
            widget.bind("<Button-1>", self._toggle)
        self.bind("<space>", self._toggle)
        self.bind("<Return>", self._toggle)
        self.bind("<FocusIn>", lambda _event: self._draw(focus=True))
        self.bind("<FocusOut>", lambda _event: self._draw(focus=False))
        self.variable.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _toggle(self, _event=None):
        if not self._enabled:
            return "break"
        self.variable.set(not self.variable.get())
        return "break"

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self.canvas.configure(cursor="hand2" if enabled else "arrow")
        self.label.configure(fg=TEXT if enabled else "#9ca3af", cursor="hand2" if enabled else "arrow")
        self._draw()

    def _draw(self, focus: bool = False) -> None:
        self.canvas.delete("all")
        checked = bool(self.variable.get())
        enabled = self._enabled
        if focus and enabled:
            border = ACCENT
        else:
            border = "#94a3b8" if enabled else "#d1d5db"
        fill = ACCENT if (checked and enabled) else ("#ffffff" if enabled else "#f3f4f6")
        self.canvas.create_rectangle(1, 1, 17, 17, outline=border, fill=fill, width=2)
        if checked:
            self.canvas.create_line(
                4,
                9,
                8,
                13,
                14,
                5,
                fill="white" if enabled else "#9ca3af",
                width=2,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
            )


class DecompressApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_TITLE} {APP_VERSION}")
        self.geometry("980x820")
        self.minsize(820, 660)
        self.configure(bg=BG)
        self._set_icon()

        self._events: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._busy = False
        self._listing = False
        self._current_format = ""
        self._last_listed_archive = ""
        self._pending_inspect = False

        self._build_style()
        self._build_ui()
        self._drop_target = WindowsDropTarget(self, self._on_files_dropped)
        self._bind_shortcuts()
        self.after(80, self._poll_events)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        if len(sys.argv) > 1 and os.path.isfile(sys.argv[1]):
            self.after(150, lambda: self.set_archive(sys.argv[1], inspect=True))

    def _set_icon(self) -> None:
        try:
            self.iconbitmap(resource_path("icon.ico"))
        except Exception:
            pass

    # ---------- 样式 ----------

    def _build_style(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", font=(FONT, 10), background=BG, foreground=TEXT)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=CARD)
        style.configure("Title.TLabel", font=(FONT, 21, "bold"), background=BG, foreground=TEXT)
        style.configure("Subtitle.TLabel", font=(FONT, 10), background=BG, foreground=MUTED)
        style.configure("CardTitle.TLabel", font=(FONT, 10, "bold"), background=CARD, foreground=TEXT)
        style.configure("Hint.TLabel", font=(FONT, 9), background=CARD, foreground=MUTED)
        style.configure("Status.TLabel", font=(FONT, 9), background=BG, foreground=MUTED)
        style.configure("Card.TCheckbutton", background=CARD, foreground=TEXT)
        style.map(
            "Card.TCheckbutton",
            background=[("active", CARD)],
            foreground=[("disabled", "#9ca3af")],
        )
        style.configure("TEntry", padding=6, fieldbackground="white")
        style.map("TEntry", fieldbackground=[("disabled", "#f3f4f6")])
        style.configure("TButton", padding=(12, 6), font=(FONT, 9))
        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="white",
            padding=(20, 9),
            font=(FONT, 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", ACCENT_HOVER), ("disabled", "#93c5fd")],
            foreground=[("disabled", "white")],
        )
        style.configure("Secondary.TButton", background="#eef2ff", foreground=ACCENT)
        style.map("Secondary.TButton", background=[("active", "#dbeafe"), ("disabled", "#f3f4f6")])
        style.configure("Quiet.TButton", foreground=DANGER)
        style.map("Quiet.TButton", foreground=[("disabled", "#d1d5db")])
        style.configure(
            "Treeview",
            rowheight=28,
            fieldbackground=CARD,
            background=CARD,
            borderwidth=0,
            font=(FONT, 9),
        )
        style.configure(
            "Treeview.Heading",
            font=(FONT, 9, "bold"),
            background="#f8fafc",
            foreground="#475569",
            relief="flat",
            padding=(8, 8),
        )
        style.map(
            "Treeview",
            background=[("selected", "#dbeafe")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "TProgressbar",
            troughcolor="#e5e7eb",
            background=ACCENT,
            thickness=10,
            borderwidth=0,
        )

    def _card(self, parent) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=CARD,
            bd=0,
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=BORDER,
        )

    # ---------- 界面 ----------

    def _build_ui(self) -> None:
        outer = tk.Frame(self, bg=BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(18, 10))

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x")
        tk.Label(header, text="解压工具", bg=BG, fg=TEXT, font=(FONT, 21, "bold")).pack(anchor="w")
        tk.Label(
            header,
            text="选择或拖入压缩包，一键安全解压。支持 ZIP、TAR、GZ、7Z、RAR 等常见格式。",
            bg=BG,
            fg=MUTED,
            font=(FONT, 10),
        ).pack(anchor="w", pady=(2, 0))

        self._build_file_card(outer)
        self._build_option_card(outer)
        self._build_action_row(outer)

        footer = tk.Label(
            outer,
            text="内置 ZIP/TAR 校验：阻止 ../ 路径穿越；符号链接和特殊文件默认跳过。",
            bg=BG,
            fg=MUTED,
            font=(FONT, 8),
        )
        footer.pack(side="bottom", fill="x", pady=(8, 0))

        self._build_content_card(outer)

    def _build_file_card(self, parent) -> None:
        card = self._card(parent)
        card.pack(fill="x", pady=(16, 0))
        card.columnconfigure(1, weight=1)

        ttk.Label(card, text="压缩包", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", padx=(16, 12), pady=(13, 5)
        )
        self.archive_var = tk.StringVar()
        self.archive_entry = ttk.Entry(card, textvariable=self.archive_var)
        self.archive_entry.grid(row=0, column=1, sticky="ew", pady=(13, 5))
        self.choose_archive_btn = ttk.Button(card, text="选择文件…", command=self.choose_archive)
        self.choose_archive_btn.grid(row=0, column=2, padx=(10, 16), pady=(13, 5))

        ttk.Label(card, text="解压到", style="CardTitle.TLabel").grid(
            row=1, column=0, sticky="w", padx=(16, 12), pady=5
        )
        self.output_var = tk.StringVar()
        self.output_var.trace_add("write", lambda *_: self._update_output_hint())
        self.output_entry = ttk.Entry(card, textvariable=self.output_var)
        self.output_entry.grid(row=1, column=1, sticky="ew", pady=5)
        self.choose_output_btn = ttk.Button(card, text="选择目录…", command=self.choose_output)
        self.choose_output_btn.grid(row=1, column=2, padx=(10, 16), pady=5)

        self.create_subfolder_var = tk.BooleanVar(value=True)
        self.create_subfolder_var.trace_add("write", lambda *_: self._update_output_hint())
        self.subfolder_check = CheckRow(
            card,
            "在目标目录中创建同名子文件夹",
            self.create_subfolder_var,
        )
        self.subfolder_check.grid(row=2, column=1, sticky="w", pady=(0, 3))

        self.output_hint_var = tk.StringVar(value="实际输出：—")
        self.output_hint = ttk.Label(card, textvariable=self.output_hint_var, style="Hint.TLabel")
        self.output_hint.grid(row=3, column=1, columnspan=2, sticky="w", pady=(0, 12))

        ttk.Label(
            card,
            text="支持：ZIP / JAR / APK / TAR / TAR.GZ / TGZ / TAR.BZ2 / TAR.XZ / GZ / BZ2 / XZ / 7Z / RAR",
            style="Hint.TLabel",
        ).grid(row=4, column=0, columnspan=3, sticky="w", padx=16, pady=(0, 13))

    def _build_option_card(self, parent) -> None:
        card = self._card(parent)
        card.pack(fill="x", pady=(12, 0))
        card.columnconfigure(1, weight=1)

        ttk.Label(card, text="密码", style="CardTitle.TLabel").grid(
            row=0, column=0, sticky="w", padx=(16, 12), pady=13
        )
        self.password_var = tk.StringVar()
        self.password_entry = ttk.Entry(card, textvariable=self.password_var, show="*", width=24)
        self.password_entry.grid(row=0, column=1, sticky="w", pady=13)
        ttk.Label(card, text="加密 ZIP / 7Z / RAR 才需要填写", style="Hint.TLabel").grid(
            row=0, column=2, sticky="w", padx=(10, 16), pady=13
        )

        self.overwrite_var = tk.BooleanVar(value=True)
        self.overwrite_check = CheckRow(card, "覆盖已有文件", self.overwrite_var)
        self.overwrite_check.grid(row=1, column=1, sticky="w", pady=(0, 13))

        self.open_after_var = tk.BooleanVar(value=True)
        self.open_after_check = CheckRow(card, "完成后打开输出文件夹", self.open_after_var)
        self.open_after_check.grid(row=1, column=2, sticky="w", padx=(10, 16), pady=(0, 13))

    def _build_action_row(self, parent) -> None:
        row = tk.Frame(parent, bg=BG)
        row.pack(fill="x", pady=(12, 0))
        row.columnconfigure(0, weight=1)

        left = tk.Frame(row, bg=BG)
        left.grid(row=0, column=0, sticky="ew", padx=(0, 16))
        left.columnconfigure(0, weight=1)

        self.progress = ttk.Progressbar(left, mode="determinate", maximum=100, value=0)
        self.progress.grid(row=0, column=0, sticky="ew", pady=(4, 4))

        self.status_var = tk.StringVar(value="就绪。请选择或拖入要解压的压缩包。")
        self.status_label = tk.Label(
            left, textvariable=self.status_var, bg=BG, fg=MUTED, font=(FONT, 9), anchor="w"
        )
        self.status_label.grid(row=1, column=0, sticky="w")

        buttons = tk.Frame(row, bg=BG)
        buttons.grid(row=0, column=1, sticky="e")
        self.cancel_btn = ttk.Button(
            buttons, text="取消", style="Quiet.TButton", command=self.cancel_extract, state="disabled"
        )
        self.cancel_btn.pack(side="left", padx=(0, 8))
        self.inspect_btn = ttk.Button(
            buttons, text="查看内容", style="Secondary.TButton", command=self.inspect_archive
        )
        self.inspect_btn.pack(side="left", padx=(0, 8))
        self.extract_btn = ttk.Button(
            buttons, text="开始解压", style="Accent.TButton", command=self.start_extract
        )
        self.extract_btn.pack(side="left")

    def _build_content_card(self, parent) -> None:
        card = self._card(parent)
        card.pack(fill="both", expand=True, pady=(12, 0))
        card.columnconfigure(0, weight=1)
        card.rowconfigure(1, weight=1)

        top = tk.Frame(card, bg=CARD)
        top.grid(row=0, column=0, sticky="ew", padx=16, pady=(11, 7))
        top.columnconfigure(0, weight=1)
        ttk.Label(top, text="压缩包内容", style="CardTitle.TLabel").grid(row=0, column=0, sticky="w")
        self.count_var = tk.StringVar(value="尚未查看")
        ttk.Label(top, textvariable=self.count_var, style="Hint.TLabel").grid(
            row=0, column=1, sticky="e"
        )

        tree_frame = tk.Frame(card, bg=CARD)
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        tree_frame.columnconfigure(0, weight=1)
        tree_frame.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(
            tree_frame,
            columns=("name", "size", "type"),
            show="headings",
            selectmode="browse",
        )
        self.tree.heading("name", text="名称")
        self.tree.heading("size", text="大小")
        self.tree.heading("type", text="类型")
        self.tree.column("name", width=560, minwidth=240, stretch=True)
        self.tree.column("size", width=110, minwidth=80, stretch=False, anchor="e")
        self.tree.column("type", width=110, minwidth=80, stretch=False, anchor="center")
        self.tree.tag_configure("muted", foreground=MUTED)
        self.tree.tag_configure("encrypted", foreground="#b45309")
        self.tree.grid(row=0, column=0, sticky="nsew")

        yscroll = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        xscroll.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self._tree_message("选择或拖入压缩包后点击“查看内容”，或直接开始解压。")

    def _bind_shortcuts(self) -> None:
        self.bind("<Control-o>", lambda _event: self.choose_archive())
        self.bind("<F5>", lambda _event: self.inspect_archive())
        self.bind("<Control-Return>", lambda _event: self.start_extract())
        self.bind("<Escape>", lambda _event: self.cancel_extract())

    # ---------- 基本动作 ----------

    def choose_archive(self) -> None:
        path = filedialog.askopenfilename(
            title="选择压缩包",
            filetypes=[
                (
                    "压缩包",
                    "*.zip *.jar *.apk *.7z *.rar *.tar *.tar.gz *.tgz *.tar.bz2 *.tbz2 *.tar.xz *.txz *.gz *.bz2 *.xz",
                ),
                ("所有文件", "*.*"),
            ],
        )
        if path:
            self.set_archive(path)

    def choose_output(self) -> None:
        initial = self.output_var.get().strip() or os.getcwd()
        path = filedialog.askdirectory(title="选择解压目录", initialdir=initial)
        if path:
            self.output_var.set(os.path.normpath(path))
            self._update_output_hint()

    def set_archive(self, path: str, inspect: bool = True) -> None:
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            messagebox.showerror(APP_TITLE, f"文件不存在：\n{path}")
            return
        self.archive_var.set(path)
        self.output_var.set(os.path.dirname(path))
        self._current_format = ""
        self._last_listed_archive = ""
        self._tree_message("正在准备读取压缩包内容…")
        self.count_var.set("尚未查看")
        self.status_var.set("已选择压缩包。正在检查格式…")
        self.status_label.configure(fg=MUTED)
        self._update_output_hint()
        if inspect:
            self._request_inspect()

    def _final_output_dir(self) -> str:
        archive = self.archive_var.get().strip()
        base = self.output_var.get().strip()
        if not base:
            return ""
        if archive and self.create_subfolder_var.get():
            return os.path.join(base, core.strip_archive_suffix(os.path.basename(archive)))
        return base

    def _update_output_hint(self) -> None:
        final = self._final_output_dir()
        self.output_hint_var.set(f"实际输出：{final}" if final else "实际输出：—")

    # ---------- 查看内容 ----------

    def _request_inspect(self) -> None:
        if self._listing:
            self._pending_inspect = True
            return
        self.inspect_archive()

    def inspect_archive(self) -> None:
        if self._busy or self._listing:
            return
        self._pending_inspect = False
        archive = self.archive_var.get().strip()
        if not archive or not os.path.isfile(archive):
            messagebox.showwarning(APP_TITLE, "请先选择一个存在的压缩包。")
            return

        self._listing = True
        self.inspect_btn.configure(state="disabled")
        self.status_var.set("正在读取压缩包内容…")
        self.status_label.configure(fg=MUTED)
        self._tree_message("正在读取压缩包内容…")
        password = self.password_var.get() or None
        thread = threading.Thread(
            target=self._list_worker, args=(archive, password), daemon=True
        )
        thread.start()

    def _list_worker(self, archive: str, password: str | None) -> None:
        try:
            fmt = core.detect_format(archive)
            entries = core.list_archive(archive, password)
            self._events.put(("list_done", archive, fmt, entries))
        except Exception as exc:  # noqa: BLE001 - 需要把错误传回 UI
            self._events.put(("list_error", archive, str(exc)))

    def _on_list_done(self, archive: str, fmt: str, entries) -> None:
        self._listing = False
        self.inspect_btn.configure(state="normal")
        if archive != self.archive_var.get().strip():
            if self._pending_inspect:
                self._pending_inspect = False
                self.after(0, self.inspect_archive)
            return
        self._current_format = fmt
        self._last_listed_archive = archive
        total = len(entries)
        if total:
            self._fill_tree(entries)
            self.status_var.set(f"格式：{core.format_label(fmt)}，共 {total} 项。")
            self.status_label.configure(fg=MUTED)
        elif fmt in ("7z", "rar"):
            self._tree_message("无法列出内容（可能需要安装 7-Zip），仍可尝试解压。")
            self.count_var.set("无法列出")
            self.status_var.set("已识别格式，但无法列出内容（可能需要安装 7-Zip）。仍可尝试解压。")
            self.status_label.configure(fg="#b45309")
        else:
            self._fill_tree(entries)
            self.status_var.set("压缩包为空，或没有可读取的条目。")
            self.status_label.configure(fg=MUTED)

    def _on_list_error(self, archive: str, message: str) -> None:
        self._listing = False
        self.inspect_btn.configure(state="normal")
        if archive != self.archive_var.get().strip():
            if self._pending_inspect:
                self._pending_inspect = False
                self.after(0, self.inspect_archive)
            return
        self._tree_message("读取失败。")
        self.count_var.set("读取失败")
        self.status_var.set("读取压缩包内容失败。")
        self.status_label.configure(fg=DANGER)
        messagebox.showerror(APP_TITLE, message)

    def _tree_message(self, text: str) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.tree.insert("", "end", values=(text, "", ""), tags=("muted",))

    def _fill_tree(self, entries) -> None:
        for item in self.tree.get_children():
            self.tree.delete(item)
        if not entries:
            self._tree_message("压缩包中没有可显示的条目。")
            self.count_var.set("0 项")
            return

        limit = 2000
        for entry in entries[:limit]:
            if entry.is_dir:
                kind = "文件夹"
                size = ""
            elif entry.encrypted:
                kind = "加密文件"
                size = core.human_size(entry.size)
            else:
                kind = "文件"
                size = core.human_size(entry.size)
            tags = ("encrypted",) if entry.encrypted else ()
            self.tree.insert("", "end", values=(entry.name, size, kind), tags=tags)

        if len(entries) > limit:
            self.tree.insert(
                "",
                "end",
                values=(f"…… 其余 {len(entries) - limit} 项未显示", "", ""),
                tags=("muted",),
            )
            self.count_var.set(f"显示前 {limit} 项 / 共 {len(entries)} 项")
        else:
            self.count_var.set(f"共 {len(entries)} 项")

    # ---------- 解压 ----------

    def start_extract(self) -> None:
        if self._busy:
            return
        archive = self.archive_var.get().strip()
        if not archive or not os.path.isfile(archive):
            messagebox.showwarning(APP_TITLE, "请先选择要解压的压缩包。")
            return
        output_base = self.output_var.get().strip()
        if not output_base:
            messagebox.showwarning(APP_TITLE, "请选择解压目录。")
            return
        output = self._final_output_dir()
        if not output:
            messagebox.showwarning(APP_TITLE, "解压目录无效。")
            return

        try:
            os.makedirs(output, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"无法创建输出目录：\n{exc}")
            return

        self._cancel.clear()
        self._set_busy(True)
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=100, value=0)
        self.status_var.set("准备解压…")
        self.status_label.configure(fg=MUTED)

        password = self.password_var.get() or None
        overwrite = bool(self.overwrite_var.get())
        thread = threading.Thread(
            target=self._extract_worker,
            args=(archive, output, password, overwrite),
            daemon=True,
        )
        thread.start()

    def _extract_worker(
        self, archive: str, output: str, password: str | None, overwrite: bool
    ) -> None:
        try:
            result = core.extract_archive(
                archive,
                output,
                password=password,
                overwrite=overwrite,
                progress=lambda done, total, name: self._events.put(
                    ("progress", done, total, name)
                ),
                cancel_event=self._cancel,
            )
            self._events.put(("done", result))
        except core.ExtractionCancelled:
            self._events.put(("cancelled",))
        except Exception as exc:  # noqa: BLE001 - 需要把错误传回 UI
            self._events.put(("error", str(exc)))

    def cancel_extract(self) -> None:
        if self._busy:
            self._cancel.set()
            self.cancel_btn.configure(state="disabled")
            self.status_var.set("正在取消…")
            self.status_label.configure(fg="#b45309")

    def _on_progress(self, done: int, total: int, name: str) -> None:
        if total > 0:
            if str(self.progress.cget("mode")) != "determinate":
                self.progress.stop()
                self.progress.configure(mode="determinate")
            self.progress.configure(maximum=total, value=min(done, total))
            self.status_var.set(f"正在解压 {done}/{total}：{name}")
        else:
            if str(self.progress.cget("mode")) != "indeterminate":
                self.progress.configure(mode="indeterminate")
                self.progress.start(12)
            self.status_var.set(name)

    def _on_done(self, result) -> None:
        self._set_busy(False)
        self.progress.stop()
        self.progress.configure(mode="determinate", maximum=100, value=100)
        self.status_var.set(
            f"完成：{result.files} 个文件，跳过 {result.skipped} 个，用时 {result.duration:.1f} 秒。"
        )
        self.status_label.configure(fg=SUCCESS)

        lines = [
            f"解压完成。",
            f"",
            f"输出目录：{result.output_dir}",
            f"文件数量：{result.files}",
            f"跳过数量：{result.skipped}",
            f"使用引擎：{result.backend}",
            f"耗时：{result.duration:.1f} 秒",
        ]
        if result.warnings:
            lines.extend(["", f"警告 {len(result.warnings)} 条："])
            lines.extend(f"• {warning}" for warning in result.warnings[:8])
            if len(result.warnings) > 8:
                lines.append(f"…… 其余 {len(result.warnings) - 8} 条警告未显示")
        messagebox.showinfo(APP_TITLE, "\n".join(lines))

        if self.open_after_var.get() and os.path.isdir(result.output_dir):
            try:
                os.startfile(result.output_dir)
            except OSError:
                pass

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        self.progress.stop()
        self.progress.configure(mode="determinate", value=0)
        self.status_var.set("解压失败。")
        self.status_label.configure(fg=DANGER)
        messagebox.showerror(APP_TITLE, message)

    def _on_cancelled(self) -> None:
        self._set_busy(False)
        self.progress.stop()
        self.progress.configure(mode="determinate", value=0)
        self.status_var.set("已取消解压。")
        self.status_label.configure(fg="#b45309")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        for widget in (
            self.archive_entry,
            self.choose_archive_btn,
            self.output_entry,
            self.choose_output_btn,
            self.password_entry,
            self.inspect_btn,
            self.extract_btn,
        ):
            widget.configure(state=state)
        for check in (self.subfolder_check, self.overwrite_check, self.open_after_check):
            check.set_enabled(not busy)
        self.cancel_btn.configure(state="normal" if busy else "disabled")

    def _poll_events(self) -> None:
        try:
            while True:
                event = self._events.get_nowait()
                kind = event[0]
                if kind == "progress":
                    self._on_progress(event[1], event[2], event[3])
                elif kind == "list_done":
                    self._on_list_done(event[1], event[2], event[3])
                elif kind == "list_error":
                    self._on_list_error(event[1], event[2])
                elif kind == "done":
                    self._on_done(event[1])
                elif kind == "error":
                    self._on_error(event[1])
                elif kind == "cancelled":
                    self._on_cancelled()
        except queue.Empty:
            pass
        self.after(80, self._poll_events)

    def _on_files_dropped(self, paths: list[str]) -> None:
        if self._busy:
            messagebox.showwarning(APP_TITLE, "正在解压，请完成或取消后再拖入新文件。")
            return
        files = [os.path.abspath(path) for path in paths if os.path.isfile(path)]
        dirs = [os.path.abspath(path) for path in paths if os.path.isdir(path)]
        if not files:
            if dirs:
                self.output_var.set(dirs[0])
                self._update_output_hint()
                self.status_var.set(f"已设置输出目录：{dirs[0]}")
                self.status_label.configure(fg=MUTED)
            return
        self.set_archive(files[0], inspect=True)
        if dirs:
            self.output_var.set(dirs[0])
            self._update_output_hint()
        if len(files) > 1:
            self.status_var.set(f"已拖入 {len(files)} 个文件，当前只载入第一个：{os.path.basename(files[0])}")
            self.status_label.configure(fg="#b45309")

    def _on_close(self) -> None:
        if self._busy:
            if not messagebox.askyesno(APP_TITLE, "正在解压，确定要退出吗？"):
                return
            self._cancel.set()
        try:
            self._drop_target.uninstall()
        except Exception:
            pass
        self.destroy()


def main() -> None:
    enable_high_dpi()
    app = DecompressApp()
    app.mainloop()


if __name__ == "__main__":
    main()