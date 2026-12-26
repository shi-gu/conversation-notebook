"""Local notebook operations for the reader and the on-demand recorder."""
import re
from datetime import datetime

import dialogue
from library import Conflict


class Invalid(ValueError):
    pass


def get_note(lib, key):
    note = lib.read(key)
    parsed = dialogue.decode(note["raw"])
    if parsed is None:
        raise Invalid("此条目不是对话记录。")
    return dict(parsed, id=key, version=note["version"])


def catalog(lib):
    for item in lib.list_notes():
        parsed = dialogue.decode(item["raw"])
        if parsed is not None:
            yield dict(parsed, id=item["id"], version=item["version"])


def summary(note):
    return {k:v for k,v in note.items() if k!="messages"} | {"count":len(note["messages"])}


def require_version(note, data):
    if not data.get("version") or data["version"] != note["version"]:
        raise Conflict()


def change(lib, data, *, metadata=False):
    with lib.transaction:
        note = get_note(lib,data["id"])
        require_version(note,data)
        if metadata:
            for key in ("title","group","links"):
                if key in data:
                    note[key] = data[key]
            if "links" in data:
                if not isinstance(note["links"],list):
                    raise Invalid("关联列表格式不正确。")
                for link in note["links"]:
                    if link==note["id"]:
                        raise Invalid("不能关联自己。")
                    get_note(lib,link)
        else:
            index=data["index"]
            if type(index) is not int or not 0<=index<len(note["messages"]):
                raise Invalid("请重新选择发言。")
            msg=note["messages"][index]
            op=data["action"]
            if op=="edit":
                text=data.get("text")
                if not isinstance(text,str) or not text.strip() or "\0" in text:
                    raise Invalid("编辑内容不能为空。")
                if text==dialogue.present(msg["role"],msg["text"]):
                    msg.pop("edit",None)
                else:
                    msg["edit"]=text
            elif op=="reset":
                msg.pop("edit",None)
            elif op=="hide":
                msg["hidden"]=True
            elif op=="show":
                msg.pop("hidden",None)
            else:
                raise Invalid("未知编辑操作。")
        raw=dialogue.encode(note["title"],note["group"],note["messages"],note["links"])
        lib.update(note["id"],raw,note["version"])
        return summary(get_note(lib,note["id"]))


def signature(msg):
    return msg["role"],msg["at"],msg["text"]


def same_record(stored,incoming):
    if signature(stored)==signature(incoming):
        return True
    if stored.get("source") or "ordinal" not in stored:
        return False
    # First import used the event timestamp. The matched response arrives a few ms apart.
    if stored["role"]!=incoming["role"] or stored["text"]!=incoming["text"]:
        return False
    a,b=(datetime.fromisoformat(m["at"].replace("Z","+00:00")) for m in (stored,incoming))
    return a.tzinfo is not None and abs((a-b).total_seconds())<=0.1


def validate(rows):
    if not isinstance(rows,list) or not rows:
        raise Invalid("未选中任何原话。")
    seen=set()
    for m in rows:
        if not isinstance(m,dict) or set(m)!={"role","text","at","source"}:
            raise Invalid("每条原话需要来源、发言人、时间和文字。")
        if (m["role"] not in dialogue.LABELS or not isinstance(m["source"],str)
                or not re.fullmatch(r"[\w.-]{1,128}:[\w.-]{1,160}",m["source"])
                or not isinstance(m["at"],str) or not isinstance(m["text"],str)
                or not m["text"].strip() or "\0" in m["text"]):
            raise Invalid("消息字段无效。")
        if m["source"] in seen:
            raise Invalid("范围中有重复来源。")
        seen.add(m["source"])
        if datetime.fromisoformat(m["at"].replace("Z","+00:00")).tzinfo is None:
            raise Invalid("来源时间必须包含时区。")


def capture(lib, data):
    rows=data["messages"]
    validate(rows)
    with lib.transaction:
        notes={n["id"]:n for n in catalog(lib)}
        note=notes[data["id"]] if "id" in data else None
        if note:
            require_version(note,data)
        sources={}
        legacy={}
        for n in notes.values():
            for i,m in enumerate(n["messages"]):
                if m.get("source"):
                    sources.setdefault(m["source"],[]).append((n["id"],i,m))
                elif m.get("at"):
                    legacy.setdefault((m["role"],m["text"]),[]).append((n["id"],i,m))
        positions=[]
        for m in rows:
            matches=sources.get(m["source"]) or [
                ref for ref in legacy.get((m["role"],m["text"]),[]) if same_record(ref[2],m)]
            if len(matches)!=len({ref[0] for ref in matches}):
                raise Invalid("旧记录中有多条相同发言，已停止，请核对范围。")
            if any(not same_record(ref[2],m) for ref in matches):
                raise Invalid("同一来源出现不同文字或时间，已停止写入。")
            positions.append({key:i for key,i,_ in matches})
        owners=[set(p) for p in positions if p]
        if not note and owners:
            common=set.intersection(*owners)
            if len(owners)==len(rows) and len(common)==1:
                note=notes[common.pop()]
                if note["title"]!=data.get("title") or note["group"]!=data.get("group"):
                    raise Invalid("这段原话已经收录，可关联已有笔记 "+note["id"])
            else:
                raise Invalid("存在已收录的原话，请选择对应笔记追加或调整范围 "+", ".join(sorted(set.union(*owners))))
        key=note["id"] if note else None
        if note and any(key not in p for p in positions if p):
            raise Invalid("范围内有其他笔记的原话，请缩小范围或关联对应笔记。")
        if not note and any(n["title"]==data["title"] and n["group"]==data["group"] for n in notes.values()):
            raise Invalid("该分组已有同名对话，请选择目标编号追加。")
        links=data.get("links",[])
        if not isinstance(links,list) or any(not isinstance(t,str) or t not in notes or t==key for t in links):
            raise Invalid("关联目标不存在或指向自己。")
        links=list(dict.fromkeys((note["links"] if note else [])+links))
        if "id" not in data and note and links!=note["links"]:
            raise Invalid("笔记已存在，更新关联请指定目标编号和版本。")
        title=note["title"] if note else data["title"]
        group=note["group"] if note else data["group"]
        existing=note["messages"] if note else []
        additions=[]
        order=[]
        for m,p in zip(rows,positions):
            if p:
                order.append(p[key])
            else:
                order.append(len(existing)+len(additions))
                additions.append(m)
        if order!=sorted(set(order)):
            raise Invalid("追加会打乱原话顺序，请核对已收录范围。")
        if additions and existing:
            thread=additions[0]["source"].split(":")[0]+":"
            previous=[m for m in existing if m.get("source","").startswith(thread)]
            if previous and additions[0]["at"]<previous[-1]["at"]:
                raise Invalid("该会话已有更晚的消息，请调整范围。")
        raw=dialogue.encode(title,group,existing+additions,links)
        result=dict(id=key,title=title,group=group,links=links,added=len(additions),
                    skipped=len(rows)-len(additions),positions=order,applied=False)
        if data.get("apply") is not True:
            return result
        if not note:
            key=lib.create(raw)["id"]
        elif additions or links!=note["links"]:
            lib.update(key,raw,note["version"])
        saved=get_note(lib,key)
        if (saved["links"]!=links or len(saved["messages"])!=len(existing)+len(additions)
                or any(not same_record(saved["messages"][pos],m) for pos,m in zip(order,rows))):
            raise Invalid("写后核对失败，请先查看当前笔记。")
        return dict(result,id=key,applied=True,version=saved["version"])
