"""Read plain Markdown while keeping notes portable to other editors."""
import re
from html import escape
from urllib.parse import quote, unquote

from markdown_it import MarkdownIt


_GROUP = re.compile(r"^<!-- group: [^\n]*? -->[ \t]*$", re.MULTILINE)
_MD = MarkdownIt("commonmark", {"html": False, "maxNesting": 24}).enable(["table", "strikethrough"])

# Parse before Markdown can consume backslashes, emphasis or matrix row breaks.
# Keep these delimiters in sync with the offline Markdown reader in android/mobile.js.
_CLOSERS = {r"\(": r"\)", r"\[": r"\]", "$$": "$$", "$": "$"}
_MATH_LIMIT = 8192
_PRICE_TEXT = re.compile(r"^[0-9][0-9,.]*(?:[，。；、！？：]|[\u4e00-\u9fff]|\s+[a-zA-Z]{2,}\b)")


def _math_inline(state, silent):
    src, start = state.src, state.pos
    if src[start] not in "\\$":
        return False
    opener = src[start:start + 2]
    if opener not in _CLOSERS:
        opener = src[start]
    closer = _CLOSERS.get(opener)
    if not closer:
        return False
    first = start + len(opener)
    limit = min(state.posMax, first + _MATH_LIMIT)
    if first >= limit or (opener == "$" and src[first].isspace()):
        return False
    pos = first
    while pos < limit:
        if src.startswith(closer, pos, limit):
            break
        if src[pos] == "`" or (opener == "$" and src[pos] == "\n"):
            return False
        pos += 2 if src[pos] == "\\" else 1
    if pos >= limit or not src[first:pos].strip():
        return False
    end = pos + len(closer)
    # Do not pair the two prices in "$5 to $10" or "$5–$10".
    if opener == "$" and (src[pos - 1].isspace() or _PRICE_TEXT.match(src[first:pos])
                          or (end < state.posMax and src[end] in "0123456789")):
        return False
    if not silent:
        state.push("formula", "span", 0).content = src[start:end]
    state.pos = end
    return True


def _math_block(state, start, end, silent):
    # A display delimiter on a line of its own can contain Markdown block markers.
    begin = state.bMarks[start] + state.tShift[start]
    opener = state.src[begin:state.eMarks[start]].rstrip()
    if opener not in ("$$", r"\[") or state.is_code_block(start):
        return False
    for line in range(start + 1, end):
        pos = state.bMarks[line] + state.tShift[line]
        if state.eMarks[line] - begin > _MATH_LIMIT:
            return False
        if not state.isEmpty(line) and state.sCount[line] < state.blkIndent:
            return False
        if state.src[pos:state.eMarks[line]].rstrip() != _CLOSERS[opener]:
            continue
        if line == start + 1:
            return False
        if not silent:
            state.line = line + 1
            token = state.push("formula", "span", 0)
            token.block = True
            token.map = [start, state.line]
            token.content = state.getLines(start, state.line, state.blkIndent, False).strip()
        return True
    return False


def _formula_html(tokens, index, options, env):
    token = tokens[index]
    return '<span class="formula">' + escape(token.content, quote=False) + "</span>" + ("\n" if token.block else "")


_MD.inline.ruler.before("escape", "formula", _math_inline)
_MD.block.ruler.before("fence", "formula", _math_block, {"alt": ["paragraph"]})
_MD.renderer.rules["formula"] = _formula_html


def format_note(raw: str) -> dict:
    text = _GROUP.sub("", raw.replace("\r\n", "\n"), count=1)
    env = {}
    tokens = _MD.parse(text, env)
    links = []
    for block in tokens:
        for token in block.children or ():
            if token.type == "image":
                token.type = "text"
                token.content = "〔图片 · " + (token.content or "未加载") + "〕"
                continue
            if token.type != "link_open":
                continue
            href = unquote(token.attrGet("href") or "").removeprefix("./")
            if re.fullmatch(r"[^/\\:#?]+\.md", href):
                target = href[:-3]
                if target not in links:
                    links.append(target)
                token.attrSet("data-note", target)
                token.attrSet("href", "#note/" + quote(target, safe=""))
            elif href.startswith(("https://", "http://")):
                token.attrSet("rel", "noreferrer noopener")
                token.attrSet("target", "_blank")
            elif not href.startswith("#"):
                token.attrSet("href", "#")
    return {"html": _MD.renderer.render(tokens, _MD.options, env), "links": links}


def render_note(raw: str) -> str:
    return format_note(raw)["html"]
