#!/usr/bin/env python3
"""把洛谷开放题库 NDJSON.GZ 转成每题一个 Markdown 文件。"""

import gzip
import hashlib
import json
import os
import re
import sys

VERSION = "1"

FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
DIRECTIVE_OPEN = re.compile(
    r"^\s*:::([A-Za-z][\w-]*)(?:\[(.*?)\])?(?:\{.*?\})?\s*$"
)
DIRECTIVE_CLOSE = re.compile(r"^\s*:::\s*$")
DIRECTIVE2 = re.compile(r"^\s*::([a-z][\w-]*)(?:\{.*?\}|\[.*?\])\s*$")


def fence_for(text):
    runs = [len(m) for m in re.findall(r"`+", text)]
    return "`" * max(3, (max(runs) + 1) if runs else 3)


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

        # ::cute-table{tuack} 里的 ^ 表示合并到上一行
        if line.strip().startswith("::cute-table"):
            i += 1
            while i < len(lines) and lines[i].strip() == "":
                i += 1
            start = i
            while i < len(lines) and lines[i].startswith("|"):
                i += 1
            rows = [
                [c.strip() for c in r.strip().strip("|").split("|")]
                for r in lines[start:i]
            ]
            if len(rows) >= 2:
                header, sep, body = rows[0], rows[1], rows[2:]
                prev = list(header)
                for row in body:
                    for k, cell in enumerate(row):
                        if cell == "^":
                            row[k] = prev[k]
                    prev = list(row)
                out.append("| " + " | ".join(header) + " |")
                out.append("| " + " | ".join(sep) + " |")
                out.extend("| " + " | ".join(r) + " |" for r in body)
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

        out.append(re.sub(r"::anti-ai\[([^\]]*)\]", r"\1", line))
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

    count = 0
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            num = re.sub(r"\D", "", d["pid"]) or "0"
            dest = os.path.join(out, d["type"], num)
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
