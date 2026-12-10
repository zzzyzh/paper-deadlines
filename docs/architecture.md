# Architecture

## 分层

`sources.py` 读取两个目录来源：CCF 官网十个领域的推荐目录页面（会议、期刊，A/B/C 类），以及 aideadlines.org 首页里 ML / CV / NLP / RO 四个领域的会议条目（届次、官网链接、截止时间与时区、会议日期和地点）。`build_catalog` 用会议简称与全称匹配 CCF 条目（先全称后简称，因为 `CL` 这类简称在不同领域重复），期刊列表来自 `catalog.py` 的人工维护清单，链接均为出版方官网。

`official.py` 只为已关注的条目读取官网：

- **结构化 Dates 页面**：NeurIPS、ICML、ICLR、CVPR、ICCV、ECCV 使用同一套会议系统，`/Conferences/<year>/Dates` 每行带倒计时脚本里的精确 UTC 时间。`parse_cc_dates` 只保留标题含 Paper / Submission 的分组，跳过 Workshop、Tutorial、Sponsor 等分组。
- **其他官网**：抓取官网首页，按链接文字与路径挑出最多 5 个同站页面（Important Dates、Call for Papers、Author Guidelines…），把正文与候选链接交给 OpenAI 兼容模型抽取日期、会议日期、投稿须知要点、模板与投稿入口。模型只能返回候选链接的序号，不能自行编造 URL。
- **期刊**：抓取 `catalog.py` 中 `fetch` 列出的页面（投稿须知、特刊列表）。ScienceDirect、IEEE Xplore 和 IEEE RAS 会拦截脚本请求，这些期刊只展示官方链接。

模型不可用时，模板、投稿入口和官方页面按链接文字与域名做规则匹配，日期退回 aideadlines 的截止时间。

## 时间

所有时间在入库前换算为北京时间（`Asia/Shanghai`），保存为带 `+08:00` 的 ISO 字符串。`timeutil.zone` 支持 AoE（UTC-12）、`UTC±N` / `GMT±N`、常见缩写（PST、PDT、CET、CEST、JST…）和 IANA 名称；`CST` 这类有歧义的缩写不做猜测，该行按只有日期的全天事项保存。官网原文保存在 `original` 字段，页面与日历备注同时展示。

只给日期、没有时刻的事项（如录用通知）保存为全天日期，不做时区换算。

## 合并与校对

每届的日期以官网为准。官网没有给出的主轨道类别（摘要、论文、补充材料、Rebuttal、通知、终稿）用 aideadlines 的记录补齐，并标注来源；两者都有且时刻不一致时，在官网记录上附加 `check` 提示。会议日期优先取 aideadlines 的日期文本，其次取模型或 Dates 页面的结果。

结构化 Dates 页面的站点会先于聚合站公布下一届，因此同步时会探测下一年的 Dates 页面，存在且有截止信息时加入为新的一届。

## 关注与同步

`venues.tracked` 只在条目首次入库时按「CCF-A 默认关注」设置，之后刷新目录不会覆盖用户的选择。关注一个尚未抓取过的条目会立即为它启动一次抓取。

同步任务在后台线程中运行，进度保存在 `kv` 表的 `sync:job`，页面每 1.5 秒轮询一次。服务启动时，如果目录为空，会立即同步一次；此后每天在设置的整点（北京时间）自动同步。服务重启时，上次未结束的任务标记为 `interrupted`。

## 补充官网页面

官网拦截脚本或需要登录时，可以为条目添加补充页面：只给链接时由后端重新抓取；粘贴正文时直接作为页面文本交给模型解析。补充页面保存在 `kv` 的 `extra:<id>`，每次同步都会带上，只用于该会议最新的一届。

## 日历

`calendar_sync.events` 把已关注条目的未来主轨道事项转为日历事件：截止类事项为截止前 1 小时到截止时刻、提前 1 天提醒；会议与只有日期的事项为全天事件。

- `.ics` 导出：`DTSTART`/`DTEND` 使用 UTC，全天事件的结束日期按 RFC 5545 取次日；`UID` 为稳定的 `<id>-<year>-<key>@paper-deadlines`。
- 快捷指令：每个事件写成 JSON 文件，调用 `shortcuts run "Paper Deadlines - Add Event"`。后端在 `calendar` 表记录每个事件上次成功写入的标题与时间，时间没变化就跳过，时间变化时把旧值放进 `previous` 交给快捷指令更新。输入输出约定见 [calendar-shortcut.md](calendar-shortcut.md)。

## 前端

`static/` 是原生 HTML/CSS/JS，无构建步骤。所有插值经过 `esc()`，外链经过 `safeUrl()`。筛选条件（领域、CCF 等级、是否显示已截止）保存在 `localStorage`。倒计时每秒按北京时间的截止时刻重算。

## 本地边界

服务只监听 `127.0.0.1`，中间件拒绝非 localhost 的 Host 和跨站来源的写请求。模型密钥保存在 `data/secrets.json`（权限 600），接口只返回「是否已保存」。
