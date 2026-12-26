"""Explicit local transcript capture. No watching, remote API, or prompt replay."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime
from urllib.parse import quote

HOME=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex")
SKILL=Path(__file__).resolve().parents[1]
PORT=48732


def configured_root():
    config=SKILL/"notebook-root.json"
    if config.is_file():
        data=json.loads(config.read_text(encoding="utf-8"))
        root=data.get("root") if isinstance(data,dict) else None
        if isinstance(root,str) and Path(root).is_absolute():
            return Path(root).resolve()
    raise ValueError("未找到笔记目录，请在手记文件夹中运行 Install-Codex.cmd。")


def source_rows(thread, home):
    try:
        thread=str(uuid.UUID(thread or ""))
    except ValueError:
        raise ValueError("需要当前会话的 CODEX_THREAD_ID 或明确指定的 --thread。") from None
    files=sorted((p for base in ("sessions","archived_sessions")
                  for p in (home/base).rglob("rollout-*"+thread+"*.jsonl")
                  if re.search("-"+thread+r"(?:_[0-9a-f-]+)?\.jsonl$",p.name)),key=lambda f:f.name)
    if not files:
        raise ValueError("没有找到这个会话的本机原始记录。")
    seen={}
    rows=[]
    for file in files:
        with file.open("rb") as stream:
            first=json.loads(next(stream,b"{}"))
            meta=first.get("payload",{})
            if (first.get("type")!="session_meta" or meta.get("id")!=thread
                    or meta.get("parent_thread_id") or "subagent" in str(meta.get("source","")).lower()):
                continue
            for no,raw in enumerate(stream,2):
                try:
                    evt=json.loads(raw)
                except (ValueError,UnicodeError):
                    if not raw.endswith(b"\n"): # The writer may be completing its last line.
                        break
                    raise ValueError(f"原始记录第 {no} 行不完整，请先核对。") from None
                p=evt.get("payload")
                if not isinstance(p,dict):
                    continue
                if evt.get("type")=="event_msg" and p.get("type")=="thread_rolled_back":
                    count=p.get("num_turns")
                    users=[i for i,r in enumerate(rows) if r["role"]=="user"]
                    if type(count) is not int or count<0 or count>len(users):
                        raise ValueError("无法确认回退后的公开范围。")
                    if count:
                        del rows[users[-count]:]
                        seen={r["source"]:r for r in rows}
                    continue
                if evt.get("type")!="response_item" or p.get("type")!="message":
                    continue
                role=p.get("role")
                if role=="assistant":
                    if p.get("phase") not in ("commentary","final_answer") or p.get("recipient") not in (None,"all"):
                        continue
                    if p.get("status") not in (None,"completed"):
                        continue
                    role="progress" if p["phase"]=="commentary" else "assistant"
                elif role!="user":
                    continue
                chunks=p.get("content",[])
                info=p.get("internal_chat_message_metadata_passthrough") or {}
                kinds=info.get("content_item_kinds") or []
                expected="input_text" if role=="user" else "output_text"
                parts=[]
                for i,chunk in enumerate(chunks):
                    if chunk.get("type")!=expected:
                        continue
                    if role=="user" and kinds and (i>=len(kinds) or kinds[i]!="user.text"):
                        continue
                    text=chunk.get("text","")
                    if role=="user" and re.match(r"\s*(<(?:(?:environment_context|external_browser_tabs|permissions instructions|turn_aborted|subagent_notification|app-context|skills_instructions|collaboration_mode|user_instructions|system-reminder)\b)|# AGENTS\.md instructions for )",text):
                        continue
                    parts.append(text)
                text="".join(parts)
                if not text.strip():
                    continue
                at=evt["timestamp"]
                msg_id=p.get("id") or hashlib.sha256((file.name+"#"+str(no)).encode()).hexdigest()
                key=thread+":"+msg_id
                row=dict(role=role,text=text,at=at,source=key)
                if key in seen:
                    if seen[key]!=row:
                        raise ValueError("发现同一来源的不同版本，已停止。")
                    continue
                seen[key]=row
                rows.append(row)
    if not rows:
        raise ValueError("没有可验证的公开对话原文。")
    return rows


def handle(m):
    return hashlib.sha256(m["source"].encode()).hexdigest()[:16]


def select(rows, start, end, no_progress=True):
    def find(key):
        matches=[i for i,m in enumerate(rows) if handle(m)==key or m["source"].split(":",1)[1]==key]
        if len(matches)!=1:
            raise ValueError("起止消息找不到或不唯一，请重新 scan。")
        return matches[0]
    a,b=find(start),find(end)
    if b<a:
        raise ValueError("结束消息早于起始消息。")
    return [m for m in rows[a:b+1] if not no_progress or m["role"]!="progress"]


def overview(m):
    words=" ".join(m["text"].split())
    return dict(key=handle(m), at=m["at"], role=m["role"], characters=len(m["text"]),
                preview=words if len(words)<=190 else words[:120]+" … "+words[-65:])


def discussion(rows, keep, quotes):
    """Resolve an explicit selection against the source, never accept replacement prose."""
    by_key={handle(m):m for m in rows if m["role"]!="progress"}
    if len(by_key)!=sum(m["role"]!="progress" for m in rows):
        raise ValueError("发言标识重复，无法确定原话。")
    spans={}

    def lookup(key):
        if key not in by_key:
            raise ValueError("选中的发言不在讨论范围内，请检查起止位置和 key。")
        return by_key[key]["text"]

    for key in keep:
        spans.setdefault(key,[]).append((0,len(lookup(key))))
    for key,first,last in quotes:
        text=lookup(key)
        def anchor(s):
            if not s.strip() or text.find(s)<0 or text.find(s)!=text.rfind(s):
                raise ValueError("节选边界必须是这条发言中唯一的原文片段，请用 scan --key 核对。")
            return text.index(s)
        left,right=anchor(first),anchor(last)
        if right<left or right+len(last)<left+len(first):
            raise ValueError("节选结尾早于开头。")
        spans.setdefault(key,[]).append((left,right+len(last)))
    chosen=[]
    for key,m in by_key.items():
        previous=0
        for start,stop in sorted(spans.get(key,())):
            if start<previous:
                raise ValueError("选中范围重复或重叠，请检查 --keep 和 --quote。")
            previous=stop
            if start==0 and stop==len(m["text"]):
                chosen.append(m)
            else:
                # Each separate passage stays a separate verbatim, dated quotation.
                thread=m["source"].split(":",1)[0]
                chosen.append(dict(m,text=m["text"][start:stop],
                                   source=f"{thread}:excerpt-{key}.{start}.{stop}"))
    if not chosen:
        raise ValueError("请用 --keep 或 --quote 选出讨论原话，不能直接写入整段会话。")
    return chosen


class Client:
    def __init__(self, root=None, port=PORT):
        self.port=port
        self.url="http://127.0.0.1:"+str(port)
        self.root=Path(root if root is not None else configured_root()).resolve()

    def call(self,route,payload=None):
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=12)
        try:
            data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
            conn.request("GET" if data is None else "POST","/api/"+route,data,
                         {"Content-Type":"application/json","Origin":self.url})
            resp=conn.getresponse()
            result=json.loads(resp.read())
            if resp.status!=200:
                raise ValueError(f"手记服务 HTTP {resp.status} "+result.get("error","操作失败"))
            return result
        finally:
            conn.close()

    def connect(self,start=True):
        try:
            health=self.call("health")
        except ConnectionRefusedError:
            if not start:
                raise
            app=self.root/"app"
            python=app/"runtime"/"pythonw.exe"
            if not python.is_file() or not (app/"server.py").is_file():
                raise ValueError("找不到已绑定的手记，请在正确的手记目录重新运行 Install-Codex.cmd。")
            subprocess.Popen([str(python),"-B",str(app/"server.py"),"--no-browser",
                              "--root",str(self.root),"--port",str(self.port)],cwd=self.root,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for _ in range(24):
                time.sleep(.15)
                try:
                    health=self.call("health")
                    break
                except ConnectionRefusedError:
                    pass
            else:
                raise ValueError("手记服务未启动。")
        fingerprint=hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()
        if health.get("directory")!=fingerprint or health.get("app")!="dialogue-notes":
            raise ValueError("本机端口上的服务不是指定的手记，已停止。")

    def entry(self,key):
        return self.call("entry?id="+quote(key,safe=""))

    def record(self, rows, args):
        data=dict(messages=rows,links=args.link,apply=args.apply)
        if args.note:
            if not args.version:
                raise ValueError("追加请从 catalog 取得 --version。")
            data.update(id=args.note,version=args.version)
        else:
            if not args.group:
                raise ValueError("新建需要 --group。")
            data.update(title=args.title,group=args.group)
        result=self.call("capture",data)
        if result["applied"]:
            note=self.entry(result["id"])
            good=len(result["positions"])==len(rows) and note["version"]==result["version"]
            for m,pos in zip(rows,result["positions"]):
                current=note["messages"][pos]
                good=good and all(current[k]==m[k] for k in ("role","text"))
                if "source" in current:
                    good=good and current["source"]==m["source"] and current["at"]==m["at"]
                else:
                    times=[datetime.fromisoformat(v["at"].replace("Z","+00:00")) for v in (current,m)]
                    good=good and "ordinal" in current and abs((times[0]-times[1]).total_seconds())<=0.1
            if not good:
                raise ValueError("写后核对不一致，先检查已保存内容，勿直接重复提交。")
            result.update(verified=len(rows),url=self.url+"/#note/"+quote(note["id"]))
        result.pop("positions")
        return result

def main(argv=None):
    p=argparse.ArgumentParser(description="对话手记 · 仅限本机")
    sub=p.add_subparsers(dest="cmd",required=True)
    scan=sub.add_parser("scan")
    scan.add_argument("--limit",type=int,default=16)
    scan.add_argument("--find")
    scan.add_argument("--key", help="按 key 核对一条完整原话")
    sub.add_parser("catalog")
    record=sub.add_parser("record")
    for action in (scan,record):
        action.add_argument("--thread",default=os.environ.get("CODEX_THREAD_ID"))
        mode=action.add_mutually_exclusive_group()
        mode.add_argument("--full",action="store_true",help="仅在明确要求完整存档时包含事务性发言和公开进度")
        mode.add_argument("--no-progress",action="store_true",help=argparse.SUPPRESS)
    record.add_argument("--start",required=True)
    record.add_argument("--end",required=True)
    record.add_argument("--keep",nargs="+",action="extend",default=[],metavar="KEY",
                        help="逐条选入整条讨论原话，按会话原序写入")
    record.add_argument("--quote",nargs=3,action="append",default=[],metavar=("KEY","FIRST","LAST"),
                        help="按唯一的首尾原文片段节选，含两端，可重复")
    dest=record.add_mutually_exclusive_group(required=True)
    dest.add_argument("--title")
    dest.add_argument("--note")
    record.add_argument("--group")
    show=sub.add_parser("show")
    change=sub.add_parser("change")
    for action in (show,change):
        action.add_argument("--note",required=True)
        action.add_argument("--number",type=int,required=action is change)
    choice=change.add_mutually_exclusive_group(required=True)
    choice.add_argument("--replace")
    choice.add_argument("--reset",action="store_true")
    choice.add_argument("--hide",action="store_true")
    choice.add_argument("--unhide",action="store_true")
    change.add_argument("--with-text")
    meta=sub.add_parser("meta")
    meta.add_argument("--note",required=True)
    meta.add_argument("--title")
    meta.add_argument("--group")
    for action in (record,meta):
        action.add_argument("--link",action="append",default=[])
    for action in (record,change,meta):
        action.add_argument("--version",required=action is not record)
        action.add_argument("--apply",action="store_true")
    a=p.parse_args(argv)
    if a.cmd in ("scan","record"):
        rows=source_rows(a.thread,HOME)
        if a.cmd=="scan":
            if a.limit<=0:
                raise ValueError("limit 应大于 0。")
            if a.key:
                match=select(rows,a.key,a.key,not a.full)
                if not match:
                    raise ValueError("默认不收录进度消息。")
                return dict(overview(match[0]),text=match[0]["text"])
            return [overview(m) for m in rows
                    if (a.full or m["role"]!="progress")
                    and (not a.find or a.find in m["text"])][-a.limit:]
        window=select(rows,a.start,a.end,no_progress=False)
        if a.full and (a.keep or a.quote):
            raise ValueError("完整存档与讨论选录不能同时使用。")
        if not a.full and not (a.keep or a.quote or a.apply):
            return dict(applied=False,review=[overview(m) for m in window if m["role"]!="progress"],
                        progress_excluded=sum(m["role"]=="progress" for m in window),
                        next="用 --keep 选择整条讨论，混合发言用 --quote 选择原话片段。")
        rows=window if a.full else discussion(window,a.keep,a.quote)
    client=Client()
    client.connect()
    if a.cmd=="catalog":
        return client.call("catalog")["notes"]
    if a.cmd=="record":
        result=client.record(rows,a)
        result["mode"]="full" if a.full else "discussion"
        if not a.full:
            selected=set(a.keep)|{k for k,_,_ in a.quote}
            result["progress_excluded"]=sum(m["role"]=="progress" for m in window)
            result["messages_excluded"]=len(window)-result["progress_excluded"]-len(selected)
            result["excerpts"]=sum(":excerpt-" in m["source"] for m in rows)
        if not a.apply:
            result["selected"]=[overview(m) for m in rows]
        return result
    note=client.entry(a.note)
    if a.cmd=="show" and a.number is None:
        return dict(version=note["version"],messages=[
            dict(number=i,role=m["role"],hidden=m.get("hidden",False),
                 preview=" ".join(m["display"].split())[:80]) for i,m in enumerate(note["messages"],1)])
    if a.cmd!="meta":
        if not 1<=a.number<=len(note["messages"]):
            raise ValueError("发言序号不存在。")
        m=note["messages"][a.number-1]
        if a.cmd=="show":
            return dict(version=note["version"],message=m)
    if note["version"]!=a.version:
        raise ValueError("版本已变化，请重新核对。")
    payload=dict(id=a.note,version=a.version)
    if a.cmd=="meta":
        payload.update(title=a.title or note["title"],group=a.group or note["group"],
                       links=list(dict.fromkeys(note["links"]+a.link)))
        route="metadata"
    else:
        route="revise"
        payload["index"]=a.number-1
        if a.replace is not None:
            if not a.replace or a.with_text is None or m["display"].count(a.replace)!=1:
                raise ValueError("请提供唯一原片段和 --with-text。")
            payload.update(action="edit",text=m["display"].replace(a.replace,a.with_text,1))
        else:
            payload["action"]="hide" if a.hide else "show" if a.unhide else "reset"
    if not a.apply:
        return dict(planned=payload.get("action",route),id=a.note,applied=False)
    receipt=client.call(route,payload)
    current=client.entry(a.note)
    if current["version"]!=receipt["version"]:
        raise ValueError("保存后笔记又发生了变化，请重新核对。")
    if route=="metadata":
        verified=all(current[k]==payload[k] for k in ("title","group","links"))
    else:
        saved=current["messages"][a.number-1]
        verified=(saved["text"]==m["text"] and
                  {"edit":saved["display"]==payload.get("text"),"hide":saved.get("hidden"),
                   "show":not saved.get("hidden"),"reset":"edit" not in saved}[payload["action"]])
    if not verified:
        raise ValueError("编辑回读核对失败。")
    return dict(receipt,verified=True,applied=True)


if __name__=="__main__":
    try:
        print(json.dumps(main(),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,OSError,http.client.HTTPException) as exc:
        sys.exit(str(exc))
