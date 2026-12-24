"""感知与信息抽取：由大模型从自然语言中提取结构化意图，缺失时由规则兜底。"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from inherit.llm.client import LLMClient, LLMUnavailable
from inherit.prompt.manager import PromptManager
from inherit.utils.logger import TraceLogger


WEEKDAY_MAP = {"周一": 0, "周二": 1, "周三": 2, "周四": 3, "周五": 4, "周六": 5, "周日": 6}


def _extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("模型未返回 JSON 对象")
    return json.loads(text[start:end + 1])


def parse_reschedule_request(text: str, reference_date: str, llm: LLMClient,
                             prompts: PromptManager, trace: TraceLogger) -> dict:
    """抽取改期意图：targets=[{target, new_due}]。"""
    try:
        prompt = prompts.render(
            "prompts/agents/meeting/extract.j2",
            reference_date=reference_date,
            user_input=text,
        )
        raw = llm.chat([{"role": "user", "content": prompt}], max_tokens=400)
        data = _extract_json(raw)
        targets = data.get("targets", [])
        if not isinstance(targets, list) or not targets:
            raise ValueError("targets 为空")
        trace.log("抽取意图", mode="llm", model=llm.model, intent=data)
        return {"mode": "llm", "intent": data}
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        trace.log("抽取意图", mode="offline_fallback", reason=str(exc))
        return {"mode": "offline_fallback", "intent": _fallback_parse(text, reference_date)}


def _fallback_parse(text: str, reference_date: str) -> dict:
    """离线确定性兜底：仅处理本项目演示的相对日期与任务编号。"""
    base = date.fromisoformat(reference_date)
    due = base
    m = re.search(r"(本周|下个?|下)?(周[一二三四五六日])", text)
    if m:
        prefix, wd = m.group(1), m.group(2)
        delta = WEEKDAY_MAP[wd] - base.weekday()
        if prefix and prefix.startswith("下"):
            delta += 7
        elif delta < 0:
            delta += 7
        due = base + timedelta(days=delta)
    targets: list[dict] = []
    for tid in re.findall(r"\bA\d{2}\b", text, flags=re.I):
        targets.append({"target": tid.upper(), "new_due": due.isoformat()})
    if not targets:
        for kw in ("初稿", "审校"):
            if kw in text:
                targets.append({"target": kw, "new_due": due.isoformat()})
    return {"intent": "reschedule", "targets": targets}


def extract_meeting_tasks(meeting_text: str, reference_date: str, llm: LLMClient,
                          prompts: PromptManager, trace: TraceLogger) -> dict:
    """从会议纪要中抽取任务（负责人、任务、期限、依赖）。"""
    try:
        prompt = prompts.render(
            "prompts/agents/meeting/extract_meeting.j2",
            reference_date=reference_date,
            meeting_text=meeting_text,
        )
        raw = llm.chat([{"role": "user", "content": prompt}], max_tokens=700)
        data = _extract_json(raw)
        trace.log("抽取会议任务", mode="llm", model=llm.model, tasks=data.get("tasks", []))
        return {"mode": "llm", "tasks": data.get("tasks", [])}
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        trace.log("抽取会议任务", mode="offline_fallback", reason=str(exc))
        return {"mode": "offline_fallback", "tasks": []}
