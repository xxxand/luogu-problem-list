# 洛谷公开题库（Markdown 版）

每天从洛谷开放平台同步公开题库，转换成每题一个 Markdown 文件，便于本地阅读和全文搜索。

- 数据源：<https://cdn.luogu.com.cn/problemset-open/latest.ndjson.gz>
- 单题示例：[P18118.md](P18118.md)
- 转换脚本：[scripts/convert.py](scripts/convert.py)
- 定时任务：[.github/workflows/sync.yml](.github/workflows/sync.yml)，每天 UTC 03:17，也支持手动触发

## 目录结构

```
data/P/1001/P1001.md
data/P/18118/P18118.md
data/B/3785/B3785.md
```

题目按题号千位分目录，避免单目录文件过多。

## 转换内容

- 解码 NDJSON 中的 `\uXXXX` 转义
- 拆分为题目背景、题目描述、输入格式、输出格式、样例、说明/提示
- 样例放进 `plaintext` 代码块，自动选择足够长的 fence
- `::cute-table{tuack}` 转标准 Markdown 表格，`^` 合并单元格按列继承上一行
- `::anti-ai[...]`、`:::info[...]`、`:::align{...}` 等洛谷自定义语法做基础清理
- 保留原始 Markdown 与 LaTeX，GitHub 可直接渲染

## 说明

题库内容版权归洛谷及出题人所有，本仓库仅用于数据同步与格式转换演示。题目原文、附件及评测数据以洛谷网站为准。
