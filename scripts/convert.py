#!/usr/bin/env python3
"""把洛谷开放题库 NDJSON.GZ 转成每题一个 Markdown 文件。"""

import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

VERSION = "7"

LUOGU = "https://www.luogu.com.cn"
BOJ_IMAGES = "https://storage.googleapis.com/gcs-boj-onlinejudgeimages-production"
LUOGU_PATHS = (
    "/problem/", "/user/", "/discuss/", "/paste/", "/contest/", "/ticket/", "/upload/",
)
LINK = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"
    r"|(?P<start>\]\([ \t]*<?)(?P<path>/(?!/)[^\s)>]*)"
)
FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
QUOTE = re.compile(r"^ {0,3}>[ \t]?(.*)$")
DIRECTIVE = re.compile(
    r"^\s*(:{3,})([A-Za-z][\w-]*)(?:\[(.*?)\])?(?:\{([^}]*)\})?\s*$"
)
DIRECTIVE_CLOSE = re.compile(r"^\s*:{3,}\s*$")
DIRECTIVE2 = re.compile(r"^\s*::([a-z][\w-]*)(?:\{.*?\}|\[.*?\])\s*$")
SEP_CELL = re.compile(r"^:?-{1,}:?$")
TABLE_PIPE = re.compile(r"(?<!\\)(?:\\\\)*(\|)")
PATH_COMPONENT = re.compile(r"[A-Za-z0-9_-]+")
ALERTS = {
    "info": "NOTE",
    "success": "TIP",
    "warning": "WARNING",
    "error": "CAUTION",
}


def fence_match(line):
    m = FENCE.match(line.removesuffix("\r"))
    if not m:
        return None
    if m[2][0] == "`" and "`" in m[3]:
        return None
    return m


def closes_fence(line, opening):
    m = FENCE.match(line.removesuffix("\r"))
    return (
        m is not None
        and m[2].startswith(opening[2])
        and not m[3].strip(" \t")
        and len(m[1].expandtabs(4)) <= max(3, len(opening[1].expandtabs(4)))
    )


def fence_for(text):
    runs = [len(m) for m in re.findall(r"`+", text)]
    return "`" * max(3, (max(runs) + 1) if runs else 3)


def split_row(line):
    s = line.strip()
    cells = []
    start = 0
    for match in TABLE_PIPE.finditer(s):
        end = match.start(1)
        cells.append(s[start:end].strip())
        start = end + 1
    cells.append(s[start:].strip())
    if s.startswith("|"):
        cells.pop(0)
    if start == len(s) and len(cells) > 1:
        cells.pop()
    return cells


def is_sep_line(line):
    cells = split_row(line)
    return len(cells) >= 2 and all(
        c == "" or SEP_CELL.match(c.replace(" ", "")) for c in cells
    )


def is_table_start(lines, i):
    if lines[i].lstrip().startswith("|"):
        return True
    return (
        "|" in lines[i]
        and i + 1 < len(lines)
        and is_sep_line(lines[i + 1])
    )


def table_block(lines, start):
    end = start
    while end < len(lines) and lines[end].strip() and "|" in lines[end]:
        end += 1
    return end


def has_merge_marker(lines, start, end):
    return any(
        cell == "^"
        for line in lines[start:end]
        for cell in split_row(line)
    )


def normalize_table(lines, start, end):
    rows = [split_row(l) for l in lines[start:end]]
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]

    first_body = 1
    if len(rows) > 1 and is_sep_line(lines[start + 1]):
        rows[1] = [cell.replace(" ", "") or "---" for cell in rows[1]]
        first_body = 2

    prev = list(rows[0])
    for row in rows[first_body:]:
        for k, cell in enumerate(row):
            if cell == "^" and k < len(prev):
                row[k] = prev[k]
        prev = list(row)

    return ["| " + " | ".join(r) + " |" for r in rows]


def find_close(lines, start):
    depth = 0
    fence = None
    for j in range(start, len(lines)):
        line = lines[j]
        if fence:
            if closes_fence(line, fence):
                fence = None
            continue
        marker = fence_match(line)
        if marker:
            fence = marker
            continue
        if DIRECTIVE.match(line):
            depth += 1
        elif DIRECTIVE_CLOSE.match(line):
            depth -= 1
            if depth == 0:
                return j
    return None


def quote_lines(lines):
    return ["> " + line if line else ">" for line in lines]


def absolutize_links(line):
    def replace(m):
        path = m["path"]
        if path is None:
            return m[0]
        if path.startswith("/upload/images2/"):
            return m["start"] + BOJ_IMAGES + path
        if path == "/" or path.startswith(LUOGU_PATHS):
            return m["start"] + LUOGU + path
        return m[0]

    return LINK.sub(replace, line)


def render_directive(name, title, attr, inner, nested=False):
    body = inner.strip("\n").split("\n") if inner.strip() else []

    if name in ALERTS:
        if nested:
            out = []
            if title:
                out += ["**%s**" % title, ""]
            return out + body
        out = ["> [!%s]" % ALERTS[name]]
        if title:
            out += ["> **%s**" % title, ">"]
        return out + quote_lines(body)

    if name == "epigraph":
        if nested:
            out = []
            if title:
                out += ["**%s**" % title, ""]
            return out + body
        out = []
        if title:
            out += ["> **%s**" % title, ">"]
        return out + quote_lines(body)

    if name in ("align", "aligned"):
        align = attr or "center"
        if align == "centered":
            align = "center"
        return ['<div align="%s">' % align, ""] + body + ["", "</div>"]

    # :::table{cute} 等：去掉外壳，保留内容
    return body


def fix(text, nested=False):
    """处理洛谷自定义 Markdown，尽量转成 GitHub 可渲染的写法。"""
    lines = text.split("\n")
    out = []
    i = 0
    fence = None
    last_content = len(text.rstrip().split("\n")) - 1

    while i < len(lines):
        line = lines[i]

        if fence:
            # 题面末尾缩进过深的结束围栏需要对齐，避免吞掉后续章节。
            if closes_fence(line, fence):
                fence = None
            elif i == last_content and closes_fence(line.lstrip(" \t"), fence):
                line = fence[1] + line.lstrip(" \t")
                fence = None
            out.append(line)
            i += 1
            continue

        marker = fence_match(line)
        if marker:
            fence = marker
            out.append(line)
            i += 1
            continue

        quote = QUOTE.match(line)
        if quote:
            start = i
            quoted = []
            while quote:
                quoted.append(quote[1])
                i += 1
                quote = QUOTE.match(lines[i]) if i < len(lines) else None
            original = "\n".join(quoted)
            converted = fix(original, nested=True)
            if converted == original:
                out.extend(lines[start:i])
            else:
                out.extend(quote_lines(converted.split("\n")))
            continue

        # 洛谷表格：::cute-table{tuack}；只有出现 ^ 合并标记时才重写
        if line.strip().startswith("::cute-table"):
            i += 1
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            continue

        if is_table_start(lines, i):
            end = table_block(lines, i)
            rows = lines[i:end]
            if has_merge_marker(lines, i, end):
                rows = normalize_table(lines, i, end)
            out.extend(absolutize_links(row) for row in rows)
            i = end
            continue

        if re.match(r"^\s*:{2,}anti-ai", line):
            i += 1
            continue

        mo = DIRECTIVE.match(line)
        if mo:
            close = find_close(lines, i)
            if close is None:
                close = len(lines)
            inner = "\n".join(lines[i + 1:close])
            name = mo.group(2)
            child_nested = nested or name in ALERTS or name == "epigraph"
            out.extend(
                render_directive(
                    name,
                    mo.group(3),
                    mo.group(4),
                    fix(inner, child_nested),
                    nested,
                )
            )
            i = close + 1 if close < len(lines) else close
            continue

        if DIRECTIVE_CLOSE.match(line):
            i += 1
            continue

        if DIRECTIVE2.match(line):
            i += 1
            continue

        out.append(absolutize_links(re.sub(r"::anti-ai\[[^\]]*\]", "", line)))
        i += 1

    if fence is not None:
        out.append(fence[1] + fence[2])

    return "\n".join(out)


def convert_record(d):
    parts = ["# %s %s" % (d["pid"], d["title"]), ""]

    def sec(name, value):
        value = fix(value or "")
        if value.strip():
            parts.extend(["## " + name, "", value.strip(), ""])

    sec("题目背景", d.get("background"))
    sec("题目描述", d.get("description"))
    sec("输入格式", d.get("inputFormat"))
    sec("输出格式", d.get("outputFormat"))

    samples = d.get("samples") or []
    if samples:
        parts += ["## 输入输出样例", ""]
    for i, (inp, oup) in enumerate(samples, 1):
        f = fence_for(inp + oup)
        parts += [
            "### 样例 %d" % i,
            "",
            f + "plaintext",
            inp.rstrip("\n"),
            f,
            "",
            f + "plaintext",
            oup.rstrip("\n"),
            f,
            "",
        ]

    sec("说明/提示", d.get("hint"))
    return "\n".join(parts) + "\n"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_snapshot(src, out, digest):
    count = 0
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            pid, problem_type = d["pid"], d["type"]
            if not PATH_COMPONENT.fullmatch(pid) or not PATH_COMPONENT.fullmatch(problem_type):
                raise ValueError("invalid problem ID or type on line %d" % (count + 1))
            num = int(re.sub(r"\D", "", pid) or "0")
            bucket = str(num // 1000 * 1000)
            dest = os.path.join(out, problem_type, bucket)
            os.makedirs(dest, exist_ok=True)
            with open(os.path.join(dest, pid + ".md"), "x", encoding="utf-8") as g:
                g.write(convert_record(d))
            count += 1

    if not count:
        raise ValueError("source contains no problems")
    with open(os.path.join(out, ".source.sha256"), "w", encoding="utf-8") as f:
        f.write(digest + "\n")
    return count


def main():
    if len(sys.argv) != 3:
        print("usage: convert.py latest.ndjson.gz output_dir", file=sys.stderr)
        return 2

    src, out = sys.argv[1], sys.argv[2]
    digest = VERSION + ":" + sha256(src)
    stamp = os.path.join(out, ".source.sha256")

    if os.path.exists(stamp):
        with open(stamp, encoding="utf-8") as f:
            if f.read().strip() == digest:
                print("source unchanged, skip")
                return 0

    out = os.path.abspath(out)
    parent = os.path.dirname(out)
    os.makedirs(parent, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".luogu-", dir=parent)
    snapshot = os.path.join(staging, "snapshot")
    previous = os.path.join(staging, "previous")
    published = False
    try:
        count = write_snapshot(src, snapshot, digest)
        if os.path.isdir(out):
            os.rename(out, previous)
        try:
            os.rename(snapshot, out)
            published = True
        except BaseException:
            if os.path.isdir(previous):
                os.rename(previous, out)
            raise
    finally:
        if published or not os.path.isdir(previous):
            shutil.rmtree(staging)

    print("converted %d problems -> %s" % (count, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
