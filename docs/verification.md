# 本机验证记录

记录 2026-12-10 在 macOS（Python 3.9.6）上的一次完整验证。数据目录为临时目录，不影响 `data/`。

## 自动测试

```bash
.venv/bin/python -m pytest -q          # 38 passed
node --check paper_deadlines/static/app.js
```

## 真实同步

```bash
PAPER_DEADLINES_DATA=/tmp/pd-smoke .venv/bin/python -m paper_deadlines sync
```

- 目录：aideadlines ML / CV / NLP / RO 共 46 个会议，加 18 个期刊。CCF 等级全部按 ccf.org.cn 匹配；ICLR、CoRL、RSS 不在目录中，标为「未收录」；CL（Computational Linguistics）按全称匹配为 B 类，没有被误配到软件工程领域的同名简称。
- 默认关注 14 个 CCF-A 条目：AAAI、ACL、ACM MM、ACM SIGGRAPH、CVPR、ICCV、ICML、IJCAI、NeurIPS，以及 AIJ、IJCV、JMLR、TIP、TPAMI。
- 4 个条目并发抓取，模型网关可用，14 个条目用时约 1 分钟，没有报错。

| 条目 | 方式 | 结果 |
| --- | --- | --- |
| CVPR 2027 | Dates 页面 + 模型 | 注册、投稿、补充材料、审稿意见、录用 5 个日期，AoE 正确换算（如 `Nov 16 '26 (AoE)` → 2026-11-17 19:59）；Author Kit、OpenReview 入口、7 条投稿须知 |
| ICML 2027 | Dates 页面 + 模型 | 摘要 2027-01-15 19:59、论文 2027-01-23 19:59 等；icml2027 模板、OpenReview、8 条须知 |
| NeurIPS 2026 | Dates 页面 + 模型 | 会期 2026-12-08 起，本届仍在进行，所以保留 |
| ICCV 2027 | Dates 页面 | 官网尚未公布论文截止，只有会期 |
| AAAI 2027 | 官网页面 + 模型 | 11 个事项，`UTC-12` 正确换算；终稿 2026-12-14；Author Kit 与 OpenReview |
| IJCAI 2027 | 官网页面 + 模型 | 摘要 / 全文 / 答辩 / 通知 / 终稿，Authors Kit，7 条须知 |
| ACL 2027 | 官网页面 + 模型 | ARR 截止 2027-01-05 19:59、答辩、通知、终稿，ARR OpenReview 入口 |
| ACM SIGGRAPH 2027 | 官网页面 + 模型 | 论文截止 2027-01-28；摘要截止由 aideadlines 补齐并标注来源 |
| ACM MM 2027 | 官网页面 | 官网首页尚无日期，只显示会期 |
| IJCV | Springer 页面 + 模型 | 投稿须知 8 条、Springer Nature 模板、Editorial Manager；4 个特刊截止 |
| JMLR / TIP | 官网页面 + 模型 | 投稿须知与模板 |
| TPAMI / AIJ | 仅官方链接 | IEEE、ScienceDirect 拒绝脚本请求，需在详情中粘贴页面正文 |

这次验证中发现并修正的问题：

- 官网页面把 Expo、Workshop 也算进会期（如 ICML 2027 被读成 07-31 开始），现在会期优先采用 aideadlines 的正会日期。
- 「Deadline for Reviews」等审稿人事项曾被归为论文截止，现在归入「其他」，日历导入默认不勾选。
- 只写日期、时区为 AoE / UTC-12 的事项（如 AAAI 终稿 `2026-12-14 UTC-12`）现在按当天 23:59 AoE 换算。
- 已结束的往届不再抓取。

## 网页

通过 Playwright 打开本地服务检查会议截止、期刊投稿、日历导入、目录、设置和会议详情：没有脚本错误，390 px 宽度下没有横向溢出。

## 日历

- `/api/calendar/deadlines.ics` 输出 39 个事件，由「日历」识别为 vCalendar 文件；每行不超过 75 字节，截止事项带提前 1 天的提醒。
- 快捷指令「Paper Deadlines - Add Event」尚未安装，页面提示改用 `.ics`；实现说明见 [calendar-shortcut.md](calendar-shortcut.md)。

## 一键启动

```bash
PAPER_DEADLINES_DATA=/tmp/pd-launch ./start.command --no-open
```

首次运行约 1.3 秒后服务就绪（虚拟环境已存在、模型网关已在运行）；再次运行提示「复用已在运行的本地服务」。
