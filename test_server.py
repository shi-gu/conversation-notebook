"""Public HTTP checks. Every case uses a fresh, disposable notebook."""
import hashlib
import http.client
import json
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from server import build_server


class ServiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="笔记 test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.server = build_server(self.root, 0)
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.02,))
        self.thread.start()
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.shutdown)
        self.host = "127.0.0.1:" + str(self.server.server_port)
        self.url = "http://" + self.host

    def request(self, path, payload=None, **headers):
        conn = http.client.HTTPConnection(self.host, timeout=4)
        try:
            body = None
            if payload is not None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                headers.setdefault("Content-Type", "application/json")
                headers.setdefault("Origin", self.url)
            conn.request("GET" if body is None else "POST", path, body, headers)
            response = conn.getresponse()
            data = response.read().decode("utf-8")
            if response.headers.get_content_type() == "application/json":
                data = json.loads(data)
            return response.status, data
        finally:
            conn.close()

    def test_health(self):
        status, health = self.request("/api/health")
        self.assertEqual((status, health["app"], health["version"]), (200, "dialogue-notes", 1))

    def test_mobile_pairing_is_local_and_opt_in(self):
        data={"action":"status"}
        self.assertEqual(self.request("/api/mobile", data, Origin="https://example.org")[0],403)
        self.assertEqual(self.request("/api/mobile")[0],404)
        code,status=self.request("/api/mobile",data)
        self.assertEqual(code,200)
        self.assertFalse(status["paired"])
        self.assertNotIn("token",status)
        self.assertIsNone(self.server.mobile.thread)
        self.assertEqual(self.request("/api/mobile",{"action":"now"})[0],400)
        self.assertEqual(self.request("/api/mobile",{"action":"pair","host":"8.8.8.8","code":"0"*16})[0],400)

    def test_a_new_note_is_readable_with_links(self):
        raw = "# 测试手记\n\n [扩展阅读](green.md)"
        status, saved = self.request("/api/save", {"raw": raw})
        self.assertEqual(status, 200)
        status, data = self.request("/api/notes")
        self.assertEqual(status, 200)
        note, = data["notes"]
        self.assertEqual(note["id"], saved["note"]["id"])
        self.assertEqual(note["raw"], raw)
        self.assertIn("<h1>测试手记</h1>", note["html"])
        self.assertEqual(note["links"], ["green"])

    def test_update_conflict_and_restore(self):
        old = self.request("/api/save", {"raw": "旧稿"})[1]["note"]
        edit = dict(id=old["id"], raw="新稿", version=old["version"])
        new = self.request("/api/save", edit)[1]["note"]
        self.assertEqual(self.request("/api/save", edit)[0], 409)
        _, data = self.request("/api/history?id=" + old["id"])
        revision, = data["history"]
        self.assertEqual(revision["raw"], "旧稿")
        restore = dict(id=old["id"], key=revision["key"], version=new["version"])
        self.assertEqual(self.request("/api/restore", restore)[1]["note"]["raw"], "旧稿")

    def test_deleted_dialogue_disappears_and_can_be_recovered_with_history(self):
        draft = dict(title="原话", group="研究", links=[],
                     messages=[dict(role="user", text="  你好\n世界  ")])
        note_id = self.request("/api/dialogue", draft)[1]["id"]
        first = self.request("/api/entry?id=" + note_id)[1]
        self.request("/api/metadata", dict(id=note_id, version=first["version"], title="修改后"))
        current = self.request("/api/entry?id=" + note_id)[1]
        deletion = dict(id=note_id, version=current["version"])
        self.assertEqual(self.request("/api/trash", deletion)[0], 200)
        for route in ("/api/dialogues", "/api/catalog"):
            self.assertEqual(self.request(route)[1]["notes"], [])
        self.assertEqual(self.request("/api/entry?id=" + note_id)[0], 404)
        item, = self.request("/api/trash")[1]["items"]
        self.assertEqual((item["id"], item["title"], item["group"]), (note_id, "修改后", "研究"))
        self.assertNotIn("raw", item)
        restore = dict(id=note_id, key=item["key"])
        self.assertEqual(self.request("/api/recover", restore)[0], 200)
        restored = self.request("/api/entry?id=" + note_id)[1]
        self.assertEqual(restored["messages"], current["messages"])
        self.assertEqual(restored["title"], "修改后")
        self.assertEqual(self.request("/api/trash")[1]["items"], [])
        revision, = self.request("/api/history?id=" + note_id)[1]["history"]
        self.assertTrue(revision["raw"].startswith("# 原话\n"))

    def test_stale_tab_cannot_trash_a_newer_or_recovered_dialogue(self):
        draft = dict(title="A", group="研究", links=[], messages=[dict(role="user", text="问")])
        note_id = self.request("/api/dialogue", draft)[1]["id"]
        route = "/api/entry?id=" + note_id
        old = dict(id=note_id, version=self.request(route)[1]["version"])
        self.request("/api/metadata", dict(old, title="B"))
        self.assertEqual(self.request("/api/trash", old)[0], 409)
        self.assertEqual(self.request(route)[1]["title"], "B")
        new = dict(id=note_id, version=self.request(route)[1]["version"])
        self.assertEqual(self.request("/api/trash", new)[0], 200)
        self.assertEqual(self.request("/api/trash", new)[0], 404)
        item, = self.request("/api/trash")[1]["items"]
        recover = dict(id=note_id, key=item["key"])
        self.assertEqual(self.request("/api/recover", recover)[0], 200)
        self.assertEqual(self.request("/api/recover", recover)[0], 404)
        self.assertEqual(self.request("/api/trash", new)[0], 409)
        self.assertEqual(self.request(route)[1]["title"], "B")

    def test_preview_has_no_side_effect(self):
        code, data = self.request("/api/preview", {"raw": "**正文**"})
        self.assertEqual(code, 200)
        self.assertIn("<strong>正文</strong>", data["html"])
        self.assertEqual(self.request("/api/notes")[1]["notes"], [])

    def test_quit_stops_this_service(self):
        self.assertEqual(self.request("/api/quit", {}), (200, {"ok": True}))
        self.thread.join(2)
        self.assertFalse(self.thread.is_alive())

    def test_second_launch_reuses_only_the_same_notebook(self):
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("server.py")),
               "--no-browser", "--port", str(self.server.server_port), "--root"]
        options = dict(capture_output=True, timeout=5)
        same = subprocess.run(cmd + [str(self.root)], **options)
        self.assertEqual(same.returncode, 0, same.stderr)
        self.assertEqual(same.stdout.strip().decode("ascii"), self.url + "/")
        other = subprocess.run(cmd + [str(self.root / "别的目录")], **options)
        self.assertNotEqual(other.returncode, 0)

    @unittest.skipUnless(sys.platform == "win32", "Windows 桌面启动器")
    def test_windowless_launcher_reuses_running_library(self):
        program = Path(sys.executable).with_name("pythonw.exe")
        if not program.is_file():
            self.skipTest("未找到 pythonw.exe")
        entry = Path(__file__).with_name("start.pyw")
        self.assertTrue(entry.is_file())
        task = subprocess.run([str(program), "-B", str(entry), "--no-browser",
                               "--port", str(self.server.server_port), "--root", str(self.root)],
                              timeout=6, capture_output=True)
        self.assertEqual(task.returncode, 0, task.stderr)

    def test_reader_ignores_old_guides_without_modifying_them(self):
        draft = dict(title="判断", group="讨论", links=[],
                     messages=[dict(role="user", text="当初的原话？")])
        note_id = self.request("/api/dialogue", draft)[1]["id"]
        guide = self.root / "reviews" / (note_id + ".json")
        private = guide.parent / "personal" / guide.name
        private.parent.mkdir(parents=True)
        digest = hashlib.sha256('[["user","当初的原话？",false]]'.encode()).hexdigest()
        guide.write_text(json.dumps(dict(through=1, digest=digest, paths=[])), encoding="utf-8")
        private.write_text('{"nodes":[]}', encoding="utf-8")
        original = [p.read_bytes() for p in (guide, private)]
        note, = self.request("/api/dialogues")[1]["notes"]
        self.assertEqual(note["messages"][0]["text"], "当初的原话？")
        self.assertNotIn("review", note)
        self.assertNotIn("thoughts", note)
        self.assertEqual(self.request("/api/dialogue", dict(draft, id=note_id,
            version=note["version"], messages=[dict(role="assistant", text="后续讨论。")]))[0], 200)
        self.assertEqual([p.read_bytes() for p in (guide, private)], original)

    def test_reader_no_longer_serves_diagrams(self):
        for route in ("/review.js", "/maps.js", "/maps.css"):
            self.assertEqual(self.request(route)[0], 404)
        self.assertEqual(self.request("/api/thoughts", {"action": "add"})[0], 404)
        self.assertFalse((self.root / "reviews").exists())

    def test_web_files(self):
        web = self.root / "web"
        web.mkdir()
        for filename in ("index.html", "app.js", "style.css", "favicon.svg"):
            (web / filename).write_text("手记", encoding="utf-8")
            route = "/" if filename == "index.html" else "/" + filename
            self.assertEqual(self.request(route + "?v=1"), (200, "手记"))
        self.assertEqual(self.request("/web/index.html")[0], 404)

    def test_formula_preview_and_saved_reading_match(self):
        text = r"先看 \(x_i\)，再看 $$\frac{1}{2}$$。"
        status, preview = self.request("/api/preview", {"raw": text})
        self.assertEqual(status, 200)
        self.assertEqual(preview["html"].count('class="formula"'), 2)
        draft = dict(title="行内公式", group="数学", links=[],
                     messages=[dict(role="assistant", text=text)])
        self.assertEqual(self.request("/api/dialogue", draft)[0], 200)
        note, = self.request("/api/dialogues")[1]["notes"]
        message, = note["messages"]
        self.assertEqual(message["text"], text)
        self.assertEqual(message["html"], preview["html"])

    def test_local_math_assets(self):
        folder = self.root / "web" / "katex"
        (folder / "fonts").mkdir(parents=True)
        for filename in ("katex.min.js", "katex.min.css", "fonts/KaTeX_Main-Regular.woff2"):
            (folder / filename).write_text("local", encoding="utf-8")
            self.assertEqual(self.request("/katex/" + filename), (200, "local"))
        self.assertEqual(self.request("/katex/../../server.py")[0], 404)

    def test_foreign_requests_cannot_access_library(self):
        self.assertEqual(self.request("/api/notes", Host="another-host")[0], 403)
        self.assertEqual(self.request("/api/notes", Origin="https://example.com")[0], 403)
        self.assertEqual(self.request("/api/save", {}, Origin="null")[0], 403)
        self.assertEqual(self.request("/api/save", {}, **{"Content-Type": "text/plain"})[0], 415)


if __name__ == "__main__":
    unittest.main()
