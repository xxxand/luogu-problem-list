#!/usr/bin/env python3
"""把洛谷开放题库 NDJSON.GZ 转成每题一个 Markdown 文件。"""

import gzip
import hashlib
import json
import os
import re
import shutil
import sys

VERSION = "3"

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
DIRECTIVE_OPEN = re.compile(
    r"^\s*:{3,}([A-Za-z][\w-]*)(?:\[(.*?)\])?(?:\{.*?\})?\s*$"
)
DIRECTIVE_CLOSE = re.compile(r"^\s*:{3,}\s*$")
DIRECTIVE2 = re.compile(r"^\s*::([a-z][\w-]*)(?:\{.*?\}|\[.*?\])\s*$")
SEP_CELL = re.compile(r"^:?-{1,}:?$")


def fence_for(text):
    runs = [len(m) for m in re.findall(r"`+", text)]
    return "`" * max(3, (max(runs) + 1) if runs else 3)


def split_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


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
        first_body = 2

    prev = list(rows[0])
    for row in rows[first_body:]:
        for k, cell in enumerate(row):
            if cell == "^" and k < len(prev):
                row[k] = prev[k]
        prev = list(row)

    return ["| " + " | ".join(r) + " |" for r in rows]


def fix(text):
    """处理洛谷自定义 Markdown，尽量转成 GitHub 可渲染的写法。"""
    lines = text.split("\n")
    out = []
    i = 0
    fence = None

    while i < len(lines):
        line = lines[i]

        if fence:
            out.append(line)
            m = FENCE.match(line)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
                fence = None
            i += 1
            continue

        m = FENCE.match(line)
        if m:
            fence = m.group(1)
            out.append(line)
            i += 1
            continue

        # 洛谷表格：::cute-table{tuack}；只有出现 ^ 合并标记时才重写
        if line.strip().startswith("::cute-table"):
            i += 1
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            if i < len(lines) and is_table_start(lines, i):
                end = table_block(lines, i)
                if has_merge_marker(lines, i, end):
                    out.extend(normalize_table(lines, i, end))
                else:
                    out.extend(lines[i:end])
                i = end
            continue

        if is_table_start(lines, i):
            end = table_block(lines, i)
            if has_merge_marker(lines, i, end):
                out.extend(normalize_table(lines, i, end))
            else:
                out.extend(lines[i:end])
            i = end
            continue

        if re.match(r"^\s*:{2,}anti-ai", line):
            i += 1
            continue

        mo = DIRECTIVE_OPEN.match(line)
        if mo:
            title = mo.group(2)
            if title:
                out.append("**" + title + "**")
            i += 1
            continue

        if DIRECTIVE_CLOSE.match(line):
            i += 1
            continue

        if DIRECTIVE2.match(line):
            i += 1
            continue

        out.append(re.sub(r"::anti-ai\[[^\]]*\]", "", line))
        i += 1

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

    parts += ["## 输入输出样例", ""]
    for i, (inp, oup) in enumerate(d.get("samples") or [], 1):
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

    if os.path.isdir(out):
        shutil.rmtree(out)

    count = 0
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            num = int(re.sub(r"\D", "", d["pid"]) or "0")
            bucket = str(num // 1000 * 1000)
            dest = os.path.join(out, d["type"], bucket)
            os.makedirs(dest, exist_ok=True)
            with open(os.path.join(dest, d["pid"] + ".md"), "w", encoding="utf-8") as g:
                g.write(convert_record(d))
            count += 1

    os.makedirs(out, exist_ok=True)
    with open(stamp, "w", encoding="utf-8") as f:
        f.write(digest + "\n")

    print("converted %d problems -> %s" % (count, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
