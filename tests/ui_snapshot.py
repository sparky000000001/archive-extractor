# -*- coding: utf-8 -*-
"""生成 README 用的界面预览图。"""

from __future__ import annotations

import tempfile
import time
import zipfile
from pathlib import Path

from PIL import ImageGrab

import archive_extractor as app_module


def main() -> None:
    app_module.enable_high_dpi()
    app = app_module.DecompressApp()

    root = Path(__file__).resolve().parents[1]
    sample_dir = root / "tests" / "示例"
    sample_dir.mkdir(parents=True, exist_ok=True)
    sample = sample_dir / "旅行照片.zip"
    with zipfile.ZipFile(sample, "w") as zf:
        zf.writestr("海滩/日落.jpg", b"demo")
        zf.writestr("海滩/合影.png", b"demo")
        zf.writestr("行程说明.txt", "第一天：出发\n第二天：海边\n")
        zf.writestr("预算表.xlsx", b"demo")

    app.set_archive(str(sample))
    deadline = time.time() + 6
    while time.time() < deadline and (app._listing or not app._last_listed_archive):
        app.update_idletasks()
        app.update()
        time.sleep(0.05)
    app.update_idletasks()
    app.update()
    app.lift()
    app.focus_force()
    time.sleep(0.8)
    app.update()

    x, y = app.winfo_rootx(), app.winfo_rooty()
    w, h = app.winfo_width(), app.winfo_height()
    out = root / "preview.png"
    ImageGrab.grab(bbox=(x, y, x + w, y + h)).save(out)
    print(out)

    app.destroy()


if __name__ == "__main__":
    main()