"""Personal follow-ups live separately from both quotations and the authored guide."""
import hashlib
import json
import uuid

from library import Conflict, _check, _note_name, _publish


def _basis(guide):
    if not guide:
        return {"topic"}
    graph = guide.get("graph")
    if isinstance(graph, dict) and isinstance(graph.get("nodes"), list):
        return {n["id"] for n in graph["nodes"] if isinstance(n, dict) and isinstance(n.get("id"), str)}
    paths = guide.get("paths")
    keys = {"topic"}
    if isinstance(paths, list):
        for i, path in enumerate(paths):
            if isinstance(path, dict) and isinstance(path.get("steps"), list):
                keys.update(f"path-{i}-{j}" for j in range(len(path["steps"])))
    return keys


def _valid_parents(parents, keys):
    return (isinstance(parents, list) and 1 <= len(parents) <= 2
            and all(isinstance(p, str) and p in keys for p in parents)
            and len(set(parents)) == len(parents))


def _path(library, note_id, create=False):
    return library._directory("reviews", "personal", create=create) / (_note_name(note_id)[:-3] + ".json")


def load(library, note_id, guide):
    try:
        raw = _check(_path(library, note_id)).read_bytes()
        nodes = json.loads(raw)
        if not isinstance(nodes, list):
            raise ValueError
        keys = _basis(guide)
        for node in nodes:
            if (not isinstance(node, dict) or not isinstance(node.get("title"), str)
                    or not isinstance(node.get("id"), str) or node["id"] in keys
                    or not _valid_parents(node.get("parents"), keys)):
                raise ValueError
            keys.add(node["id"])
        return {"nodes": nodes, "revision": hashlib.sha256(raw).hexdigest()}
    except FileNotFoundError:
        return {"nodes": [], "revision": ""}
    except (ValueError, OSError, TypeError, RecursionError):
        # Do not overwrite an unreadable file or attach a question to an unrelated guide.
        return {"nodes": [], "unavailable": True}


def edit(library, note, guide, data):
    current = load(library, note["id"], guide)
    if (note["version"] != data.get("version") or current.get("unavailable")
            or data.get("revision") != current["revision"]
            or data.get("digest") != (guide or {}).get("digest")):
        raise Conflict("原话、导读或思路已更新。请先复制草稿，刷新后再接续。")
    nodes = current["nodes"]
    if data.get("action") == "add":
        title, parents = data.get("title"), data.get("parents")
        keys = _basis(guide) | {n["id"] for n in nodes}
        if (not _valid_parents(parents, keys) or not isinstance(title, str)
                or not 0 < len(title.strip()) <= 130 or "\x00" in title):
            raise ValueError
        nodes.append({"id": "q-" + uuid.uuid4().hex, "parents": parents, "title": title.strip()})
    elif data.get("action") == "remove":
        key = data.get("key")
        if not any(n["id"] == key for n in nodes):
            raise ValueError
        if any(key in n["parents"] for n in nodes):
            raise Conflict("还有后续思路引用这句话，请先处理后续分支。")
        nodes = [n for n in nodes if n["id"] != key]
    else:
        raise ValueError
    raw = json.dumps(nodes, ensure_ascii=False, indent=2).encode("utf-8")
    _publish(_path(library, note["id"], create=True), raw)
    return {"nodes": nodes, "revision": hashlib.sha256(raw).hexdigest()}
