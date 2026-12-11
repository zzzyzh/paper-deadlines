"""Build and sign the 'Paper Deadlines - Add Event' macOS shortcut."""

import base64
import plistlib
import subprocess
import tempfile
import uuid
from pathlib import Path

SHORTCUT_NAME = "Paper Deadlines - Add Event"
PAPER_DEADLINES_COLOR = -12365313  # Coral red (#FF4351), distinct from Daily Research blue.

# Self-contained runner executed by Shortcuts with event.json piped to stdin.
RUNNER_SOURCE = r'''import json, os, subprocess, sys, tempfile
from datetime import datetime, timezone, timedelta

BJ = timezone(timedelta(hours=8))

def parse_ms(text, all_day, is_end):
    if all_day:
        dt = datetime.strptime(text, "%Y-%m-%d").replace(tzinfo=BJ)
        if is_end:
            dt = dt.replace(hour=23, minute=59, second=59)
    else:
        dt = datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=BJ)
    return int(dt.timestamp() * 1000)

def main():
    raw = sys.stdin.read().strip()
    if not raw:
        print("invalid")
        return
    try:
        data = json.loads(raw)
    except Exception:
        print("invalid")
        return
    if not isinstance(data, dict):
        print("invalid")
        return
    title = str(data.get("title") or "").strip()
    start = str(data.get("start") or "").strip()
    end = str(data.get("end") or "").strip()
    if not (title and start and end):
        print("invalid")
        return

    all_day = bool(data.get("all_day"))
    try:
        start_ms = parse_ms(start, all_day, False)
        end_ms = parse_ms(end, all_day, True)
    except Exception:
        print("invalid")
        return

    payload = {
        "calendar": str(data.get("calendar") or "投稿"),
        "key": str(data.get("key") or "").strip(),
        "title": title,
        "startMs": start_ms,
        "endMs": end_ms,
        "startDay": start[:10],
        "endDay": end[:10],
        "allDay": all_day,
        "notes": str(data.get("notes") or ""),
        "url": str(data.get("url") or ""),
        "alertMinutes": data.get("alert_minutes"),
    }

    jxa = r"""
(function() {
ObjC.import("Foundation");
const payloadPath = $.NSProcessInfo.processInfo.environment.objectForKey("PD_PAYLOAD").js;
const raw = $.NSString.stringWithContentsOfFileEncodingError(payloadPath, $.NSUTF8StringEncoding, null).js;
const data = JSON.parse(raw);

const cal = Application("Calendar");
const matches = cal.calendars().filter(c => c.name() === data.calendar && c.writable());
if (!matches.length) {
  return "calendar-missing";
}
// Prefer the calendar that already has events (iCloud) over an empty local calendar.
const targetCal = matches.find(c => c.events.length > 0) || matches[matches.length - 1];

function bjDay(d) {
  return new Date(d.getTime() + 8 * 3600 * 1000).toISOString().slice(0, 10);
}

const tag = data.key ? ("paper-deadlines:" + data.key) : "";
let existing = null;
if (tag) {
  const descs = targetCal.events.description();
  for (let i = 0; i < descs.length; i++) {
    if ((descs[i] || "").includes(tag)) {
      existing = targetCal.events[i];
      break;
    }
  }
}

if (existing) {
  const sameSummary = existing.summary() === data.title;
  const sameAllDay = Boolean(existing.alldayEvent()) === Boolean(data.allDay);
  const sameUrl = (existing.url() || "") === (data.url || "");
  let sameTime = false;
  if (data.allDay) {
    sameTime = bjDay(existing.startDate()) === data.startDay && bjDay(existing.endDate()) === data.endDay;
  } else {
    sameTime = Math.abs(existing.startDate().getTime() - data.startMs) < 60000
            && Math.abs(existing.endDate().getTime() - data.endMs) < 60000;
  }
  if (sameSummary && sameAllDay && sameUrl && sameTime) {
    return "existing";
  }
  existing.summary = data.title;
  existing.alldayEvent = Boolean(data.allDay);
  if (data.startMs >= existing.endDate().getTime()) {
    existing.endDate = new Date(data.endMs);
    existing.startDate = new Date(data.startMs);
  } else {
    existing.startDate = new Date(data.startMs);
    existing.endDate = new Date(data.endMs);
  }
  existing.description = data.notes;
  if (data.url) existing.url = data.url;
  return "updated";
}

const props = {
  summary: data.title,
  startDate: new Date(data.startMs),
  endDate: new Date(data.endMs),
  alldayEvent: Boolean(data.allDay),
  description: data.notes,
};
if (data.url) props.url = data.url;
const ev = cal.Event(props);
targetCal.events.push(ev);

if (data.alertMinutes && Number(data.alertMinutes) > 0) {
  const allEvs = targetCal.events();
  let created = null;
  if (tag) {
    const descs = targetCal.events.description();
    for (let i = descs.length - 1; i >= 0; i--) {
      if ((descs[i] || "").includes(tag)) {
        created = allEvs[i];
        break;
      }
    }
  }
  if (!created && allEvs.length) created = allEvs[allEvs.length - 1];
  if (created) {
    created.displayAlarms.push(cal.DisplayAlarm({triggerInterval: -Math.abs(Number(data.alertMinutes))}));
  }
}
return "created";
})();
"""

    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
        json.dump(payload, tf, ensure_ascii=False)
        tf_path = tf.name
    try:
        env = {**os.environ, "PD_PAYLOAD": tf_path}
        res = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", "-e", jxa],
                             capture_output=True, text=True, env=env, timeout=90)
        out = (res.stdout or res.stderr or "").strip().splitlines()
        code = out[-1].strip() if out else ""
        if code in ("created", "updated", "existing", "calendar-missing", "invalid"):
            print(code)
        else:
            print("invalid")
    finally:
        try:
            os.unlink(tf_path)
        except OSError:
            pass

main()
'''


def token(value):
    return {"Value": value, "WFSerializationType": "WFTextTokenAttachment"}


def text_value(value):
    if isinstance(value, str):
        return {"Value": {"string": value}, "WFSerializationType": "WFTextTokenString"}
    return {
        "Value": {"string": "\ufffc", "attachmentsByRange": {"{0, 1}": value["Value"]}},
        "WFSerializationType": "WFTextTokenString",
    }


def build_shortcut():
    actions = []

    def identifier(label):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"paper-deadlines/calendar-shortcut/{len(actions)}/{label}")).upper()

    def action(name, output_name=None, **parameters):
        if output_name:
            parameters["UUID"] = identifier(name)
        actions.append({
            "WFWorkflowActionIdentifier": "is.workflow.actions." + name,
            "WFWorkflowActionParameters": parameters,
        })
        if output_name:
            return token({"Type": "ActionOutput", "OutputUUID": parameters["UUID"], "OutputName": output_name})
        return None

    encoded = base64.b64encode(RUNNER_SOURCE.encode("utf-8")).decode("ascii")
    script = f"exec /usr/bin/python3 -c \"import base64;exec(base64.b64decode('{encoded}'))\""

    json_text = action("detect.text", "Text", WFInput=token({"Type": "ExtensionInput"}))
    shell_out = action(
        "runshellscript",
        "Shell Script Result",
        Shell="/bin/zsh",
        InputMode="to stdin",
        Input=json_text,
        Script=script,
    )
    action("output", WFOutput=text_value(shell_out), WFNoOutputSurfaceBehavior="Do Nothing")

    return {
        "WFWorkflowName": SHORTCUT_NAME,
        "WFWorkflowClientVersion": "4018.0.4",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": PAPER_DEADLINES_COLOR, "WFWorkflowIconGlyphNumber": 59771},
        "WFWorkflowTypes": [],
        "WFWorkflowHasShortcutInputVariables": True,
        "WFWorkflowInputContentItemClasses": ["WFStringContentItem", "WFGenericFileContentItem"],
        "WFWorkflowOutputContentItemClasses": ["WFStringContentItem"],
        "WFWorkflowActions": actions,
    }


def write_signed_shortcut(output: Path, unsigned: bool = False, workflow: dict = None) -> Path:
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    workflow = workflow or build_shortcut()
    name = workflow.get("WFWorkflowName", SHORTCUT_NAME)
    if unsigned:
        output.write_bytes(plistlib.dumps(workflow, sort_keys=False))
        return output
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder) / f"{name}.shortcut"
        raw.write_bytes(plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY, sort_keys=False))
        subprocess.run(
            ["/usr/bin/shortcuts", "sign", "--mode", "anyone", "--input", str(raw), "--output", str(output)],
            check=True,
        )
    return output


OPEN_PAGE_NAME = "Paper Deadlines - Open Page"


def build_open_page_shortcut(root: Path = None) -> dict:
    import shlex
    repo = (root or Path(__file__).resolve().parent.parent).resolve()
    launcher = repo / "scripts" / "launch.py"
    script = f"exec /usr/bin/python3 {shlex.quote(str(launcher))} --page-only"
    return {
        "WFWorkflowName": OPEN_PAGE_NAME,
        "WFWorkflowClientVersion": "4018.0.4",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
        "WFWorkflowIcon": {"WFWorkflowIconStartColor": PAPER_DEADLINES_COLOR, "WFWorkflowIconGlyphNumber": 59590},
        "WFWorkflowTypes": [],
        "WFWorkflowInputContentItemClasses": [],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowActions": [{
            "WFWorkflowActionIdentifier": "is.workflow.actions.runshellscript",
            "WFWorkflowActionParameters": {"Shell": "/bin/zsh", "Script": script},
        }],
    }


def write_open_page_shortcut(output: Path, root: Path = None, unsigned: bool = False) -> Path:
    return write_signed_shortcut(output, unsigned=unsigned, workflow=build_open_page_shortcut(root))
