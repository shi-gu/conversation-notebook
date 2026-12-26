"""User-initiated setup for a portable notebook. Does not read conversations."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


NAME = "conversation-notebook"
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/notebook.py")
CONFIG = "notebook-root.json"
MARKER = ".dialogue-notebook-managed"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def install(root, home):
    root = root.resolve()
    app = root / "app"
    src = app / "codex" / NAME
    for entry in ("runtime/python.exe", "runtime/pythonw.exe", "server.py", "records.py"):
        if not (app / entry).is_file():
            raise ValueError("请先完整解压 Windows 版，再运行 Install-Codex.cmd。")
    data = {name: (src / name).read_bytes() for name in FILES}
    data[CONFIG] = json.dumps({"root": str(root)}, ensure_ascii=False).encode()
    manifest = {name: digest(content) for name, content in data.items()}
    data[MARKER] = json.dumps(manifest, sort_keys=True).encode()
    skills = home.resolve() / "skills"
    skills.mkdir(parents=True, exist_ok=True)
    target = skills / NAME
    if target.exists() or target.is_symlink():
        marker = target / MARKER
        if target.resolve() != target or not marker.is_file() or marker.resolve() != marker:
            raise ValueError(f"已有同名技能，未覆盖。请先检查 {target}")
        try:
            previous = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"无法验证原安装记录，未覆盖 {target}") from exc
        if not isinstance(previous, dict) or previous.keys() != manifest.keys():
            raise ValueError(f"无法识别原安装记录，未覆盖 {target}")
        for name, expected in previous.items():
            old = target / name
            if (not isinstance(expected, str) or len(expected) != 64 or
                    old.resolve() != old or not old.is_file() or digest(old.read_bytes()) != expected):
                raise ValueError(f"已安装的文件有改动，未覆盖。请先检查 {old}")
        if previous == manifest:
            return target
    # Stage outside the discovery directory tree. Never replace an unmanaged skill.
    with tempfile.TemporaryDirectory(dir=skills.parent, prefix="notebook-setup-") as tmp:
        stage = Path(tmp) / NAME
        for name, content in data.items():
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        if not target.exists():
            stage.rename(target)
        else:
            # Preserve any other files in the skill directory. Publish the marker last.
            replaced = []
            try:
                for name in data:
                    if (target / name).read_bytes() == data[name]:
                        continue
                    backup = Path(tmp) / "old" / name
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    backup.write_bytes((target / name).read_bytes())
                    (stage / name).replace(target / name)
                    replaced.append(name)
            except OSError:
                for name in reversed(replaced):
                    (Path(tmp) / "old" / name).replace(target / name)
                raise
    return target


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    try:
        target = install(root, home)
    except (OSError, ValueError) as exc:
        sys.exit(f"安装未完成。{exc}")
    print(f"已为当前用户启用 Codex 记录。\n手记目录  {root}\n安装位置  {target}")
    print("重新打开 Codex，进入新会话。讨论后说「记一下笔记」。")
    print("也可明确指定「$conversation-notebook 把刚才的讨论记下来」。")
    print("移动手记后，请从新目录重新运行 Install-Codex.cmd。")
