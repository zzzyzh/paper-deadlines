# 「Paper Deadlines - Add Event」快捷指令

网页的「日历导入」通过 macOS 自带的 `shortcuts` 命令调用这条快捷指令，把事件写入名为「投稿」的日历，并写入会议/期刊官网链接（`url`）。生成脚本位于 `scripts/build_calendar_shortcut.py`（核心逻辑在 `paper_deadlines/shortcut_builder.py`），安装后网页会自动识别（`/api/calendar/status` 的 `installed` 变为 `true`）。

也可以在网页「日历导入」页点击「安装写入快捷指令」与「安装打开网页指令」，并点击「移入 Research 分组」归入系统的 `Research` 分组；或命令行生成：

```bash
.venv/bin/python scripts/build_calendar_shortcut.py /tmp/Paper-Deadlines-Add-Event.shortcut
.venv/bin/python scripts/build_page_shortcut.py /tmp/Paper-Deadlines-Open-Page.shortcut
open /tmp/Paper-Deadlines-Add-Event.shortcut /tmp/Paper-Deadlines-Open-Page.shortcut
```

如果系统提示允许在快捷指令中运行脚本，请在「快捷指令」→「设置」→「高级」中勾选「允许运行脚本」。

## 调用方式

```bash
/usr/bin/shortcuts run "Paper Deadlines - Add Event" \
  --input-path /tmp/.../event.json \
  --output-path /tmp/.../result.txt \
  --output-type public.plain-text
```

- 每次只写入一个事件。事件数据以 JSON 文件传入，不经过 shell 或脚本拼接。
- 超时 120 秒，超时的事件在网页上记为「待核对」。
- 退出码为 0，且 `result.txt` 的内容（去掉首尾空白）是下表中的一个值，才算有效结果。

## 输入：event.json

```json
{
  "version": 1,
  "calendar": "投稿",
  "timezone": "Asia/Shanghai",
  "key": "cvpr:2027:submission-deadline",
  "title": "CVPR 2027 · 论文截止",
  "start": "2026-11-17 18:59",
  "end": "2026-11-17 19:59",
  "all_day": false,
  "notes": "北京时间 2026-11-17 19:59 截止\n原始时间：Nov 16 '26 (Anywhere on Earth)\n来源：官网\nhttps://cvpr.thecvf.com/Conferences/2027\npaper-deadlines:cvpr:2027:submission-deadline",
  "url": "https://cvpr.thecvf.com/Conferences/2027",
  "alert_minutes": 1440,
  "previous": null
}
```

| 字段 | 说明 |
| --- | --- |
| `calendar` | 目标日历名称，固定为「投稿」 |
| `start` / `end` | 北京时间。限时事件为 `yyyy-MM-dd HH:mm`（截止事件为截止前 1 小时到截止时刻）；全天事件为 `yyyy-MM-dd`，`end` 是最后一天（含当天） |
| `all_day` | `true` 时按全天事件创建（会议日期、只给出日期的通知等） |
| `notes` | 最后一行固定为 `paper-deadlines:<key>`，用于在日历里识别本应用创建的事件 |
| `alert_minutes` | 截止类事件为 1440（提前 1 天提醒）；`null` 表示不加提醒 |
| `previous` | 上次成功写入时的 `{title, start, end}`；时间变化（如截止延期）时才非空，其余情况为 `null` |

## 需要实现的逻辑

1. 用「从输入获取词典」读取 JSON；`title`、`start`、`end` 任一为空时输出 `invalid` 并停止。
2. 检查「投稿」日历是否存在；不存在时输出 `calendar-missing` 并停止（不要自动新建，避免建到错误的账户下）。
3. 在「投稿」日历中查找**备注包含** `paper-deadlines:<key>` 的事件（查找范围覆盖 `previous.start` 或 `start` 前后各 1 天）：
   - 找到且开始、结束时间都与本次相同：输出 `existing`。
   - 找到但时间不同（`previous` 非空）：用「编辑日历事件」把这个事件的开始、结束日期、标题和备注改为本次的值，输出 `updated`。不要用「移除事件」，它每次都会弹出确认框，后台调用会卡住。
   - 没找到：继续第 4 步。
4. 「添加新日程」：日历选「投稿」，标题、开始、结束、全天、备注、URL 取自输入；`alert_minutes` 为 1440 时提醒选「1 天前」，为 `null` 时不加提醒。
5. 输出 `created`。
6. 日期文本请以 `Asia/Shanghai` 解析（本机时区为北京时间时，「从输入获取日期」可直接使用；否则需先调整格式或时区）。

## 输出：result.txt

| 值 | 网页显示 | 后端记录 |
| --- | --- | --- |
| `created` | 已添加到「投稿」日历 | 记为已写入 |
| `updated` | 已把日历中的旧时间更新为新时间 | 记为已写入 |
| `existing` | 日历中已有相同事件，未重复添加 | 记为已写入 |
| `calendar-missing` | 没有找到名为「投稿」的日历 | 失败，可重试 |
| `invalid` | 快捷指令认为输入不完整 | 失败 |
| 其他或空 | 快捷指令没有返回约定结果 | 待核对 |

后端记住每个 `key` 上次成功写入的标题和时间；时间没有变化的事件不会再次调用快捷指令。

## 验收

1. 安装后运行 `shortcuts list`，能看到 `Paper Deadlines - Add Event`。
2. 在网页「日历导入」中勾选一个未来截止事件并写入，日历「投稿」中出现该事件，时间为北京时间，并带 1 天前提醒。
3. 再写入一次，结果为「无变化」（后端跳过）；删除本地 `data/deadlines.sqlite` 的 `calendar` 表记录后再写入，结果为 `existing`，不会出现重复事件。
4. 把某个截止时间改掉（例如在详情中补充新的官网页面后重新抓取），再写入，结果为 `updated`，日历中只有新时间的一条。
5. 临时把「投稿」日历改名，写入结果为 `calendar-missing`。
