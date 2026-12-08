#!/usr/bin/env python3
"""把洛谷开放题库 NDJSON.GZ 转成每题一个 Markdown 文件。"""

import argparse
import base64
import binascii
import gzip
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

LUOGU = "https://www.luogu.com.cn"
BILIBILI_VIDEO = "https://www.bilibili.com/video/"
STAMP = ".source.sha256"
ASSETS = "assets"
MAX_REMOVAL_FRACTION = 0.05
LUOGU_PATHS = (
    "/problem/", "/user/", "/discuss/", "/paste/", "/contest/", "/ticket/", "/upload/",
)
INLINE = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`)[\s\S]*?(?<!`)(?P=ticks)(?!`)"
    r"|\\(?:!?\[[^\]\n]*\]\([^)\n]*\)|::|[^\w\s])"
    r"|!\[(?P<alt>[^\]\n]*)\]\(bilibili:(?P<video>[^)\s]+)\)"
    r"|!\[(?P<image_alt>[^\]\n]*)\]\(data:image/(?P<image_type>jpeg|png|gif|webp);"
    r"base64,(?P<image_data>[^)\s]+)\)"
    r"|(?P<anti_ai>^[ \t]*:{2,}anti-ai[^\n]*(?:\n|$)|::anti-ai\[[^\]\n]*\])"
    r"|(?P<start>\]\([ \t]*<?|^ {0,3}\[[^\]\n]+\]:[ \t]*<?)"
    r"(?P<path>[^\s)>]+)",
    re.MULTILINE,
)
IMAGE = re.compile(r"!\[[^\]\n]*\]\(.+\)")
DISPLAY_MATH = re.compile(r"^([ \t]*)\\\[(.*)$")
MATH_CLOSE = re.compile(r"(?<!\\)\\\][ \t]*$")
ANTI_AI_LINE = re.compile(r"^[ \t]*:{2,}anti-ai")
FENCE = re.compile(r"^([ \t]*)(`{3,}|~{3,})(.*)$")
QUOTE = re.compile(r"^ {0,3}>[ \t]?(.*)$")
DIRECTIVE = re.compile(
    r"^\s*(:{3,})([A-Za-z][\w-]*)(?:\[(.*?)\])?(?:\{([^}]*)\})?\s*$"
)
DIRECTIVE_CLOSE = re.compile(r"^\s*:{3,}\s*$")
DIRECTIVE2 = re.compile(r"^\s*::([a-z][\w-]*)(?:\{.*?\}|\[.*?\])\s*$")
SEP_CELL = re.compile(r":?-+:?")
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
    return "|" in line and any(cells) and all(not c or SEP_CELL.fullmatch(c) for c in cells)


def is_table_start(lines, i):
    return "|" in lines[i] and i + 1 < len(lines) and is_sep_line(lines[i + 1])


def table_block(lines, start):
    end = start + 2
    while end < len(lines) and "|" in lines[end]:
        if re.match(r"^\s*(?:>|#{1,6}(?:\s|$)|[-+*]\s|\d+[.)]\s)", lines[end]):
            break
        end += 1
    return end


def normalize_table(lines):
    header, separator, *rows = map(split_row, lines)
    width = max(len(header), max(map(len, rows), default=0))
    image = None
    if (
        rows and len(header) == len(separator) == width - 1
        and len(rows[-1]) == width and IMAGE.fullmatch(rows[-1][-1])
        and all(len(row) < width for row in rows[:-1])
    ):
        image = rows[-1].pop()
        width -= 1
    if (
        not image and len(header) == len(separator) == width and all(separator)
        and not any("^" in row for row in rows)
    ):
        return lines

    indent = lines[0][:len(lines[0]) - len(lines[0].lstrip(" \t"))]
    header += [""] * (width - len(header))
    separator = [cell or "---" for cell in separator[:width]]
    separator += ["---"] * (width - len(separator))
    previous = header
    for row in rows:
        row += [""] * (width - len(row))
        for col, cell in enumerate(row):
            if cell == "^":
                row[col] = previous[col]
        previous = row

    result = [indent + "| " + " | ".join(row) + " |" for row in [header, separator, *rows]]
    if image:
        result.extend(["", indent + image])
    return result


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


def bilibili_link(m):
    """把洛谷的 ![](bilibili:...) 嵌入转成 www.bilibili.com 视频链接。"""
    alt = m["alt"].strip()
    video, _, query = m["video"].partition("?")
    if video.lower().startswith("av"):
        aid = video[2:]
    elif video.isdigit():
        aid = video
    else:
        aid = None

    if aid is not None:
        src = BILIBILI_VIDEO + "av" + aid
        label = "av" + aid
    else:
        src = BILIBILI_VIDEO + video
        label = video

    page = re.search(r"(?:^|&)(?:page|p)=(\d+)", query)
    if page and page[1] != "1":
        src += "?p=" + page[1]
        label += " P" + page[1]

    return "[▶ %s](%s)" % (alt or "Bilibili 视频 " + label, src)


def convert_inline(text, save_image):
    def replace(m):
        if m["video"]:
            return bilibili_link(m)
        if m["image_data"] and save_image:
            try:
                image = base64.b64decode(m["image_data"], validate=True)
            except binascii.Error:
                return m[0]
            return "![%s](%s)" % (m["image_alt"], save_image(image, m["image_type"]))
        if m["anti_ai"]:
            return ""
        path = m["path"]
        if path is None or path.startswith("//"):
            return m[0]
        luogu_path = "/" + path.removeprefix("luogu://").removeprefix("./").lstrip("/")
        if path == "/" or luogu_path.startswith(LUOGU_PATHS):
            return m["start"] + LUOGU + luogu_path
        return m[0]

    return INLINE.sub(replace, text)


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


def fix(text, nested=False, save_image=None):
    """处理洛谷自定义 Markdown，尽量转成 GitHub 可渲染的写法。"""
    lines = text.split("\n")
    out = []
    paragraph = []
    i = 0
    fence = None
    last_content = len(text.rstrip().split("\n")) - 1

    def flush():
        if paragraph:
            out.extend(convert_inline("\n".join(paragraph), save_image).split("\n"))
            paragraph.clear()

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
            flush()
            fence = marker
            out.append(line)
            i += 1
            continue

        quote = QUOTE.match(line)
        if quote:
            flush()
            start = i
            quoted = []
            while quote:
                quoted.append(quote[1])
                i += 1
                quote = QUOTE.match(lines[i]) if i < len(lines) else None
            original = "\n".join(quoted)
            converted = fix(original, nested=True, save_image=save_image)
            if converted == original:
                out.extend(lines[start:i])
            else:
                out.extend(quote_lines(converted.split("\n")))
            continue

        # 用空行把洛谷表格与前面的列表或段落隔开。
        if re.match(r"^\s*::cute-table(?:\{[^}]*\})?\s*$", line):
            flush()
            if out and out[-1].strip() and i + 1 < len(lines) and lines[i + 1].strip():
                out.append("")
            i += 1
            continue

        if is_table_start(lines, i):
            flush()
            end = table_block(lines, i)
            rows = normalize_table(lines[i:end])
            out.extend(convert_inline(row, save_image) for row in rows)
            i = end
            continue

        math = DISPLAY_MATH.match(line.removesuffix("\r"))
        if math:
            close = MATH_CLOSE.search(math[2])
            if close:
                flush()
                out.extend([math[1] + "$$", math[1] + math[2][:close.start()].strip(), math[1] + "$$"])
                i += 1
                continue
            if not math[2].strip():
                end = next((j for j in range(i + 1, len(lines)) if lines[j].strip() == r"\]"), None)
                if end is not None:
                    flush()
                    out.extend([math[1] + "$$", *lines[i + 1:end], math[1] + "$$"])
                    i = end + 1
                    continue

        if ANTI_AI_LINE.match(line):
            paragraph.append(line)
            i += 1
            continue

        mo = DIRECTIVE.match(line)
        if mo:
            flush()
            close = find_close(lines, i)
            if close is None:
                close = len(lines)
            indent = line[:len(line) - len(line.lstrip(" \t"))]
            inner = "\n".join(row.removeprefix(indent) for row in lines[i + 1:close])
            name = mo.group(2)
            child_nested = nested or name in ALERTS or name == "epigraph"
            block = render_directive(
                name, mo.group(3), mo.group(4), fix(inner, child_nested, save_image), nested,
            )
            if block and out and out[-1].strip():
                out.append("")
            out.extend(indent + row if row else "" for row in block)
            i = close + 1 if close < len(lines) else close
            if block and i < len(lines) and lines[i].strip():
                out.append("")
            continue

        if DIRECTIVE_CLOSE.match(line):
            i += 1
            continue

        if DIRECTIVE2.match(line):
            i += 1
            continue

        if line.strip():
            paragraph.append(line)
        else:
            flush()
            out.append(line)
        i += 1

    flush()
    if fence is not None:
        out.append(fence[1] + fence[2])

    return "\n".join(out)


def strip_embedded_samples(text, samples):
    before, heading, body = text.rpartition("\n## 输入输出样例\n")
    if not heading or not samples:
        return text
    if body.strip() == "无":
        return before

    # 只有内嵌代码块和结构化样例相同，且中间没有解释时才去重。
    blocks = re.findall(r"^```[^\n]*\n(.*?)^```[ \t]*$", body, re.MULTILINE | re.DOTALL)
    expected = [value.rstrip("\n") for pair in samples for value in pair]
    if [block.rstrip("\n") for block in blocks] != expected:
        return text
    remainder = re.sub(r"^```[^\n]*\n.*?^```[ \t]*$", "", body, flags=re.MULTILINE | re.DOTALL)
    if all(re.fullmatch(r"### 样例(?:输入|输出) \$\d+\$", line) for line in remainder.splitlines() if line.strip()):
        return before
    return text


def front_matter(d):
    tags = d.get("tags") or []
    lines = ["---", "pid: " + d["pid"], "difficulty: %d" % d["difficulty"]]
    if tags:
        lines.append("tags:")
        lines.extend("  - " + json.dumps(tag, ensure_ascii=False) for tag in tags)
    else:
        lines.append("tags: []")
    lines.append("---")
    return lines


def limit_line(d):
    limits = d.get("limits") or {}
    times = limits.get("time") or []
    memory = limits.get("memory") or []
    if not times or not memory:
        return None
    return "**时空限制**：%dms / %.2fMB" % (max(times), max(memory) / 1024)


def convert_record(d, save_image=None):
    chinese = (d.get("translations") or {}).get("zh-CN") or {}
    statement = chinese if (chinese.get("description") or "").strip() else d
    parts = front_matter(d) + ["", "# %s %s" % (d["pid"], statement.get("title") or d["title"]), ""]
    limit = limit_line(d)
    if limit:
        parts += [limit, ""]
    samples = d.get("samples") or []

    def sec(name, key):
        value = strip_embedded_samples(statement.get(key) or "", samples)
        value = fix(value, save_image=save_image).strip()
        first, _, rest = value.partition("\n")
        if first.rstrip() == "## " + name:
            value = rest.strip()
        if value:
            parts.extend(["## " + name, "", value, ""])

    sec("题目背景", "background")
    sec("题目描述", "description")
    sec("输入格式", "inputFormat")
    sec("输出格式", "outputFormat")

    if samples:
        parts += ["## 输入输出样例", ""]
    for i, (inp, oup) in enumerate(samples, 1):
        parts.extend(["### 样例 %d" % i, ""])
        for label, value in (("输入", inp), ("输出", oup)):
            fence = fence_for(value)
            parts.extend(["**" + label + "**", "", fence + "plaintext"])
            if value:
                parts.append(value.removesuffix("\n"))
            parts.extend([fence, ""])

    sec("说明/提示", "hint")
    return "\n".join(parts) + "\n"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot_hash(path):
    digest = hashlib.sha256()
    for file in sorted(path.rglob("*")):
        if file.is_file() and file != path / STAMP:
            digest.update(os.fsencode(file.relative_to(path)))
            digest.update(b"\0" + bytes.fromhex(sha256(file)))
    return digest.hexdigest()


def check_removed_problems(previous, snapshot):
    for folder in sorted(previous.iterdir()):
        if not folder.is_dir():
            continue
        problem_ids = {p.stem for p in folder.glob("*/*.md")}
        if not problem_ids:
            continue
        current = {p.stem for p in (snapshot / folder.name).glob("*/*.md")}
        removed = problem_ids - current
        if len(removed) / len(problem_ids) >= MAX_REMOVAL_FRACTION:
            raise SystemExit(
                "snapshot would remove %d of %d %s problems; use --allow-large-removals to confirm"
                % (len(removed), len(problem_ids), folder.name)
            )


def write_snapshot(src, out):
    def save_image(image, extension):
        if extension == "jpeg":
            extension = "jpg"
        filename = hashlib.sha256(image).hexdigest() + "." + extension
        assets = out / ASSETS
        assets.mkdir(exist_ok=True)
        (assets / filename).write_bytes(image)
        return "../../%s/%s" % (ASSETS, filename)

    count = 0
    with gzip.open(src, "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            pid, problem_type = d["pid"], d["type"]
            if not PATH_COMPONENT.fullmatch(pid) or not PATH_COMPONENT.fullmatch(problem_type):
                raise ValueError("invalid problem ID or type on line %d" % (count + 1))
            num = int(re.sub(r"\D", "", pid) or "0")
            bucket = str(num // 1000 * 1000)
            dest = out / problem_type / bucket
            dest.mkdir(parents=True, exist_ok=True)
            with (dest / (pid + ".md")).open("x", encoding="utf-8") as g:
                g.write(convert_record(d, save_image))
            count += 1

    if not count:
        raise ValueError("source contains no problems")
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, metavar="latest.ndjson.gz")
    parser.add_argument("output", type=Path, metavar="output_dir")
    parser.add_argument("--force", action="store_true", help="rebuild even when the source and snapshot match")
    parser.add_argument("--allow-large-removals", action="store_true", help="allow a large drop in problem IDs")
    args = parser.parse_args()

    out = Path(os.path.abspath(args.output))
    digest = sha256(args.source) + ":" + sha256(__file__)
    stamp = out / STAMP
    if not args.force and stamp.is_file():
        recorded = stamp.read_text(encoding="utf-8").splitlines()
        if len(recorded) == 2 and recorded[0] == digest and recorded[1] == snapshot_hash(out):
            print("source and snapshot unchanged, skip")
            return 0

    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".luogu-", dir=out.parent))
    snapshot = staging / "snapshot"
    previous = staging / "previous"
    published = False
    try:
        count = write_snapshot(args.source, snapshot)
        if out.is_dir() and not args.allow_large_removals:
            check_removed_problems(out, snapshot)
        (snapshot / STAMP).write_text(digest + "\n" + snapshot_hash(snapshot) + "\n", encoding="utf-8")
        if out.is_dir():
            os.rename(out, previous)
        try:
            os.rename(snapshot, out)
            published = True
        except BaseException:
            if previous.is_dir():
                os.rename(previous, out)
            raise
    finally:
        if published or not previous.is_dir():
            shutil.rmtree(staging)

    print("converted %d problems -> %s" % (count, out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
