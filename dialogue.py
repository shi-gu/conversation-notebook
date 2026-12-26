"""Lossless Markdown transcript containers. No chat lookup, guessing, or rewriting."""
import json
import re
import re
from datetime import datetime, timezone, timedelta

LABELS = {"user": "我", "assistant": "助手", "progress": "助手 · 进度"}
PREFIX = "<!-- transcript-v1 "
ZONE = timezone(timedelta(hours=8))


def _line(value):
    if not isinstance(value, str) or not value.strip() or any(c in value for c in "\r\n\x00<>"):
        raise ValueError("无效标题或分组")
    return value.strip()


def _dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace(">", "\\u003e")


def encode(title, group, messages, links):
    if not isinstance(links, list) or not all(isinstance(x, str) for x in links):
        raise ValueError("无效关联")
    if not isinstance(messages, list) or not messages:
        raise ValueError("对话不能为空")
    header = "# " + _line(title) + "\n\n" + PREFIX + _dump(
        {"group": _line(group), "links": list(dict.fromkeys(links))}) + " -->\n"
    out = [header]
    for m in messages:
        if not isinstance(m,dict) or m.get("role") not in LABELS:
            raise ValueError("未知发言人")
        role, text = m["role"], m.get("text")
        if not isinstance(text, str) or not text.strip() or "\0" in text:
            raise ValueError("空消息")
        stamp = m.get("at", "")
        if not isinstance(stamp, str):
            raise ValueError("时间格式错误")
        label = LABELS[role]
        if stamp:
            label += " · " + datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(ZONE).strftime("%Y-%m-%d %H:%M:%S")
        meta = {"role":role, "at":stamp, "length":len(text)}
        if "ordinal" in m:
            meta["ordinal"]=int(m["ordinal"])
        for key in ("source","edit","hidden"):
            if key in m:
                meta[key]=m[key]
        out.extend(["\n## ", label, "\n<!-- msg ", _dump(meta), " -->\n\n", text, "\n"])
    return "".join(out)


_VISUAL = re.compile(r'(?m)^[ \t]*\ue200visualize\ue202([^\n]*?)\ue201[ \t]*\r?(?:\n|$)')


def _clean_visual(match):
    try:
        item = json.loads(match[1])
    except ValueError:
        return match[0]
    if isinstance(item,dict) and isinstance(item.get("path"),str):
        return ""
    return match[0]


def present(role, text):
    """Show the selected quote and comment in the reader. Keep the full source separately."""
    if role != "user":
        if "\ue200visualize\ue202" not in text:
            return text
        from markdown_it import MarkdownIt
        code_lines = set()
        for token in MarkdownIt("commonmark").parse(text):
            if token.type in ("fence","code_block") and token.map:
                code_lines.update(range(*token.map))
        cleaned = "".join(line if i in code_lines else _VISUAL.sub(_clean_visual,line)
                          for i,line in enumerate(text.splitlines(keepends=True)))
        return cleaned if cleaned.strip() else "〔可视化附件，引用保留在原文中〕"
    if "\n## My request:" not in text:
        return text
    context, _, request = text.partition("\n## My request:")
    request = request.lstrip("\n")
    if context.lstrip().startswith(("# Files mentioned by the user:", "# Files pasted by the user:")):
        return request or text
    quotes = []
    try:
        if context.lstrip().startswith("# Response annotations:"):
            rows = json.loads(context.split("<response-annotations>")[-1].split("</response-annotations>")[0])
        elif context.lstrip().startswith("# Selected text:"):
            rows = [json.loads(s) for s in context.splitlines() if s.startswith("{")]
        else:
            return text
        for row in rows:
            if row.get("text"):
                quotes.append("> " + row["text"].replace("\n","\n> "))
            if row.get("annotation"):
                quotes.append(row["annotation"])
    except (ValueError, TypeError, KeyError, AttributeError):
        return text
    return "\n\n".join(quotes+[request]) if quotes else text


def decode(raw):
    title, sep, tail = raw.partition("\n\n"+PREFIX)
    if not sep or not title.startswith("# ") or "\n" in title:
        return None
    head, marker, body = tail.partition(" -->\n")
    if not marker:
        raise ValueError("对话头不完整")
    record = json.loads(head)
    record.update(title=title[2:],messages=[])
    pos = 0
    while pos < len(body):
        start = body.index("\n<!-- msg ",pos)
        end = body.index(" -->\n\n",start)
        meta = json.loads(body[start+10:end])
        start = end+len(" -->\n\n")
        pos = start + meta.pop("length")
        if body[pos:pos+1] != "\n":
            raise ValueError("原始消息长度变化")
        text = body[start:pos]
        display=meta["edit"] if "edit" in meta else present(meta["role"],text)
        record["messages"].append({**meta,"text":text,"display":display})
        pos += 1
    return record


def extend(raw, title, group, additions, links):
    base=decode(raw)
    if not base:
        raise ValueError("不支持混写旧版摘编")
    return encode(title,group,base["messages"]+additions,links)
