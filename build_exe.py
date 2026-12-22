# -*- coding: utf-8 -*-
"""使用 PyInstaller 构建单文件 Windows EXE。"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def _has_pyinstaller(prefix: list[str]) -> bool:
    try:
        return (
            subprocess.run(
                prefix + ["-c", "import PyInstaller"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=0x08000000 if sys.platform == "win32" else 0,
                timeout=15,
            ).returncode
            == 0
        )
    except (OSError, subprocess.TimeoutExpired):
        return False


def find_builder() -> list[str] | None:
    if _has_pyinstaller([sys.executable]):
        return [sys.executable]

    py_launcher = shutil.which("py")
    if py_launcher:
        for version in ("3.13", "3.12", "3.11", "3.10"):
            prefix = [py_launcher, f"-{version}"]
            if _has_pyinstaller(prefix):
                return prefix

    candidates = [
        shutil.which("python3.13"),
        shutil.which("python3.12"),
        shutil.which("python3.11"),
        r"C:\Program Files\Python312\python.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists() and _has_pyinstaller([candidate]):
            return [candidate]
    return None


def main() -> int:
    root = Path(__file__).resolve().parent
    icon = root / "icon.ico"
    entry = root / "archive_extractor.pyw"
    version_file = root / "version_info.txt"

    for path in (entry, icon, version_file):
        if not path.exists():
            print(f"缺少文件：{path}")
            return 1

    builder = find_builder()
    if not builder:
        print("未找到可用的 PyInstaller。")
        print("请先执行：python -m pip install pyinstaller")
        return 1

    cmd = builder + [
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "解压工具",
        "--icon",
        str(icon),
        "--add-data",
        f"{icon};.",
        "--version-file",
        str(version_file),
        "--distpath",
        str(root / "dist"),
        "--workpath",
        str(root / "build"),
        "--specpath",
        str(root),
        str(entry),
    ]
    print("使用 Python：", " ".join(builder))
    print("开始构建……")
    code = subprocess.call(cmd, cwd=root)
    if code == 0:
        exe = root / "dist" / "解压工具.exe"
        if exe.exists():
            print(f"构建完成：{exe}")
    return code


if __name__ == "__main__":
    raise SystemExit(main())