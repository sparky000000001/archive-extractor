# -*- coding: utf-8 -*-
"""Windows 拖放功能测试。"""

from __future__ import annotations

import ctypes
import os
import sys
import time
import unittest
from ctypes import wintypes
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from windows_drop import WM_DROPFILES, WindowsDropTarget


class DROPFILES(ctypes.Structure):
    _fields_ = [
        ("pFiles", wintypes.DWORD),
        ("pt", wintypes.POINT),
        ("fNC", wintypes.BOOL),
        ("fWide", wintypes.BOOL),
    ]


def make_hdrop(paths: list[str]):
    """构造 Windows WM_DROPFILES 使用的 HDROP。"""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    payload = ("\0".join(paths) + "\0\0").encode("utf-16-le")
    header_size = ctypes.sizeof(DROPFILES)
    handle = kernel32.GlobalAlloc(0x0042, header_size + len(payload))  # GHND
    if not handle:
        raise RuntimeError("GlobalAlloc failed")
    pointer = kernel32.GlobalLock(handle)
    if not pointer:
        raise RuntimeError("GlobalLock failed")
    header = DROPFILES(header_size, wintypes.POINT(0, 0), False, True)
    ctypes.memmove(pointer, ctypes.byref(header), header_size)
    ctypes.memmove(pointer + header_size, payload, len(payload))
    kernel32.GlobalUnlock(handle)
    return handle


@unittest.skipUnless(os.name == "nt", "Windows only")
class WindowsDropTests(unittest.TestCase):
    def test_query_paths_from_hdrop(self) -> None:
        target = WindowsDropTarget.__new__(WindowsDropTarget)
        handle = make_hdrop([r"C:\demo\a.zip", r"C:\demo\b.7z"])
        try:
            paths = target._query_paths(wintypes.HANDLE(handle))
        finally:
            ctypes.WinDLL("shell32").DragFinish(wintypes.HANDLE(handle))
        self.assertEqual(paths, [r"C:\demo\a.zip", r"C:\demo\b.7z"])

    def test_tk_window_receives_wm_dropfiles(self) -> None:
        import tempfile
        import tkinter as tk
        import zipfile

        from archive_extractor import DecompressApp

        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "dropped.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                zf.writestr("a.txt", "dropped")

            app = DecompressApp()
            try:
                self.assertTrue(app._drop_target.installed)
                handle = make_hdrop([str(archive)])
                user32 = ctypes.WinDLL("user32", use_last_error=True)
                user32.SendMessageW.argtypes = [
                    wintypes.HWND,
                    wintypes.UINT,
                    wintypes.WPARAM,
                    wintypes.LPARAM,
                ]
                user32.SendMessageW.restype = ctypes.c_ssize_t
                user32.SendMessageW(
                    wintypes.HWND(app._drop_target._hwnd),
                    WM_DROPFILES,
                    wintypes.WPARAM(handle),
                    wintypes.LPARAM(0),
                )
                deadline = time.time() + 5
                while time.time() < deadline and app.archive_var.get() != str(archive):
                    app.update_idletasks()
                    app.update()
                    time.sleep(0.05)
                self.assertEqual(app.archive_var.get(), str(archive))
            finally:
                try:
                    app._drop_target.uninstall()
                except Exception:
                    pass
                app.destroy()


if __name__ == "__main__":
    unittest.main()