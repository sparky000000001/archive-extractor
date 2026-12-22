# -*- coding: utf-8 -*-
"""图形界面端到端冒烟测试：选择 ZIP 并真正执行解压。"""

from __future__ import annotations

import tempfile
import time
import zipfile
from pathlib import Path

import archive_extractor as app_module


def pump_until(app, predicate, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        app.update_idletasks()
        app.update()
        if predicate():
            return True
        time.sleep(0.05)
    return False


def main() -> None:
    app_module.messagebox.showinfo = lambda *args, **kwargs: None
    app_module.messagebox.showerror = lambda *args, **kwargs: None
    app_module.messagebox.showwarning = lambda *args, **kwargs: None

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        archive = tmp_path / "gui_smoke.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("hello.txt", "gui extraction works")
            zf.writestr("dir/data.txt", "nested")

        out = tmp_path / "out"
        app = app_module.DecompressApp()
        try:
            app._on_files_dropped([str(archive)])
            if not pump_until(app, lambda: app._last_listed_archive == str(archive), 10):
                raise RuntimeError("GUI drop handling timed out")
            app.output_var.set(str(out))
            app.create_subfolder_var.set(False)
            app.open_after_var.set(False)
            app.start_extract()
            if not pump_until(app, lambda: not app._busy, 15):
                raise RuntimeError("GUI extraction timed out")
            result_file = out / "hello.txt"
            if not result_file.exists():
                raise RuntimeError("GUI extraction did not create hello.txt")
            print(result_file.read_text(encoding="utf-8"))
            print("GUI_SMOKE_OK")
        finally:
            app.destroy()


if __name__ == "__main__":
    main()