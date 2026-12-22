#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解压工具核心逻辑。

支持 ZIP、TAR 系列、GZIP/BZIP2/XZ 单文件，以及通过本机 7-Zip / WinRAR
后端解压 7z、RAR。所有路径都会做目录穿越校验，避免 Zip Slip 类问题。
"""

from __future__ import annotations

import argparse
import bz2
import gzip
import lzma
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

APP_NAME = "解压工具"
CHUNK_SIZE = 1024 * 1024
_CANCEL_CHECK_INTERVAL = 0.05

ProgressCallback = Optional[Callable[[int, int, str], None]]


class ArchiveError(Exception):
    """可向用户展示的解压错误。"""


class ExtractionCancelled(ArchiveError):
    """用户主动取消。"""


@dataclass
class EntryInfo:
    name: str
    size: int = 0
    is_dir: bool = False
    encrypted: bool = False


@dataclass
class ExtractResult:
    archive: str
    output_dir: str
    files: int = 0
    skipped: int = 0
    warnings: list[str] = field(default_factory=list)
    backend: str = "内置"
    duration: float = 0.0

    def add_warning(self, message: str) -> None:
        if len(self.warnings) < 100:
            self.warnings.append(message)


_7Z_MAGIC = b"7z\xbc\xaf\x27\x1c"
_RAR_MAGIC = b"Rar!\x1a\x07"
_ZIP_MAGICS = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_GZIP_MAGIC = b"\x1f\x8b"
_BZIP2_MAGIC = b"BZh"
_XZ_MAGIC = b"\xfd7zXZ\x00"

_TAR_SUFFIXES = (
    ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz", ".tar",
)
_SINGLE_SUFFIXES = (".gz", ".bz2", ".xz")
_KNOWN_SUFFIXES = (
    ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz",
    ".zip", ".jar", ".apk", ".epub", ".7z", ".rar", ".tar",
    ".gz", ".bz2", ".xz",
)

_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_WIN_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')


def human_size(size: int) -> str:
    """把字节数格式化为易读文本。"""
    if size < 0:
        return "-"
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} TB"


def strip_archive_suffix(name: str) -> str:
    """去掉常见的压缩包后缀，得到可读的文件夹名。"""
    lower = name.lower()
    for suffix in sorted(_KNOWN_SUFFIXES, key=len, reverse=True):
        if lower.endswith(suffix):
            return name[: -len(suffix)] or "解压结果"
    return name or "解压结果"


def suggest_output_dir(archive: str, base_dir: Optional[str] = None) -> str:
    """建议输出目录：基准目录下使用压缩包同名文件夹。"""
    archive_path = Path(archive)
    base = Path(base_dir) if base_dir else archive_path.parent
    return str(base / strip_archive_suffix(archive_path.name))


def _read_magic(path: str, count: int = 8) -> bytes:
    try:
        with open(path, "rb") as handle:
            return handle.read(count)
    except OSError:
        return b""


def _is_tarfile(path: str) -> bool:
    try:
        return tarfile.is_tarfile(path)
    except (OSError, tarfile.TarError):
        return False


def detect_format(path: str) -> str:
    """返回 zip / tar / tar.gz / gzip / bzip2 / xz / 7z / rar / unknown。"""
    archive = Path(path)
    if not archive.is_file():
        raise ArchiveError(f"文件不存在：{path}")

    magic = _read_magic(path)
    lower = archive.name.lower()

    if magic.startswith(_ZIP_MAGICS):
        return "zip"
    if magic.startswith(_7Z_MAGIC):
        return "7z"
    if magic.startswith(_RAR_MAGIC):
        return "rar"

    if magic.startswith(_GZIP_MAGIC):
        return "tar.gz" if _is_tarfile(path) else "gzip"
    if magic.startswith(_BZIP2_MAGIC):
        return "tar.bz2" if _is_tarfile(path) else "bzip2"
    if magic.startswith(_XZ_MAGIC):
        return "tar.xz" if _is_tarfile(path) else "xz"

    if _is_tarfile(path):
        return "tar"

    # 少数空压缩包或特殊扩展名没有典型 magic，退回扩展名判断。
    if lower.endswith((".tar.gz", ".tgz")):
        return "tar.gz"
    if lower.endswith((".tar.bz2", ".tbz2")):
        return "tar.bz2"
    if lower.endswith((".tar.xz", ".txz")):
        return "tar.xz"
    if lower.endswith(".tar"):
        return "tar"
    if lower.endswith((".zip", ".jar", ".apk", ".epub")):
        return "zip"
    if lower.endswith(".gz"):
        return "gzip"
    if lower.endswith(".bz2"):
        return "bzip2"
    if lower.endswith(".xz"):
        return "xz"
    if lower.endswith(".7z"):
        return "7z"
    if lower.endswith(".rar"):
        return "rar"
    return "unknown"


def format_label(fmt: str) -> str:
    return {
        "zip": "ZIP / JAR / APK",
        "tar": "TAR",
        "tar.gz": "TAR.GZ",
        "tar.bz2": "TAR.BZ2",
        "tar.xz": "TAR.XZ",
        "gzip": "GZIP 单文件",
        "bzip2": "BZIP2 单文件",
        "xz": "XZ 单文件",
        "7z": "7Z",
        "rar": "RAR",
    }.get(fmt, "未知格式")


def find_7z() -> Optional[str]:
    names = ("7z.exe", "7z", "7za.exe", "7za", "7zr.exe", "7zr")
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
        r"C:\Program Files\NanaZip\NanaZip.exe",
        r"C:\Program Files\NanaZip\7z.exe",
    ]
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def find_unrar() -> Optional[str]:
    found = shutil.which("unrar.exe") or shutil.which("unrar")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\WinRAR\UnRAR.exe",
        r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def find_winrar() -> Optional[str]:
    found = shutil.which("WinRAR.exe") or shutil.which("WinRAR")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\WinRAR\WinRAR.exe",
        r"C:\Program Files (x86)\WinRAR\WinRAR.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _sanitize_component(part: str) -> str:
    part = _INVALID_WIN_CHARS.sub("_", part).rstrip(" .")
    if not part:
        return "_"
    stem = part.split(".")[0].upper()
    if stem in _WINDOWS_RESERVED:
        part = "_" + part
    return part


def safe_destination(root: str, member_name: str) -> str:
    """把压缩包内路径映射到 root 下，并阻止绝对路径和 ../ 穿越。"""
    name = str(member_name).replace("\\", "/")
    if not name:
        raise ArchiveError("压缩包包含空路径")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ArchiveError(f"拒绝绝对路径：{member_name}")

    parts: list[str] = []
    for raw in name.split("/"):
        if raw in ("", "."):
            continue
        if raw == "..":
            raise ArchiveError(f"拒绝目录穿越路径：{member_name}")
        parts.append(_sanitize_component(raw))
    if not parts:
        raise ArchiveError(f"无效路径：{member_name}")

    root_abs = os.path.abspath(root)
    target = os.path.abspath(os.path.join(root_abs, *parts))
    try:
        common = os.path.commonpath([root_abs, target])
        if os.path.normcase(common) != os.path.normcase(root_abs):
            raise ArchiveError(f"路径越界：{member_name}")
    except ValueError as exc:
        raise ArchiveError(f"路径越界：{member_name}") from exc
    return target


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)


def _check_cancel(cancel_event) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise ExtractionCancelled("已取消解压")


def _report(progress: ProgressCallback, done: int, total: int, name: str) -> None:
    if progress:
        try:
            progress(done, total, name)
        except Exception:
            # 进度 UI 异常不能中断真正的解压工作。
            pass


def _write_stream(src, dst: str, overwrite: bool, cancel_event) -> bool:
    """流式写入文件，返回是否实际写入。先写 .part 再原子替换。"""
    if os.path.isdir(dst):
        return False
    if os.path.exists(dst) and not overwrite:
        return False

    _ensure_parent(dst)
    tmp = f"{dst}.{os.getpid()}.part"
    try:
        with open(tmp, "wb") as out:
            while True:
                _check_cancel(cancel_event)
                chunk = src.read(CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(tmp, dst)
        return True
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _zip_password(password: Optional[str]) -> Optional[bytes]:
    if not password:
        return None
    return password.encode("utf-8")


def _extract_zip(
    archive: str,
    output_dir: str,
    result: ExtractResult,
    password: Optional[str],
    overwrite: bool,
    progress: ProgressCallback,
    cancel_event,
) -> None:
    pwd = _zip_password(password)
    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        total = len(infos)
        for index, info in enumerate(infos, 1):
            _check_cancel(cancel_event)
            _report(progress, index - 1, total, info.filename)
            try:
                if info.is_dir() or info.filename.endswith("/"):
                    os.makedirs(safe_destination(output_dir, info.filename), exist_ok=True)
                    continue

                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    result.add_warning(f"跳过符号链接：{info.filename}")
                    result.skipped += 1
                    continue

                if info.flag_bits & 0x1 and not pwd:
                    result.add_warning(f"跳过加密文件（未输入密码）：{info.filename}")
                    result.skipped += 1
                    continue

                dst = safe_destination(output_dir, info.filename)
                try:
                    with zf.open(info, pwd=pwd) as src:
                        wrote = _write_stream(src, dst, overwrite, cancel_event)
                    if wrote:
                        result.files += 1
                    else:
                        result.skipped += 1
                except RuntimeError as exc:
                    message = str(exc)
                    if "password" in message.lower() or "encrypted" in message.lower():
                        raise ArchiveError("ZIP 密码错误，或该文件需要密码。") from exc
                    raise
            except ArchiveError as exc:
                if "密码" in str(exc):
                    raise
                result.add_warning(str(exc))
                result.skipped += 1
            except (NotImplementedError, zipfile.BadZipFile, OSError, EOFError) as exc:
                result.add_warning(f"无法解压 {info.filename}：{exc}")
                result.skipped += 1
            _report(progress, index, total, info.filename)
        result.backend = "ZIP 内置"


def _extract_tar(
    archive: str,
    output_dir: str,
    result: ExtractResult,
    overwrite: bool,
    progress: ProgressCallback,
    cancel_event,
) -> None:
    with tarfile.open(archive, "r:*") as tf:
        members = tf.getmembers()
        total = len(members)
        for index, member in enumerate(members, 1):
            _check_cancel(cancel_event)
            _report(progress, index - 1, total, member.name)
            try:
                if member.isdir():
                    os.makedirs(safe_destination(output_dir, member.name), exist_ok=True)
                    continue
                if member.issym() or member.islnk():
                    result.add_warning(f"跳过链接：{member.name}")
                    result.skipped += 1
                    continue
                if not member.isfile():
                    result.add_warning(f"跳过特殊文件：{member.name}")
                    result.skipped += 1
                    continue

                dst = safe_destination(output_dir, member.name)
                src = tf.extractfile(member)
                if src is None:
                    result.add_warning(f"无法读取：{member.name}")
                    result.skipped += 1
                    continue
                with src:
                    wrote = _write_stream(src, dst, overwrite, cancel_event)
                if wrote:
                    result.files += 1
                else:
                    result.skipped += 1
            except ArchiveError as exc:
                result.add_warning(str(exc))
                result.skipped += 1
            except (OSError, tarfile.TarError, EOFError) as exc:
                result.add_warning(f"无法解压 {member.name}：{exc}")
                result.skipped += 1
            _report(progress, index, total, member.name)
        result.backend = "TAR 内置"


def _extract_single_stream(
    archive: str,
    output_dir: str,
    fmt: str,
    result: ExtractResult,
    overwrite: bool,
    progress: ProgressCallback,
    cancel_event,
) -> None:
    name = Path(archive).name
    lower = name.lower()
    opener = {"gzip": gzip.open, "bzip2": bz2.open, "xz": lzma.open}[fmt]
    for suffix in _SINGLE_SUFFIXES:
        if lower.endswith(suffix):
            out_name = name[: -len(suffix)] or (name + ".out")
            break
    else:
        out_name = name + ".out"

    _report(progress, 0, 1, out_name)
    dst = safe_destination(output_dir, out_name)
    with opener(archive, "rb") as src:
        wrote = _write_stream(src, dst, overwrite, cancel_event)
    if wrote:
        result.files += 1
    else:
        result.skipped += 1
    result.backend = fmt.upper() + " 内置"
    _report(progress, 1, 1, out_name)


def _creation_flags() -> int:
    return 0x08000000 if os.name == "nt" else 0


def _run_backend(
    cmd: list[str],
    result: ExtractResult,
    progress: ProgressCallback,
    cancel_event,
    backend_name: str,
) -> None:
    _report(progress, 0, 0, f"{backend_name} 正在解压...")
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=_creation_flags(),
        )
    except OSError as exc:
        raise ArchiveError(f"无法启动 {backend_name}：{exc}") from exc

    while proc.poll() is None:
        if cancel_event is not None and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise ExtractionCancelled("已取消解压")
        time.sleep(0.1)

    output, _ = proc.communicate()
    if proc.returncode not in (0, 1):
        tail = (output or "").strip().splitlines()[-8:]
        detail = "\n".join(tail) if tail else f"退出码 {proc.returncode}"
        raise ArchiveError(f"{backend_name} 解压失败：\n{detail}")
    if proc.returncode == 1 and output:
        result.add_warning(f"{backend_name} 返回警告：\n{output.strip()[-1500:]}")
    result.backend = backend_name
    _report(progress, 1, 1, "完成")


def _extract_7z(
    archive: str,
    output_dir: str,
    result: ExtractResult,
    password: Optional[str],
    progress: ProgressCallback,
    cancel_event,
) -> None:
    exe = find_7z()
    if not exe:
        raise ArchiveError(
            "未找到 7-Zip。请安装 7-Zip（https://www.7-zip.org/），"
            "或先用系统压缩软件把 7z 转成 ZIP。"
        )
    cmd = [exe, "x", archive, f"-o{output_dir}", "-y", "-bso0", "-bsp0"]
    cmd.append(f"-p{password}" if password else "-p-")
    _run_backend(cmd, result, progress, cancel_event, "7-Zip")


def _extract_rar(
    archive: str,
    output_dir: str,
    result: ExtractResult,
    password: Optional[str],
    progress: ProgressCallback,
    cancel_event,
) -> None:
    seven = find_7z()
    if seven:
        cmd = [seven, "x", archive, f"-o{output_dir}", "-y", "-bso0", "-bsp0"]
        cmd.append(f"-p{password}" if password else "-p-")
        _run_backend(cmd, result, progress, cancel_event, "7-Zip")
        return

    unrar = find_unrar()
    if unrar:
        cmd = [unrar, "x", "-o+", "-y"]
        cmd.append(f"-p{password}" if password else "-p-")
        cmd.extend([archive, output_dir + os.sep])
        _run_backend(cmd, result, progress, cancel_event, "UnRAR")
        return

    winrar = find_winrar()
    if winrar:
        cmd = [winrar, "x", "-ibck", "-o+", "-y"]
        cmd.append(f"-p{password}" if password else "-p-")
        cmd.extend([archive, output_dir + os.sep])
        _run_backend(cmd, result, progress, cancel_event, "WinRAR")
        return

    raise ArchiveError(
        "解压 RAR 需要本机安装 7-Zip 或 WinRAR。"
        "安装后重新打开本程序即可。"
    )


def extract_archive(
    archive: str,
    output_dir: str,
    password: Optional[str] = None,
    overwrite: bool = True,
    progress: ProgressCallback = None,
    cancel_event=None,
) -> ExtractResult:
    """解压压缩包到 output_dir，返回统计信息。"""
    archive = os.path.abspath(archive)
    output_dir = os.path.abspath(output_dir)
    fmt = detect_format(archive)
    if fmt == "unknown":
        raise ArchiveError("无法识别这个压缩包格式。支持 ZIP、TAR、GZ、BZ2、XZ、7Z、RAR。")

    os.makedirs(output_dir, exist_ok=True)
    result = ExtractResult(archive=archive, output_dir=output_dir)
    started = time.time()

    if fmt == "zip":
        _extract_zip(archive, output_dir, result, password, overwrite, progress, cancel_event)
    elif fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
        _extract_tar(archive, output_dir, result, overwrite, progress, cancel_event)
    elif fmt in ("gzip", "bzip2", "xz"):
        _extract_single_stream(archive, output_dir, fmt, result, overwrite, progress, cancel_event)
    elif fmt == "7z":
        _extract_7z(archive, output_dir, result, password, progress, cancel_event)
    elif fmt == "rar":
        _extract_rar(archive, output_dir, result, password, progress, cancel_event)

    result.duration = time.time() - started
    _report(progress, 1, 1, "完成")
    return result


def list_archive(archive: str, password: Optional[str] = None) -> list[EntryInfo]:
    """列出压缩包内容。7z/RAR 会尝试使用本机 7-Zip。"""
    fmt = detect_format(archive)
    if fmt == "zip":
        entries: list[EntryInfo] = []
        with zipfile.ZipFile(archive) as zf:
            for info in zf.infolist():
                entries.append(
                    EntryInfo(
                        name=info.filename,
                        size=info.file_size,
                        is_dir=info.is_dir() or info.filename.endswith("/"),
                        encrypted=bool(info.flag_bits & 0x1),
                    )
                )
        return entries

    if fmt in ("tar", "tar.gz", "tar.bz2", "tar.xz"):
        entries = []
        with tarfile.open(archive, "r:*") as tf:
            for member in tf.getmembers():
                entries.append(
                    EntryInfo(
                        name=member.name,
                        size=member.size,
                        is_dir=member.isdir(),
                        encrypted=False,
                    )
                )
        return entries

    if fmt in ("gzip", "bzip2", "xz"):
        name = Path(archive).name
        for suffix in _SINGLE_SUFFIXES:
            if name.lower().endswith(suffix):
                name = name[: -len(suffix)] or (name + ".out")
                break
        try:
            size = os.path.getsize(archive)
        except OSError:
            size = 0
        return [EntryInfo(name=name, size=size, is_dir=False)]

    if fmt in ("7z", "rar"):
        exe = find_7z()
        if not exe:
            return []
        cmd = [exe, "l", "-slt", ("-p" + password) if password else "-p-", archive]
        try:
            proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_creation_flags(),
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired):
            return []
        entries = []
        current: dict[str, str] = {}

        def flush() -> None:
            path = current.get("Path", "").strip()
            if not path:
                return
            if path == archive or path == os.path.basename(archive):
                return
            attrs = current.get("Attributes", "")
            encrypted = current.get("Encrypted", "-").strip() == "+"
            entries.append(
                EntryInfo(
                    name=path,
                    size=int(current.get("Size", "0") or 0),
                    is_dir=("D" in attrs) or path.endswith(("/", "\\")),
                    encrypted=encrypted,
                )
            )

        for line in (proc.stdout or "").splitlines():
            if not line.strip():
                flush()
                current = {}
            elif " = " in line:
                key, value = line.split(" = ", 1)
                current[key.strip()] = value
        flush()
        # 7z 的列表会包含一些元数据行，按名称去重。
        seen = set()
        unique = []
        for entry in entries:
            key = entry.name.lower()
            if key not in seen:
                seen.add(key)
                unique.append(entry)
        return unique

    raise ArchiveError("无法识别这个压缩包格式。")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="解压 ZIP / TAR / GZ / BZ2 / XZ / 7Z / RAR")
    parser.add_argument("archive", help="压缩包路径")
    parser.add_argument("-o", "--output", help="输出目录；默认在压缩包旁创建同名文件夹")
    parser.add_argument("-p", "--password", default=None, help="压缩包密码")
    parser.add_argument("--no-overwrite", action="store_true", help="不覆盖已有文件")
    args = parser.parse_args(argv)

    output = args.output or suggest_output_dir(args.archive)

    def progress(done: int, total: int, name: str) -> None:
        if total:
            print(f"\r{done}/{total}  {name[:60]:<60}", end="", flush=True)
        else:
            print(f"\r{name[:70]:<70}", end="", flush=True)

    try:
        result = extract_archive(
            args.archive,
            output,
            password=args.password,
            overwrite=not args.no_overwrite,
            progress=progress,
        )
    except ExtractionCancelled:
        print("\n已取消。")
        return 130
    except ArchiveError as exc:
        print(f"\n错误：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n已取消。")
        return 130

    print()
    print(f"完成：{result.files} 个文件，跳过 {result.skipped} 个，用时 {result.duration:.1f} 秒")
    print(f"输出：{result.output_dir}")
    if result.warnings:
        print(f"警告：{len(result.warnings)} 条")
        for warning in result.warnings[:10]:
            print(f"  - {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())