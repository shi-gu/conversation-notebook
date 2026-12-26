"""Windows release smoke test, using an isolated Codex home and a fictional conversation."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile


def test(archive, tmp):
    root = tmp / "临时用户 A" / "对话手记"
    home = tmp / "Codex 测试"
    env = dict(os.environ, CODEX_HOME=str(home), LOCALAPPDATA=str(tmp / "local"),
               CODEX_THREAD_ID=str(uuid.uuid4()))
    with zipfile.ZipFile(archive) as package:
        assert package.testzip() is None
        for name in package.namelist():
            parts = Path(name).parts
            assert parts[0] == "对话手记" and ".." not in parts
            assert not set(parts[1:]).intersection(("notes", "history", "trash", "Pairing", "sessions",
                                                   "notebook-root.json", "__pycache__", ".codex"))
        package.extractall(root.parent)
    assert not (root / "notes").exists()
    launcher = (root / "对话手记.exe").read_bytes()
    assert "http://127.0.0.1:48732/".encode("utf-16-le") in launcher
    with socket.socket() as s:
        s.bind(("127.0.0.1", 48732))  # Never use an existing notebook for a test.
    flags = dict(cwd=root, env=env, creationflags=subprocess.CREATE_NO_WINDOW, timeout=25)
    for _ in range(2):
        subprocess.run([os.environ["COMSPEC"], "/d", "/c", "Install-Codex.cmd", "--no-pause"],
                       **flags, check=True, stdout=subprocess.PIPE)
    skill = home / "skills" / "conversation-notebook"
    assert "记一下笔记" in (skill / "SKILL.md").read_text(encoding="utf-8")
    assert Path(json.loads((skill / "notebook-root.json").read_bytes())["root"]) == root
    assert not (root / "notes").exists() and not (home / "sessions").exists()
    print("OK  Clean ZIP, launcher, double install in an isolated profile, no collection on setup")
    thread = env["CODEX_THREAD_ID"]
    log = home / "sessions" / "2026" / "12" / "20" / f"rollout-2026-12-20-{thread}.jsonl"
    log.parent.mkdir(parents=True)
    rows = [dict(type="session_meta", payload=dict(id=thread))]
    for i, (who, phase, text) in enumerate([
        ("user", None, "离线还能看笔记吗？"), ("assistant", "commentary", "测试进度"),
        ("assistant", "final_answer", "已保存的笔记可以离线看。"),
        ("user", None, "记一下笔记")]):
        msg = dict(type="message", role=who, phase=phase, id=f"m{i}", content=[
            dict(type="input_text" if who == "user" else "output_text", text=text)])
        rows.append(dict(type="response_item", payload=msg, timestamp=f"2026-12-20T10:10:0{i}.000Z"))
    log.write_text("".join(json.dumps(line)+"\n" for line in rows), encoding="utf-8")

    def command(*args):
        return json.loads(subprocess.check_output([
            root/"app/runtime/python.exe", "-B", "-X", "utf8", skill/"scripts/notebook.py", *args
        ], **flags))

    selected = command("scan")
    assert [m["role"] for m in selected] == ["user", "assistant", "user"]
    a, b = (row["key"] for row in selected[:2])
    expected = hashlib.sha256(os.path.normcase(str(root.resolve())).encode()).hexdigest()
    try:
        assert command("catalog") == []
        conn = http.client.HTTPConnection("127.0.0.1", 48732, timeout=3)
        try:
            for asset, mime in [("katex.min.js","text/javascript"), ("katex.min.css","text/css"),
                                ("fonts/KaTeX_Main-Regular.woff2","font/woff2")]:
                conn.request("GET","/katex/"+asset)
                response = conn.getresponse()
                assert response.status == 200 and response.headers.get_content_type() == mime
                assert response.read() == (root/"app/web/katex"/asset).read_bytes()
            formula = r"\(x_i\) 以及 $$\frac{1}{2}$$"
            conn.request("POST", "/api/preview", json.dumps({"raw":formula}),
                         {"Content-Type":"application/json","Origin":"http://127.0.0.1:48732"})
            assert json.loads(conn.getresponse().read())["html"].count('class="formula"') == 2
            print("OK  Offline formulas, stylesheet and font served by portable Python")
        finally:
            conn.close()
        capture = ["record", "--start", a, "--end", b, "--keep", a, b,
                   "--title", "离线阅读", "--group", "使用方法"]
        assert not command(*capture)["applied"] and not command("catalog")
        saved = command(*capture, "--apply")
        assert saved["verified"] == 2 and saved["added"] == 2
        assert saved["url"] == "http://127.0.0.1:48732/#note/" + saved["id"]
        assert command(*capture, "--apply")["added"] == 0
        assert len(command("catalog")) == 1
        assert command("show", "--note", saved["id"], "--number", "2")["message"]["text"] == selected[1]["preview"]
        files = list((root/"notes").glob("*.md"))
        assert len(files) == 1
        note = files[0].read_text(encoding="utf-8")
        assert all(row["preview"] in note for row in selected[:2])
        assert "记一下笔记" not in note and "测试进度" not in note
        print("OK  Bundled Python, cold start, scan, preview, save, deduplication, readback and Markdown")
    finally:
        conn = http.client.HTTPConnection("127.0.0.1", 48732, timeout=3)
        try:
            conn.request("GET", "/api/health")
            info = json.loads(conn.getresponse().read())
            if info.get("directory") == expected and info.get("app") == "dialogue-notes":
                conn.request("POST", "/api/quit", b"{}", {"Content-Type":"application/json",
                                                         "Origin":"http://127.0.0.1:48732"})
                conn.getresponse().read()
                time.sleep(.6)
        finally:
            conn.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="portable-notebook-") as stage:
        test(Path(sys.argv[1]), Path(stage).resolve())
