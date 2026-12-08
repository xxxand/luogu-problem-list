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
| P10886 | [data/P/10000/P10886.md](data/P/10000/P10886.md) | Bilibili 视频链接 |

## 目录结构

```
data/P/1000/P1001.md
data/P/18000/P18118.md
data/B/3000/B3785.md
```

题目按题号所在的千位区间分目录，例如 1000～1999、2000～2999、18000～18999。

## 转换内容

- 每题开头生成 YAML front matter：`pid`、`difficulty`（洛谷难度等级整数，`0` 表示暂无评定）和 `tags`（源数据标签，原样保留）
- 标题下标注时空限制，时间和内存均取各测试点的最大值
- 解码 NDJSON 中的 `\uXXXX` 转义
- 优先使用简中题面，缺少简中题面时使用源数据的默认语言
- 正文拆分为题目背景、题目描述、输入格式、输出格式、样例、说明/提示
- 样例分别标注输入和输出，以 `plaintext` 代码围栏保留原始内容和末尾空行
- 修正节末缩进过深的结束围栏，并补齐未闭合的围栏
- 展开洛谷表格的 `^` 合并单元格，修复表格边界和列数不一致的问题
- `::anti-ai[...]` 整行删除
- `:::info` / `:::success` / `:::warning` / `:::error` 转成 GitHub 提示块（NOTE / TIP / WARNING / CAUTION）
- `:::epigraph` 转成引用块，`:::align{...}` 转成 `<div align="...">`
- `![](bilibili:...)` 转成指向 `www.bilibili.com` 的视频链接，保留 BV 号、av 号与分 P
- 洛谷站内相对链接转换为洛谷绝对地址；外部链接和图床地址按源数据保留，由洛谷维护
- 题面中的 Base64 图片提取到 `data/assets/`，正文使用相对路径引用
- `{open}` / `{close}` 的折叠状态不保留
- 将 `\[...\]` 独立公式转换为 GitHub 支持的 `$$` 格式

## 本地同步

```sh
python scripts/convert.py latest.ndjson.gz data
```

源文件、脚本和已生成的快照均一致时会跳过转换。可用 `--force` 强制重建。若某类题目将删除至少 5% 的现有题号，脚本会保留当前快照并退出。确认这是上游的正常变更后，可用 `--allow-large-removals` 应用更新。

## 不包含的内容

- **源 NDJSON**：`latest.ndjson.gz` 不提交到仓库，Actions 每次运行时临时下载。
- **附件文件**：不包含 `.in`、`.ans`、`.zip` 等题目附件。
- **附件链接**：源数据没有 `attachments` 字段；正文里写“见附件中的 `xxx.in`”的题目，多数只是文字路径，没有可点击的下载链接。少数题目正文自带外链，会原样保留。
- **远程题面图片**：使用原始图床外链。
- **评测数据、题解、提交记录**：均不包含。

题目附件、评测数据和图片以洛谷原题页为准。

## 已知题面问题

- [P3493](data/P/3000/P3493.md)：源数据的输入说明截断在图片链接中间。
- [P3494](data/P/3000/P3494.md)：源数据的按键说明截断在图片链接中间。
- [P2756](data/P/2000/P2756.md)：源数据把「同一组配对关系只会给出一次」写在 `::anti-ai[...]` 标记内。该标记按转换规则过滤，这句话因此未出现在 Markdown 题面中。

### 失效图片的查阅来源

以下题目在旧 `main.edu.pl` 图床上的公式图有失效情况。表中列出 Szkopuł 归档题面和实测能读取的图片示例。若直链打不开，可以先打开归档题面；英文版公式图以英文语言偏好访问时可读取。

| 题目 | 归档题面 | 图片示例 |
|---|---|---|
| [P3493](data/P/3000/P3493.md) | [Island](https://szkopul.edu.pl/problemset/problem/6OBIhkGGyfsXCmGFAAe_JW2Y/site/) | [输入格式中的公式](https://szkopul.edu.pl/problemset/problem/6OBIhkGGyfsXCmGFAAe_JW2Y/site/images/OI16/wsp-en-tex.1.png) |
| [P3494](data/P/3000/P3494.md) | [The Code（波兰语题面）](https://szkopul.edu.pl/problemset/problem/hAWG6xh9ehn2gjGUvkJ6qJmv/site/) | [题目描述中的公式](https://szkopul.edu.pl/problemset/problem/hAWG6xh9ehn2gjGUvkJ6qJmv/site/images/OI16/kod-tex.1.png) |
| [P3560](data/P/3000/P3560.md) | [Colorful Chain](https://szkopul.edu.pl/problemset/problem/MAWN1VdLdXO29VvrVYuYxQyw/site/) | [题目描述中的公式](https://szkopul.edu.pl/problemset/problem/MAWN1VdLdXO29VvrVYuYxQyw/site/images/OI20/lan-en-tex.1.png) |
| [P3568](data/P/3000/P3568.md) | [Snake](https://szkopul.edu.pl/problemset/problem/QAgI7JLH5V0TTGSBW9hCjGPz/site/) | [棋盘大小公式](https://szkopul.edu.pl/problemset/problem/QAgI7JLH5V0TTGSBW9hCjGPz/site/images/OI21/waz-en-tex.1.png) |

[P3490](data/P/3000/P3490.md) 的旧英文题面也有失效的公式图，仓库当前采用的简中题面可以直接阅读公式。

## 说明

题库内容版权归洛谷及出题人所有，本仓库仅用于数据同步与格式转换演示。题目原文、附件及评测数据以洛谷网站为准。
