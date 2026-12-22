# -*- coding: utf-8 -*-
"""Windows 文件拖放支持。

Tkinter 本身不处理资源管理器的 WM_DROPFILES 消息。这里通过 Win32
DragAcceptFiles + 子类化窗口过程来接收拖入的文件/文件夹，不依赖第三方包。
"""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from typing import Callable

WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4
GA_ROOT = 2

if os.name == "nt":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    _LRESULT = ctypes.c_ssize_t
    _WNDPROC = ctypes.WINFUNCTYPE(
        _LRESULT,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )
    _SetWindowLongPtr = getattr(_user32, "SetWindowLongPtrW", None) or _user32.SetWindowLongW

    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.GetAncestor.restype = wintypes.HWND
    _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _SetWindowLongPtr.restype = ctypes.c_ssize_t
    _user32.CallWindowProcW.argtypes = [
        ctypes.c_void_p,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    _user32.CallWindowProcW.restype = _LRESULT
    _shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
    _shell32.DragAcceptFiles.restype = None
    _shell32.DragQueryFileW.argtypes = [
        wintypes.HANDLE,
        wintypes.UINT,
        wintypes.LPWSTR,
        wintypes.UINT,
    ]
    _shell32.DragQueryFileW.restype = wintypes.UINT
    _shell32.DragFinish.argtypes = [wintypes.HANDLE]
    _shell32.DragFinish.restype = None


class WindowsDropTarget:
    """给 Tk 顶层窗口安装 WM_DROPFILES 拖放处理。"""

    def __init__(self, root, callback: Callable[[list[str]], None]) -> None:
        self.root = root
        self.callback = callback
        self.installed = False
        self._hwnd = 0
        self._old_proc = 0
        self._new_proc = None
        if os.name == "nt":
            self._install()

    def _install(self) -> None:
        self.root.update_idletasks()
        hwnd = self.root.winfo_id()
        top = _user32.GetAncestor(hwnd, GA_ROOT)
        self._hwnd = int(top or hwnd)
        if not self._hwnd:
            return

        self._new_proc = _WNDPROC(self._wnd_proc)
        new_ptr = ctypes.cast(self._new_proc, ctypes.c_void_p).value or 0
        old = _SetWindowLongPtr(self._hwnd, GWLP_WNDPROC, ctypes.c_ssize_t(new_ptr))
        if not old:
            return
        self._old_proc = int(old)
        _shell32.DragAcceptFiles(self._hwnd, True)
        self.installed = True

    def uninstall(self) -> None:
        if not self.installed or not self._hwnd:
            return
        try:
            _shell32.DragAcceptFiles(self._hwnd, False)
            if self._old_proc:
                _SetWindowLongPtr(self._hwnd, GWLP_WNDPROC, ctypes.c_ssize_t(self._old_proc))
        finally:
            self.installed = False
            self._hwnd = 0
            self._old_proc = 0
            self._new_proc = None

    def _wnd_proc(self, hwnd, msg, wparam, lparam):
        if msg == WM_DROPFILES:
            hdrop = wintypes.HANDLE(wparam)
            try:
                paths = self._query_paths(hdrop)
                if paths:
                    self.callback(paths)
            except Exception:
                # 拖放回调不能把异常抛回 Windows 的消息循环。
                pass
            finally:
                _shell32.DragFinish(hdrop)
            return 0

        if self._old_proc:
            return _user32.CallWindowProcW(
                ctypes.c_void_p(self._old_proc), hwnd, msg, wparam, lparam
            )
        return _user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _query_paths(self, hdrop) -> list[str]:
        count = int(_shell32.DragQueryFileW(hdrop, 0xFFFFFFFF, None, 0))
        paths: list[str] = []
        for index in range(count):
            length = int(_shell32.DragQueryFileW(hdrop, index, None, 0))
            if length <= 0:
                continue
            buffer = ctypes.create_unicode_buffer(length + 1)
            written = int(_shell32.DragQueryFileW(hdrop, index, buffer, length + 1))
            if written:
                paths.append(buffer.value)
        return paths