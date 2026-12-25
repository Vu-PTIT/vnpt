"""Derive bounded, non-sensitive diagnostics from old and new Harbor traces."""
from collections import Counter
import json
import math

MODELS = {"v-swift","v-pro","v-flash"}
TOOLS = {"shell","screen","gui_step","gui_act","gui_zoom","view_image","read_tables","sales_summary","view_pages","scan_pages","web_forms","x11_fill","ocr_read"}
PHASES = {"inspect","execute","review","recover","finish"}


def seconds(value):
    return value if type(value) in (float,int) and math.isfinite(value) and 0 <= value <= 86400 else 0


def summarize(trace):
    if not isinstance(trace,list):
        return {}
    steps = []
    totals = Counter()
    images = set()
    seen = set()
    for item in trace[:100]:
        if not isinstance(item,dict):
            continue
        model = str(item.get("model","")).split("/")[-1]
        returned = str(item.get("response_model") or "").split("/")[-1]
        if returned in MODELS and returned != model:
            totals["mismatch"] += 1
        timing = item.get("timing")
        if isinstance(timing,dict):
            totals["queue_s"] += seconds(timing.get("queue_s"))
            totals["api_s"] += seconds(timing.get("api_s"))
            if timing.get("network_errors"):
                totals["network_errors"] += seconds(timing["network_errors"])
        errors = 0
        tools = item.get("tools")
        for value in tools if isinstance(tools,list) else []:
            if isinstance(value,dict):
                if value.get("blocked"):
                    totals["blocked"] += 1
                if value.get("stagnant"):
                    totals["stagnant"] += 1
                totals["tool_s"] += seconds(value.get("duration_s"))
                errors += value.get("outcome")=="error"
        totals["tool_errors"] += errors
        if item.get("verification") in ("invalid","screen_required","invalid_tool_call"):
            totals["rejected"] += 1
        message = item.get("message")
        calls = message.get("tool_calls") if isinstance(message,dict) else None
        names = []
        for call in calls if isinstance(calls,list) else []:
            fn = call.get("function") if isinstance(call,dict) else None
            if not isinstance(fn,dict):
                continue
            name = str(fn.get("name"))
            names.append(name if name in TOOLS else "other")
            try:
                params = json.loads(fn.get("arguments",""))
            except (TypeError,ValueError):
                continue
            if not isinstance(params,dict):
                continue
            key = (name, json.dumps({k:v for k,v in params.items() if k!="note"},sort_keys=True))
            if key in seen:
                totals["duplicates"] += 1
            seen.add(key)
            if name=="screen" and set(params)-{"capture","note"}:
                totals["screen_args"] += 1
            if name=="view_image" and str(params.get("path")).startswith("/app/files/"):
                key = (str(params["path"]), str(params.get("page",1)))
                totals["rereads"] += int(key in images)
                images.add(key)
        steps.append(dict(model=model if model in MODELS else "other",
                          phase=item["phase"] if str(item.get("phase")) in PHASES else "",
                          actions=names[:5], error=bool(errors), elapsed=round(seconds(item.get("elapsed_s")),1)))
    return dict(steps=steps, totals={k:round(v,2) for k,v in totals.items()})


def flags(trial):
    result = []
    msg = str(trial.get("error_message") or "").lower()
    if trial.get("effects"):
        result.append("effects")
    if trial.get("step_limit") or "hết số bước" in msg:
        result.append("limit")
    if trial.get("time_limit") or "timeout" in str(trial.get("error_type","")).lower() or "timed out" in msg:
        result.append("timeout")
    if trial.get("rate_limits"):
        result.append("rate")
    if trial.get("failed_checks") or trial.get("failed_gates"):
        result.append("checks")
    stats = trial.get("diagnostics",{}).get("totals",{})
    if stats.get("duplicates",0)>=3 or stats.get("blocked") or stats.get("stagnant"):
        result.append("repeat")
    if stats.get("rereads",0)>=2:
        result.append("images")
    if stats.get("screen_args"):
        result.append("screen")
    if stats.get("tool_errors") or stats.get("rejected"):
        result.append("tools")
    if stats.get("mismatch"):
        result.append("model")
    return result
