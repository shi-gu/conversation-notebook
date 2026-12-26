"""Local UTF-8 Markdown notes. The filesystem is the source of truth."""

import hashlib
import os
import re
import stat
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path, PureWindowsPath
from threading import RLock

_STAMP = "%Y%m%dT%H%M%S.%fZ"
_LOCK = RLock()


def _locked(method):
    # One local server, potentially multiple Library instances and browser tabs.
    @wraps(method)
    def run(*args, **kwargs):
        with _LOCK:
            return method(*args, **kwargs)
    return run


class Conflict(Exception):
    """Another save or editor has changed the note."""


def _encode(raw):
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        raise ValueError("请填写非空的 Markdown 文本。")
    return raw.encode("utf-8")


def _note_name(name):
    if (not isinstance(name, str) or not name or name.endswith((".", " "))
            or re.search(r'[\x00-\x1f<>:"/\\|?*]', name)
            or PureWindowsPath(name + ".md").is_reserved()):
        raise ValueError("笔记文件名无效。")
    return name + ".md"


def _check(path, directory=False):
    info = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("只支持本地普通笔记文件和目录。")
    return path


def _saved(key):
    if not isinstance(key, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}[.][0-9]{6}Z", key):
        raise ValueError("旧稿编号无效。")
    return datetime.strptime(key, _STAMP).replace(tzinfo=timezone.utc)


def _drafts(folder):
    for path in sorted(folder.glob("*.md"), reverse=True):
        try:
            stamp = _saved(path.stem)
            _check(path)
        except (ValueError, FileNotFoundError):
            continue
        yield path, stamp


def _publish(path, data):
    # Same directory keeps publication on the same volume.
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


class Library:
    # Serialize multi-note duplicate checks with publication and editor saves.
    transaction = _LOCK

    def __init__(self, root: Path):
        self.root = Path(root).absolute()
        self.root.mkdir(parents=True, exist_ok=True)
        self.notes = self._directory("notes", create=True)

    def _directory(self, *parts, create=False):
        path = _check(self.root, directory=True)
        for part in parts:
            path /= part
            if create:
                path.mkdir(exist_ok=True)
            _check(path, directory=True)
        return path

    @_locked
    def read(self, note_id):
        path = self._directory("notes") / _note_name(note_id)
        with _check(path).open("rb") as f:
            data = f.read()
            info = os.fstat(f.fileno())
        fingerprint = f"{info.st_ino}/{info.st_mtime_ns}/".encode()
        return dict(id=note_id, raw=data.decode("utf-8"),
                    version=hashlib.sha256(fingerprint + data).hexdigest(),
                    updated=datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat())

    @_locked
    def list_notes(self):
        notes = []
        for path in sorted(self._directory("notes").glob("*.md")):
            try:
                notes.append(self.read(path.stem))
            except (ValueError, FileNotFoundError):
                # Ignore unsupported entries or files removed during a scan.
                continue
        return notes

    @_locked
    def create(self, raw):
        note_id = uuid.uuid4().hex
        _publish(self._directory("notes") / (note_id + ".md"), _encode(raw))
        return self.read(note_id)

    @_locked
    def import_new(self, note_id, raw):
        """Keep cross-device links stable; never overwrite an existing file."""
        target = self._directory("notes") / _note_name(note_id)
        if os.path.lexists(target):
            raise Conflict()
        _publish(target, _encode(raw))
        return self.read(note_id)

    @_locked
    def update(self, note_id, raw, version):
        data = _encode(raw)
        if not isinstance(version, str) or not version:
            raise ValueError("请先获取笔记的当前版本。")
        current = self.read(note_id)
        if version != current["version"]:
            raise Conflict("这篇笔记已有更新，请保留当前草稿并对照最新内容。")
        if current["raw"] == raw:
            return current

        folder = self._directory("history", note_id, create=True)
        now = datetime.now(timezone.utc)
        latest = next(_drafts(folder), None)
        if latest:
            now = max(now, latest[1] + timedelta(microseconds=1))
        _publish(folder / now.strftime(_STAMP + ".md"), current["raw"].encode("utf-8"))
        _publish(self.notes / (note_id + ".md"), data)
        return self.read(note_id)

    @_locked
    def trash(self, note_id, version):
        current = self.read(note_id)
        if not version or current["version"] != version:
            raise Conflict("对话已更新，请重新读取后再删除。")
        folder = self._directory("trash", create=True)
        name = _note_name(note_id)
        stamp = datetime.now(timezone.utc)
        path = folder / (stamp.strftime(_STAMP) + "-" + name)
        while os.path.lexists(path):
            stamp += timedelta(microseconds=1)
            path = folder / (stamp.strftime(_STAMP) + "-" + name)
        # Leave history and references keyed by the original ID.
        _check(self.notes / name).rename(path)

    @_locked
    def trashed(self):
        try:
            folder = self._directory("trash")
        except FileNotFoundError:
            return []
        items = []
        for path in sorted(folder.glob("*.md"), reverse=True):
            key, _, note_id = path.stem.partition("-")
            try:
                stamp = _saved(key)
                _note_name(note_id)
                raw = _check(path).read_bytes().decode("utf-8")
            except (ValueError, FileNotFoundError):
                continue
            items.append(dict(id=note_id, key=key, deleted=stamp.isoformat(), raw=raw))
        return items

    @_locked
    def recover(self, note_id, key):
        _saved(key)
        name = _note_name(note_id)
        source = _check(self._directory("trash") / (key + "-" + name))
        target = self._directory("notes") / name
        if os.path.lexists(target):
            raise Conflict("已存在同一编号的对话。")
        # A window opened before deletion must reload the recovered version.
        os.utime(source, None)
        source.rename(target)

    @_locked
    def history(self, note_id):
        self.read(note_id)
        try:
            folder = self._directory("history", note_id)
        except FileNotFoundError:
            return []
        return [dict(key=p.stem, saved=stamp.isoformat(),
                     raw=p.read_bytes().decode("utf-8"))
                for p, stamp in _drafts(folder)]

    @_locked
    def restore(self, note_id, key, version):
        self.read(note_id)
        _saved(key)
        draft = self._directory("history", note_id) / (key + ".md")
        return self.update(note_id, _check(draft).read_bytes().decode("utf-8"), version)
