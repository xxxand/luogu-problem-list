# 洛谷公开题库（Markdown 版）

每天从洛谷开放平台同步公开题库，转换成每题一个 Markdown 文件，便于本地阅读和全文搜索。

- 数据源：<https://cdn.luogu.com.cn/problemset-open/latest.ndjson.gz>
- 转换脚本：[scripts/convert.py](scripts/convert.py)
- 定时任务：[.github/workflows/sync.yml](.github/workflows/sync.yml)，每天北京时间 06:00（UTC 22:00）自动运行，也支持手动触发

## 展示

下面直接链接到题库里的源文件，GitHub 会按 Markdown 正常渲染。

| 题目 | 文件 | 覆盖格式 |
|---|---|---|
| P18118 | [data/P/18000/P18118.md](data/P/18000/P18118.md) | 基础题面、样例 |
| P13732 | [data/P/13000/P13732.md](data/P/13000/P13732.md) | NOTE + WARNING、表格、图片、LaTeX |
| P13731 | [data/P/13000/P13731.md](data/P/13000/P13731.md) | 3 × TIP + 3 × NOTE、表格、代码 |
| P3026 | [data/P/3000/P3026.md](data/P/3000/P3026.md) | CAUTION |

## 目录结构

```
data/P/1000/P1001.md
data/P/18000/P18118.md
data/B/3000/B3785.md
```

题目按题号所在的千位区间分目录，例如 1000～1999、2000～2999、18000～18999。

## 转换内容

- 解码 NDJSON 中的 `\uXXXX` 转义
- 正文拆分为题目背景、题目描述、输入格式、输出格式、样例、说明/提示
- 有样例时，使用足够长的 `plaintext` 代码围栏展示
- 修正节末缩进过深的结束围栏，并补齐未闭合的围栏
- 已经是 GFM 的表格保持原样，只有出现 `^` 合并单元格的洛谷表格才重写
- `::cute-table{tuack}` 指令行删除，表格按需转换
- `::anti-ai[...]` 整行删除
- `:::info` / `:::success` / `:::warning` / `:::error` 转成 GitHub 提示块（NOTE / TIP / WARNING / CAUTION）
- `:::epigraph` 转成引用块，`:::align{...}` 转成 `<div align="...">`
- 洛谷站内相对链接转换为绝对地址，旧 `/upload/images2/` 图片指向 Baekjoon 图床
- `{open}` / `{close}` 的折叠状态不保留
- 保留原始 Markdown 与 LaTeX，GitHub 可直接渲染

## 不包含的内容

- **源 NDJSON**：`latest.ndjson.gz` 不提交到仓库，Actions 每次运行时临时下载。
- **附件文件**：不包含 `.in`、`.ans`、`.zip` 等题目附件。
- **附件链接**：源数据没有 `attachments` 字段；正文里写“见附件中的 `xxx.in`”的题目，多数只是文字路径，没有可点击的下载链接。少数题目正文自带外链，会原样保留。
- **题面图片**：使用原始图床外链，没有镜像到仓库。
- **评测数据、题解、提交记录**：均不包含。

题目附件、评测数据和图片以洛谷原题页为准。

## 说明

题库内容版权归洛谷及出题人所有，本仓库仅用于数据同步与格式转换演示。题目原文、附件及评测数据以洛谷网站为准。
