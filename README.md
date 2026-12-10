<div align="center">

# Paper Deadlines

**按 CCF 目录追踪顶会顶刊投稿日期，统一换算为北京时间**

CCF 官方目录 · 会议与期刊官网 · 自定义扩充与投稿偏好 · macOS 日历

[快速开始](#快速开始) · [数据从哪里来](#数据从哪里来) · [日历导入](#日历导入) · [项目结构](#项目结构) · [开发与测试](#开发与测试)

</div>

---

Paper Deadlines 是一个本地运行的投稿日历。它结合 [CCF 官网目录](https://www.ccf.org.cn/Academic_Evaluation/By_category/) 与各顶会顶刊官网，按领域与等级追踪投稿日期，并支持自定义扩充会议/期刊、记录星标偏好与个人投稿历程。你只需在目录里打开想关注的条目，它就会去对应官网读取 important dates、投稿须知、论文模板和投稿入口，换算成北京时间，并可一键写入系统日历的「投稿」分组（附带官网链接）。

## 功能

- **CCF 等级**：会议和期刊的 A / B / C 等级、所属领域都取自 ccf.org.cn 官方目录；不在目录中的（如 ICLR、CoRL、RSS）标为「未收录」。
- **按需关注**：默认只关注 CCF-A 条目；在「会议与期刊目录」中逐个开关。只有关注的条目才会抓取官网、显示倒计时、进入日历。
- **官网日期**：NeurIPS、ICML、ICLR、CVPR、ICCV、ECCV 的官网 Dates 页面按结构解析，使用页面倒计时里的精确 UTC 时刻；其余官网由 OpenAI 兼容模型从页面正文抽取。
- **北京时间**：AoE、UTC±N、PST/PDT、CET/CEST 等时区统一换算为北京时间，官网原文同时保留。
- **投稿须知与模板**：从 Call for Papers、Author Guidelines 等页面整理页数限制、匿名要求、补充材料、一稿多投、LLM 使用规定等要点，并列出模板、Author Kit 与投稿系统链接。
- **交叉校对**：官网缺失的截止日期用候选目录补齐并标注来源；两者不一致时在页面上提示。
- **会议扩充与偏好记录**：支持手动扩充自定义会议/期刊，记录星标重点、默认筛选偏好与每篇论文的投稿历程（计划投稿/已投稿/已录用/被拒）。
- **补充官网页面**：官网拦截脚本或需要登录时，可以为条目补充页面链接，或在浏览器登录后复制正文粘贴进来。
- **日历导入**：下载 `.ics` 导入「投稿」日历，或通过自带生成脚本的 macOS 快捷指令一键写入「投稿」分组（附带会议/期刊官网链接，见 [docs/calendar-shortcut.md](docs/calendar-shortcut.md)）。
- **每日自动同步**：服务运行期间，每天在设定的整点（北京时间）刷新目录并重新抓取已关注的官网。
- **本地数据**：SQLite 存储；无前端构建步骤；只监听 `127.0.0.1`。

## 数据从哪里来

| 内容 | 来源 | 说明 |
| --- | --- | --- |
| CCF 等级与领域 | ccf.org.cn 十个领域的推荐目录页面 | 先按全称、再按简称匹配；`ACM SIGGRAPH` 对应目录中的 `SIGGRAPH` |
| 候选会议、届次与官网链接 | 公开会议目录与自定义扩充 | 同时给出参考截止时间与时区，作为官网缺失时的补充 |
| 候选期刊与官方链接 | `paper_deadlines/catalog.py` | 18 个期刊，链接均为出版方页面 |
| important dates、投稿须知、模板、投稿入口 | 会议与期刊官网 | 只抓取已关注的条目 |

ScienceDirect（Elsevier）、IEEE Xplore 与 IEEE RAS 的页面会拒绝脚本请求，相关期刊默认只展示官方链接；需要投稿须知时，可在详情里粘贴登录后看到的页面正文。

## 快速开始

### 环境

- macOS 或 Linux，Python **3.9+**。
- 可访问 ccf.org.cn 与各会议/期刊官网的网络。
- 可选：OpenAI 兼容的模型接口，用于解析非结构化官网；默认地址是本机 cli2api 网关 `http://127.0.0.1:8003/v1`。

### 一键启动（推荐）

双击项目根目录的 **`start.command`**，或在项目目录执行：

```bash
./start.command
```

脚本会创建虚拟环境并安装依赖、按设置尝试启动 cli2api 模型网关、启动本地服务，然后打开 **[http://localhost:8788](http://localhost:8788)**。服务已在运行时直接复用。首次启动会自动同步一次目录与 CCF-A 条目的官网，模型解析每届会议约需 1～3 分钟，进度显示在页面顶部。

### 手动安装与启动

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m paper_deadlines serve
```

### 命令行

```bash
.venv/bin/python -m paper_deadlines sync                 # 刷新目录并抓取所有已关注条目
.venv/bin/python -m paper_deadlines sync --venue cvpr    # 只抓取 CVPR（可重复）
.venv/bin/python -m paper_deadlines sync --no-catalog    # 跳过目录刷新
.venv/bin/python -m paper_deadlines ics > deadlines.ics  # 导出关注列表的未来日期
```

## 页面

| 页面 | 内容 |
| --- | --- |
| 会议截止 | 已关注会议按下一个截止时间排序，显示北京时间、实时倒计时、会期与地点；可按领域、CCF 等级筛选 |
| 期刊投稿 | 已关注期刊的主页、投稿须知、模板、投稿系统、特刊征稿与要点 |
| 日历导入 | 勾选未来事件后下载 `.ics`，或通过快捷指令写入「投稿」日历 |
| 会议与期刊目录 | 全部候选条目与 CCF 等级，开关「关注」 |
| 设置 | 每日同步时间、模型接口 |

点击会议或期刊名称可打开详情：每届的 important dates（北京时间、官网原文、来源）、投稿须知、论文模板、投稿入口、读取过的官方页面和抓取问题，以及「补充官网页面」。

## 时间换算

所有时间在入库时换算为北京时间（`Asia/Shanghai`）：

| 官网写法 | 北京时间 |
| --- | --- |
| `Nov 16 '26 (Anywhere on Earth)` / `23:59 AoE` | 2026-11-17 19:59 |
| `23:59 UTC-8` / `PST` | 次日 15:59 |
| `10:00 PM UTC` | 次日 06:00 |
| 只有日期（如录用通知） | 保存为当天的全天事项，不做换算 |

`CST` 等有歧义的缩写不做猜测，按只有日期处理。详情页同时显示官网原文，便于核对。

## 日历导入

截止类事项生成「截止前 1 小时到截止时刻」的事件并提前 1 天提醒；会议日期和只有日期的事项生成全天事件。事件标题形如 `CVPR 2027 · 论文截止`，备注包含北京时间、官网原文、来源、官网链接和一行 `paper-deadlines:<key>` 标识。

- **`.ics` 文件**：在「日历导入」勾选事件后点「下载所选 .ics」，或在会议卡片上点「.ics」。用系统「日历」打开文件，在导入对话框中选择「投稿」日历。
- **macOS 快捷指令**：网页支持一键安装并调用 `shortcuts run "Paper Deadlines - Add Event"`，每个事件以 JSON 文件传入，写入「投稿」日历并附带会议/期刊官网链接；已写入且时间没变的事件会跳过，延期后会把旧值交给快捷指令更新。说明见 [docs/calendar-shortcut.md](docs/calendar-shortcut.md)。

请先在「日历」应用中创建名为「投稿」的日历。

## 模型接口

结构化 Dates 页面不需要模型。其他官网、投稿须知和期刊特刊由 OpenAI 兼容的 Chat Completions 接口解析：模型只读取抓到的页面正文，只能从候选链接中按序号选择模板和投稿入口，不能自行生成 URL。

默认配置对接本机 [cli2api](../cli2api)：

```text
Base URL: http://127.0.0.1:8003/v1
Model:    gpt-6.2-sol-high
```

`start.command` 会在网关未运行时调用 `scripts/start-cli2api.sh` 启动它（cli2api 仓库默认在 `../cli2api`，可用 `CLI2API_REPO` 指定）。也可以在「设置」中改为其他 OpenAI 兼容接口并保存 API Key；密钥保存在 `data/secrets.json`（权限 600），也可通过环境变量 `PAPER_DEADLINES_API_KEY` 提供。模型不可用时，日期退回候选目录记录，模板和投稿入口按链接规则匹配。

## 配置

| 设置 | 默认值 | 说明 |
| --- | --- | --- |
| `auto_sync` | `true` | 每天自动同步 |
| `sync_hour` | `8` | 自动同步的整点（北京时间） |
| `llm_enabled` | `true` | 是否用模型解析非结构化页面 |
| `llm_base_url` | `http://127.0.0.1:8003/v1` | OpenAI 兼容接口 |
| `llm_model` | `gpt-6.2-sol-high` | 模型名称 |

环境变量：`PAPER_DEADLINES_DATA` 指定数据目录（默认 `data/`）；`PAPER_DEADLINES_DISABLE_SCHEDULER=1` 关闭启动同步与每日同步。

## 项目结构

```text
paper-deadlines/
├── paper_deadlines/
│   ├── __main__.py          # serve / sync / ics 命令行
│   ├── app.py               # FastAPI 路由、本地访问限制、设置
│   ├── calendar_routes.py   # 日历状态、事件、.ics 与导入任务接口
│   ├── calendar_sync.py     # 日历事件、.ics 生成、快捷指令调用
│   ├── catalog.py           # 期刊清单与官方链接
│   ├── config.py            # 类型化配置、数据目录、北京时间
│   ├── llm.py               # OpenAI 兼容接口
│   ├── milestones.py        # 事项分类、中文名称、合并与校对
│   ├── official.py          # 官网 Dates 页面解析、页面发现、模型抽取
│   ├── service.py           # 目录刷新、逐条抓取、同步任务、每日调度
│   ├── shortcut_builder.py  # 生成并签名 macOS 快捷指令
│   ├── sources.py           # CCF 目录与候选会议解析
│   ├── store.py             # SQLite
│   ├── timeutil.py          # 时区解析与北京时间换算
│   └── static/
│       ├── index.html       # 页面骨架
│       ├── style.css        # 响应式布局
│       └── app.js           # 倒计时、筛选、目录、详情、日历与设置
├── scripts/
│   ├── launch.py            # 一键启动、依赖检查、就绪检查
│   └── start-cli2api.sh     # 启动或复用本机模型网关
├── tests/                   # 解析、时区、合并、日历、接口测试（离线）
├── docs/
│   ├── architecture.md      # 实现说明
│   ├── calendar-shortcut.md # 日历快捷指令的待办与接口约定
│   └── verification.md      # 本机验证记录
├── .github/workflows/ci.yml # 自动运行测试
├── requirements.txt
├── pyproject.toml
├── start.command            # macOS 一键启动
├── NOTICE                   # 数据来源与参考说明
├── LICENSE                  # MIT
└── data/                    # 本机数据，已被 Git 忽略
    ├── settings.json
    ├── secrets.json         # 仅在保存模型密钥后生成
    ├── deadlines.sqlite
    ├── server.log / launcher.log
    └── cli2api/             # 可选模型网关部署记录
```

```mermaid
flowchart LR
  CCF[ccf.org.cn 目录] --> Catalog[候选目录 + CCF 等级]
  SRC[公开会议目录 / 自定义扩充] --> Catalog
  Journals[catalog.py 期刊] --> Catalog
  Catalog -->|关注| Crawl[官网抓取]
  Crawl --> Dates[Dates 页面结构化解析]
  Crawl --> Model[模型抽取日期 / 须知 / 模板]
  Manual[补充页面或粘贴正文] --> Model
  Dates --> Merge[北京时间 + 交叉校对]
  Model --> Merge
  Merge --> Web[本地网页 · 倒计时]
  Merge --> ICS[.ics]
  Merge --> Shortcut[快捷指令 → 「投稿」日历]
```

更多实现说明见 [docs/architecture.md](docs/architecture.md)。

## 开发与测试

```bash
.venv/bin/python -m pip install 'pytest>=8,<9'
.venv/bin/python -m pytest -q
node --check paper_deadlines/static/app.js
```

测试使用独立临时数据目录，不访问网络、不调用模型、不调用系统快捷指令。覆盖 CCF 目录与 aideadlines 解析、CCF 匹配、时区换算、Dates 页面解析、页面发现与链接规则、模型结果转换、官网与 aideadlines 合并、日历事件与 `.ics`、快捷指令输入输出、任务与接口。

后端修改后重启服务；前端是原生 HTML/CSS/JS，刷新页面即可。接口文档在 [http://127.0.0.1:8788/docs](http://127.0.0.1:8788/docs)。

## 数据与运行边界

- 只抓取已关注条目的官网，每次同步每届会议最多读取 6 个页面；请求带普通浏览器标识，不绕过登录或访问限制。
- 日期以官网为准；模型抽取的结果和补充来源都在页面上标注，投稿前请以官网原文为准再核对一次。
- CCF 等级随官网目录更新；目录页面结构变化时同步会报错并沿用上次的结果。

## 常见问题

**某个会议没有日期？** 官网可能还没公布本届日期（例如 ICCV 2027 尚未发布论文截止时间），或者官网结构无法解析。可在详情中补充官网的 Dates / Call for Papers 页面，或粘贴页面正文后重新抓取。

**页面提示「模型网关不可用」？** 只有结构化 Dates 页面会被解析，其余会议退回候选目录的截止时间。检查「设置」中的模型地址，或运行 `sh scripts/start-cli2api.sh`。

**想关注 CCF-B 或未收录的会议？** 在「会议与期刊目录」中打开开关，会立即抓取该会议官网。

## License

[MIT](LICENSE)。数据来源与参考说明见 [NOTICE](NOTICE)。
