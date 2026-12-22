# -*- coding: utf-8 -*-
"""启动打包后的 EXE、截图并关闭，用于发布前验证。"""

from __future__ import annotations

import ctypes
import subprocess
import time
import zipfile
from ctypes import wintypes
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "dist" / "解压工具.exe"
SAMPLE = ROOT / "tests" / "sample_demo.zip"
SHOT = ROOT / "exe_preview.png"
WINDOW_TITLE = "解压工具 1.0.1"


def find_window_by_title(title: str) -> int:
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        return hwnd
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(handle, _lparam):
        length = user32.GetWindowTextLengthW(handle)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(handle, buffer, length + 1)
            if "解压工具" in buffer.value and user32.IsWindowVisible(handle):
                found.append(handle)
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else 0


def main() -> None:
    with zipfile.ZipFile(SAMPLE, "w") as zf:
        zf.writestr("示例目录/说明.txt", "这是解压工具的示例文件。")
        zf.writestr("hello.txt", "hello")

    user32 = ctypes.windll.user32
    hwnd = find_window_by_title(WINDOW_TITLE)
    proc = None
    if not hwnd:
        proc = subprocess.Popen([str(EXE), str(SAMPLE)])
        deadline = time.time() + 15
        while time.time() < deadline and not hwnd:
            time.sleep(0.25)
            hwnd = find_window_by_title(WINDOW_TITLE)
            if proc.poll() is not None:
                break
    if not hwnd:
        raise RuntimeError("未找到程序窗口")

    try:
        user32.ShowWindow(hwnd, 5)
        user32.SetForegroundWindow(hwnd)
        user32.BringWindowToTop(hwnd)
        time.sleep(0.8)
        rect = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        ImageGrab.grab(bbox=(rect.left, rect.top, rect.right, rect.bottom)).save(SHOT)
        print(f"hwnd={hwnd} screenshot={SHOT}")
    finally:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)
        time.sleep(1.0)
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main()