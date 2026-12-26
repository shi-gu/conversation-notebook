"""本地对话手记，只提供给本机浏览器。"""
import argparse
import hashlib
import http.client
import json
import os
import socket
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from library import Library, Conflict
from formatting import format_note, render_note
import dialogue
import records
from mobile_sync import MobileSync, PairError

HOST = "127.0.0.1"
PORT = 48731
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/qrcode.js": ("qrcode.js", "text/javascript; charset=utf-8"),
    "/katex/katex.min.js": ("katex/katex.min.js", "text/javascript; charset=utf-8"),
    "/katex/katex.min.css": ("katex/katex.min.css", "text/css; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}
for font in (Path(__file__).resolve().parent / "web/katex/fonts").glob("KaTeX_*.woff2"):
    ASSETS["/katex/fonts/" + font.name] = ("katex/fonts/" + font.name, "font/woff2")


def identity(root):
    directory = os.path.normcase(str(root.resolve()))
    return {"app": "dialogue-notes", "version": 1,
            "directory": hashlib.sha256(directory.encode("utf-8")).hexdigest()}


class LocalServer(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"

    def server_close(self):
        if hasattr(self, "mobile"):
            self.mobile.stop()
        super().server_close()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, *args):
        # 不记录用户读过哪些笔记。pythonw 也没有标准错误输出。
        pass

    def reply(self, code, payload, kind="application/json; charset=utf-8"):
        if (self.command == "POST" and code == 200
                and urlsplit(self.path).path not in ("/api/mobile", "/api/preview", "/api/quit")):
            self.server.mobile.request_sync()
        if not isinstance(payload, bytes):
            payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                         "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(payload)

    def allowed(self):
        host = f"{HOST}:{self.server.server_port}"
        origin = self.headers.get("Origin")
        check_origin = origin is not None or self.command == "POST"
        if self.headers.get("Host") != host or (check_origin and origin != "http://" + host):
            self.reply(403, {"error": "请从本机手记页面操作。"})
            return False
        if self.command == "POST" and self.headers.get_content_type() != "application/json":
            self.reply(415, {"error": "请提交 JSON 数据。"})
            return False
        return True

    def dispatch(self):
        if not self.allowed():
            return
        try:
            route = urlsplit(self.path)
            if self.command == "POST":
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 16 * 1024 * 1024:
                    self.reply(413, {"error": "单次提交的数据须在 16 MB 以内。"})
                    return
                data = json.loads(self.rfile.read(size).decode("utf-8"))
                if not isinstance(data, dict):
                    raise ValueError
                self.write_api(route.path, data)
            else:
                self.read_api(route.path, route.query)
        except Conflict as exc:
            self.reply(409, {"error": str(exc) or "笔记已被修改，请保留草稿并对照最新版本。"})
        except (records.Invalid, PairError) as exc:
            self.reply(400, {"error": str(exc)})
        except (ValueError, KeyError):
            self.reply(400, {"error": "请输入有效的笔记内容并检查请求参数。"})
        except FileNotFoundError:
            self.reply(404, {"error": "找不到这篇笔记或历史版本。"})
        except Exception:
            self.reply(500, {"error": "操作未能完成，请检查目录权限和可用磁盘空间。"})

    do_GET = do_POST = dispatch

    def write_api(self, path, data):
        library = self.server.library
        if path == "/api/mobile":
            self.reply(200, self.server.mobile.command(data))
            return
        if path == "/api/capture":
            self.reply(200,records.capture(library,data))
            return
        if path in ("/api/revise","/api/metadata"):
            self.reply(200,records.change(library,data,metadata=path=="/api/metadata"))
            return
        if path == "/api/dialogue":
            additions = data.get("messages", [])
            if not isinstance(additions, list) or any(
                not isinstance(m, dict) or m.get("role") not in ("user", "assistant")
                or set(m) != {"role", "text"} for m in additions
            ):
                raise ValueError
            args = (data["title"], data["group"], additions, data["links"])
            if "id" in data:
                base = library.read(data["id"])
                raw = dialogue.extend(base["raw"], *args)
                saved = library.update(data["id"], raw, data["version"])
            else:
                saved = library.create(dialogue.encode(*args))
            self.reply(200, {"id": saved["id"]})
            return
        if not all(isinstance(value, str) for value in data.values()):
            raise ValueError
        if path == "/api/trash":
            with library.transaction:
                records.get_note(library, data["id"])
                library.trash(data["id"], data["version"])
            self.reply(200, {"ok": True})
        elif path == "/api/recover":
            library.recover(data["id"], data["key"])
            self.reply(200, {"ok": True})
        elif path == "/api/quit":
            self.reply(200, {"ok": True})
            self.server.shutdown()
        elif path == "/api/preview":
            self.reply(200, {"html": render_note(data["raw"])})
        elif path == "/api/save":
            if (self.server.root / "dialogues-only").is_file():
                self.reply(409, {"error": "手记已切换到原始对话。请保留草稿，再刷新页面。"})
                return
            if "id" in data:
                note = library.update(data["id"], data["raw"], data["version"])
            elif "version" in data:
                raise ValueError
            else:
                note = library.create(data["raw"])
            self.reply(200, {"note": note})
        elif path == "/api/restore":
            note = library.restore(data["id"], data["key"], data["version"])
            self.reply(200, {"note": note})
        else:
            self.reply(404, {"error": "找不到操作。"})

    def read_api(self, path, query):
        if path == "/api/health":
            self.reply(200, identity(self.server.root))
        elif path == "/api/trash":
            items = []
            for item in self.server.library.trashed():
                note = dialogue.decode(item.pop("raw"))
                if note is not None:
                    items.append(dict(item, title=note["title"], group=note["group"]))
            self.reply(200, {"items": items})
        elif path == "/api/catalog":
            self.reply(200, {"notes":[records.summary(n) for n in records.catalog(self.server.library)]})
        elif path == "/api/entry":
            self.reply(200, records.get_note(self.server.library,parse_qs(query)["id"][0]))
        elif path == "/api/dialogues":
            threads = []
            for n in self.server.library.list_notes():
                record = dialogue.decode(n["raw"])
                if not record:
                    continue
                for item in record["messages"]:
                    item["html"] = render_note(item["display"])
                    if item["display"] == item["text"]:
                        item.pop("display")
                threads.append({**record, "id":n["id"], "updated":n["updated"], "version":n["version"]})
            self.reply(200, {"notes":threads})
        elif path == "/api/notes":
            notes = self.server.library.list_notes()
            self.reply(200, {"notes": [{**n, **format_note(n["raw"])} for n in notes if not n["raw"].startswith("# ") or "\n\n<!-- transcript-v1 " not in n["raw"]]})
        elif path == "/api/history":
            note_id, = parse_qs(query)["id"]
            self.reply(200, {"history": self.server.library.history(note_id)})
        elif path in ASSETS:
            filename, kind = ASSETS[path]
            try:
                data = (self.server.root / "web" / filename).read_bytes()
            except OSError:
                self.reply(404, {"error": "找不到页面文件。"})
            else:
                self.reply(200, data, kind)
        else:
            self.reply(404, {"error": "找不到页面。"})


def build_server(root: Path, port=PORT):
    server = LocalServer((HOST, port), Handler)
    try:
        server.root = Path(root).resolve()
        server.library = Library(server.root)
        server.mobile = MobileSync(server.library, identity(server.root)["directory"])
    except Exception:
        server.server_close()
        raise
    return server


def running_here(root, port):
    """只有本机同一份手记已启动时，才复用原来的地址。"""
    conn = http.client.HTTPConnection(HOST, port, timeout=2)
    try:
        conn.request("GET", "/api/health")
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(1024)) == identity(root)
    except (ValueError, OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="打开本地对话手记")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = build_server(args.root, args.port)
        port = server.server_port
    except OSError as exc:
        if not running_here(args.root, args.port):
            raise RuntimeError(f"无法打开本地手记。请检查端口 {args.port} 和目录权限。") from exc
        server, port = None, args.port

    url = f"http://{HOST}:{port}/"
    try:
        if sys.stdout is not None:
            print(url, flush=True)
        if not args.no_browser and not webbrowser.open(url):
            raise RuntimeError("无法启动默认浏览器。请检查默认浏览器设置。")
        if server is not None:
            server.serve_forever(poll_interval=0.2)
    finally:
        if server is not None:
            server.server_close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except RuntimeError as exc:
        sys.exit(str(exc))
