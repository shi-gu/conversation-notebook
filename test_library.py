"""Check the public notebook API against real, disposable Markdown files."""

import tempfile
import os
import unittest
from datetime import datetime
from pathlib import Path
from threading import Barrier
from concurrent.futures import ThreadPoolExecutor

from library import Conflict, Library


class LibraryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.books = Library(self.root)

    def test_reopen_a_note_as_plain_text_and_through_the_library(self):
        raw = "# 一次谈话\n\nMarkdown 原稿。\n"
        note = self.books.create(raw)
        self.assertTrue(note["id"].isascii())
        self.assertEqual((self.root / "notes" / (note["id"] + ".md")).read_bytes(),
                         raw.encode())
        self.assertEqual(note["raw"], raw)
        self.assertTrue(note["version"])
        datetime.fromisoformat(note["updated"])
        reopened = Library(self.root)
        self.assertEqual(reopened.read(note["id"]), note)
        self.assertEqual(reopened.list_notes(), [note])

    def test_saves_leave_old_drafts_newest_first_but_skip_no_ops(self):
        initial = self.books.create("# 初稿")
        note_id = initial["id"]
        self.assertEqual(self.books.history(note_id), [])
        current = self.books.update(note_id, "# 修改版", initial["version"])
        self.assertEqual(current, self.books.update(note_id, "# 修改版", current["version"]))
        self.books.update(note_id, "# 定稿", current["version"])
        history = Library(self.root).history(note_id)
        self.assertEqual([item["raw"] for item in history], ["# 修改版", "# 初稿"])
        self.assertGreater(datetime.fromisoformat(history[0]["saved"]),
                           datetime.fromisoformat(history[1]["saved"]))
        self.assertEqual(self.books.read(note_id)["raw"], "# 定稿")

    def test_a_change_made_by_a_text_editor_invalidates_the_old_version(self):
        note = self.books.create("# 甲")
        path = self.root / "notes" / (note["id"] + ".md")
        path.write_bytes("# 乙".encode())
        with self.assertRaises(Conflict):
            self.books.update(note["id"], "# 丙", note["version"])
        self.assertEqual(self.books.read(note["id"])["raw"], "# 乙")
        self.assertEqual(self.books.history(note["id"]), [])

    def test_same_version_can_only_commit_once_across_tabs(self):
        initial = self.books.create("# 初稿")
        start = Barrier(2)

        def save(draft):
            tab = Library(self.root)
            start.wait(timeout=4)
            try:
                return tab.update(initial["id"], draft, initial["version"])["raw"]
            except Conflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, ("# 甲", "# 乙")))
        self.assertEqual(results.count(None), 1)
        self.assertIn(self.books.read(initial["id"])["raw"], results)
        self.assertEqual([e["raw"] for e in self.books.history(initial["id"])], ["# 初稿"])

    def test_restore_keeps_the_displaced_note_and_checks_the_open_version(self):
        initial = self.books.create("# 第一版")
        note_id = initial["id"]
        second = self.books.update(note_id, "# 第二版", initial["version"])
        key = self.books.history(note_id)[0]["key"]
        with self.assertRaises(Conflict):
            self.books.restore(note_id, key, initial["version"])
        restored = self.books.restore(note_id, key, second["version"])
        self.assertEqual(restored["raw"], "# 第一版")
        self.assertEqual([e["raw"] for e in self.books.history(note_id)], ["# 第二版", "# 第一版"])
        again = self.books.history(note_id)[0]
        back = self.books.restore(note_id, again["key"], restored["version"])
        self.assertEqual(back["raw"], "# 第二版")

    def test_only_direct_markdown_files_can_be_opened(self):
        folder = self.root / "notes"
        (folder / "一段 笔记.md").write_bytes("# 标题".encode())
        (folder / "旧稿.md").mkdir()
        (self.root / "别的文档.md").write_bytes(b"untouched")
        self.assertEqual([n["id"] for n in self.books.list_notes()], ["一段 笔记"])
        for bad in ("../别的文档", "..", "C:", "旧稿", "", None):
            with self.subTest(note_id=bad), self.assertRaises(ValueError):
                self.books.read(bad)
        with self.assertRaises(FileNotFoundError):
            self.books.read("不存在")

    def test_redirected_history_directory_prevents_a_save(self):
        note = self.books.create("旧稿")
        outside = self.root / "unrelated"
        outside.mkdir()
        history = self.root / "history"
        history.mkdir(exist_ok=True)
        destination = history / note["id"]
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(destination))
        else:
            destination.symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.books.update(note["id"], "新稿", note["version"])
        self.assertEqual(list(outside.iterdir()), [])
        self.assertEqual(self.books.read(note["id"]), note)

    def test_invalid_payload_does_not_leave_an_empty_note_or_history(self):
        note = self.books.create("正文")
        for raw in (None, {}, "    ", "broken\x00data"):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError):
                    self.books.create(raw)
                with self.assertRaises(ValueError):
                    self.books.update(note["id"], raw, note["version"])
        with self.assertRaises(ValueError):
            self.books.update(note["id"], "新版", None)
        self.assertEqual(self.books.list_notes(), [note])
        self.assertEqual(self.books.history(note["id"]), [])
