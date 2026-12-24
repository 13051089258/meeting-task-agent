"""ReAct 控制器：模型负责推理与选择动作，程序负责执行工具与约束校验。"""
from __future__ import annotations

import json
import re

from agents.meeting.task_planner import evaluate_changes
from inherit.llm.client import LLMClient, LLMUnavailable
from inherit.prompt.manager import PromptManager
from inherit.utils.logger import TraceLogger
from tools.task_store import TaskStore


TOOL_SCHEMAS = {
    "query_tasks": "读取任务表，获取编号、负责人、期限与依赖关系。参数：{}",
    "check_schedule": "检查变更请求与依赖约束，计算可行日期。参数：{}（使用已抽取的意图）",
    "ask_user": "信息不足或存在歧义时向用户追问，暂不写入。参数：{\"question\": str}",
    "propose_change": "向用户展示变更提案并等待确认，暂不写入。参数：{}",
    "finish": "任务结束并汇报结果。参数：{\"summary\": str}",
}


def _parse_decision(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("未返回 JSON 决策")
    return json.loads(text[start:end + 1])


def decide(llm: LLMClient, prompts: PromptManager, request: str, intent: dict,
           allowed: list[str], history: list[dict], trace: TraceLogger) -> dict:
    """由模型生成 Thought + Action；非法工具或解析失败时回退到推荐动作。"""
    recommended = allowed[0]
    try:
        prompt = prompts.render(
            "prompts/agents/meeting/react.j2",
            request=request,
            intent=json.dumps(intent, ensure_ascii=False),
            allowed=", ".join(allowed),
            schemas="\n".join(f"- {k}: {TOOL_SCHEMAS[k]}" for k in allowed),
            history=json.dumps(history, ensure_ascii=False, indent=2),
        )
        raw = llm.chat([{"role": "user", "content": prompt}], max_tokens=400)
        decision = _parse_decision(raw)
        if decision.get("tool") in allowed:
            trace.log("ReAct决策", mode="llm", thought=decision.get("thought", ""),
                      tool=decision["tool"], args=decision.get("args", {}))
            return decision
        trace.log("ReAct决策", mode="guardrail", reason="模型选择了不允许的工具",
                  chosen=decision.get("tool"), fallback=recommended)
    except (LLMUnavailable, ValueError, json.JSONDecodeError) as exc:
        trace.log("ReAct决策", mode="offline_fallback", reason=str(exc), fallback=recommended)
    return {"thought": "按当前状态选择确定性工具", "tool": recommended, "args": {}}


def run_react(store: TaskStore, request: str, intent: dict, llm: LLMClient,
              prompts: PromptManager, memory, trace: TraceLogger) -> dict:
    """执行 Thought -> Action -> Observation 循环，直到需要追问、确认或结束。"""
    history: list[dict] = []
    targets = intent.get("targets", [])
    for _ in range(6):
        if not history:
            allowed = ["query_tasks"]
        else:
            last = history[-1]
            obs_last = last["observation"]
            if last["tool"] == "query_tasks":
                allowed = ["check_schedule", "ask_user"]
            elif last["tool"] == "check_schedule":
                if obs_last.get("status") == "need_info":
                    allowed = ["ask_user"]
                elif obs_last.get("status") == "no_change":
                    allowed = ["finish"]
                else:
                    allowed = ["propose_change", "ask_user", "finish"]
            else:
                allowed = ["finish"]

        step = decide(llm, prompts, request, intent, allowed, history, trace)
        tool = step["tool"]
        args = step.get("args", {}) or {}
        memory.remember("react_step", tool=tool, thought=step.get("thought", ""))

        if tool == "query_tasks":
            rows = [t.to_dict() for t in store.tasks()]
            obs = {"tasks": rows, "count": len(rows)}
        elif tool == "check_schedule":
            plan = evaluate_changes(store, targets)
            obs = plan
            if plan["status"] == "need_info":
                allowed = ["ask_user"]
        elif tool == "ask_user":
            obs = {"questions": (history[-1]["observation"].get("questions")
                                 if history and history[-1]["tool"] == "check_schedule"
                                 else [args.get("question", "请补充要修改的任务编号与新的截止日期。")])}
        elif tool == "propose_change":
            plan = next((h["observation"] for h in history if h["tool"] == "check_schedule"), {})
            memory.pending_proposal = plan
            obs = {"updates": plan.get("updates", {}), "conflicts": plan.get("conflicts", []),
                   "message": "等待用户确认，当前任务表尚未修改"}
        else:
            obs = {"summary": args.get("summary", "流程结束")}

        trace.log("ReAct观察", tool=tool, observation=obs)
        history.append({"tool": tool, "thought": step.get("thought", ""), "observation": obs})

        if tool == "ask_user":
            return {"status": "need_info", "questions": obs["questions"], "history": history}
        if tool == "propose_change":
            return {"status": "pending_confirmation", "proposal": memory.pending_proposal,
                    "history": history}
        if tool == "finish":
            return {"status": "done", "summary": obs["summary"], "history": history}
    return {"status": "error", "message": "ReAct 超出最大步数", "history": history}
