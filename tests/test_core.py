# -*- coding: utf-8 -*-
"""解压工具核心逻辑测试。运行：python -m unittest discover -s tests -v"""

from __future__ import annotations

import gzip
import io
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import extractor_core as core


class ExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_suggest_output_dir(self) -> None:
        self.assertEqual(core.strip_archive_suffix("照片.tar.gz"), "照片")
        self.assertEqual(core.strip_archive_suffix("a.zip"), "a")
        self.assertEqual(
            core.suggest_output_dir(str(self.root / "demo.zip")),
            str(self.root / "demo"),
        )

    def test_detect_zip_and_tar(self) -> None:
        zip_path = self.root / "a.zip"
        with zipfile.ZipFile(zip_path, "w") as zf:
            zf.writestr("a.txt", "hello")
        self.assertEqual(core.detect_format(str(zip_path)), "zip")

        tar_path = self.root / "a.tar.gz"
        with tarfile.open(tar_path, "w:gz") as tf:
            data = b"hello tar"
            info = tarfile.TarInfo("a.txt")
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
        self.assertEqual(core.detect_format(str(tar_path)), "tar.gz")

    def test_zip_extract(self) -> None:
        archive = self.root / "demo.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("folder/a.txt", "你好")
            zf.writestr("b.txt", "world")

        out = self.root / "out"
        result = core.extract_archive(str(archive), str(out))

        self.assertEqual(result.files, 2)
        self.assertEqual((out / "folder" / "a.txt").read_text(encoding="utf-8"), "你好")
        self.assertEqual((out / "b.txt").read_text(encoding="utf-8"), "world")
        self.assertEqual(result.skipped, 0)

    def test_zip_traversal_is_blocked(self) -> None:
        archive = self.root / "evil.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("../evil.txt", "bad")
            zf.writestr("ok.txt", "good")

        out = self.root / "out"
        result = core.extract_archive(str(archive), str(out))

        self.assertFalse((self.root / "evil.txt").exists())
        self.assertEqual((out / "ok.txt").read_text(encoding="utf-8"), "good")
        self.assertEqual(result.skipped, 1)
        self.assertTrue(result.warnings)

    def test_tar_gz_extract(self) -> None:
        archive = self.root / "demo.tar.gz"
        with tarfile.open(archive, "w:gz") as tf:
            payload = b"tar content"
            info = tarfile.TarInfo("nested/file.txt")
            info.size = len(payload)
            tf.addfile(info, io.BytesIO(payload))

        out = self.root / "out"
        result = core.extract_archive(str(archive), str(out))

        self.assertEqual(result.files, 1)
        self.assertEqual((out / "nested" / "file.txt").read_bytes(), b"tar content")

    def test_gzip_single_file(self) -> None:
        archive = self.root / "note.txt.gz"
        with gzip.open(archive, "wb") as handle:
            handle.write("压缩内容".encode("utf-8"))

        out = self.root / "out"
        result = core.extract_archive(str(archive), str(out))

        self.assertEqual(result.files, 1)
        self.assertEqual((out / "note.txt").read_text(encoding="utf-8"), "压缩内容")

    def test_no_overwrite(self) -> None:
        archive = self.root / "demo.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("a.txt", "new")

        out = self.root / "out"
        out.mkdir()
        (out / "a.txt").write_text("old", encoding="utf-8")

        result = core.extract_archive(str(archive), str(out), overwrite=False)

        self.assertEqual((out / "a.txt").read_text(encoding="utf-8"), "old")
        self.assertEqual(result.files, 0)
        self.assertEqual(result.skipped, 1)

    def test_list_archive(self) -> None:
        archive = self.root / "demo.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("a.txt", "1234")
            zf.writestr("dir/", "")

        entries = core.list_archive(str(archive))
        names = {entry.name for entry in entries}
        self.assertIn("a.txt", names)
        self.assertIn("dir/", names)

    def test_safe_destination_rejects_absolute_and_traversal(self) -> None:
        with self.assertRaises(core.ArchiveError):
            core.safe_destination(str(self.root), "../x.txt")
        with self.assertRaises(core.ArchiveError):
            core.safe_destination(str(self.root), r"C:\Windows\x.txt")
        with self.assertRaises(core.ArchiveError):
            core.safe_destination(str(self.root), "/etc/passwd")

    def test_human_size(self) -> None:
        self.assertEqual(core.human_size(0), "0 B")
        self.assertEqual(core.human_size(1536), "1.5 KB")


if __name__ == "__main__":
    unittest.main()