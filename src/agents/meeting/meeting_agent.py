"""会议任务跟踪智能体：整合感知、ReAct、规划、确认与记忆核验。"""
from __future__ import annotations

from agents.meeting.react_controller import run_react
from agents.meeting.task_extractor import parse_reschedule_request
from config import PROJECT_ROOT
from inherit.llm.client import LLMClient
from inherit.memory.session import SessionMemory
from inherit.prompt.manager import PromptManager
from inherit.utils.logger import TraceLogger
from tools.task_store import TaskStore, WriteFailed


class MeetingTaskAgent:
    def __init__(self, cfg: dict, state_file: str | None = None,
                 trace: TraceLogger | None = None, fail_next_write: bool = False):
        self.cfg = cfg
        self.store = TaskStore(state_file or cfg["state_file"], fail_next_write=fail_next_write)
        self.llm = LLMClient(
            base_url=cfg["llm_base_url"],
            api_key=cfg["llm_api_key"],
            model=cfg["llm_model"],
            temperature=cfg["llm_temperature"],
            timeout=cfg["llm_timeout"],
        )
        self.prompts = PromptManager(PROJECT_ROOT)
        self.memory = SessionMemory()
        self.trace = trace or TraceLogger(cfg["trace_dir"])

    def handle(self, request: str, confirm: bool | None = None) -> dict:
        self.trace.log("接收请求", request=request, llm_mode="llm" if self.llm.available else "offline")
        extracted = parse_reschedule_request(
            request, self.cfg["reference_date"], self.llm, self.prompts, self.trace
        )
        intent = extracted["intent"]
        result = run_react(self.store, request, intent, self.llm,
                           self.prompts, self.memory, self.trace)

        if result["status"] == "need_info":
            for q in result["questions"]:
                print("追问：", q)
            return {"status": "need_info", "questions": result["questions"]}

        if result["status"] == "pending_confirmation":
            plan = result["proposal"]
            print("\n变更提案（尚未写入）：")
            for tid, due in plan["updates"].items():
                print(f"  {tid}: {plan['before'].get(tid)} -> {due}")
            for c in plan["conflicts"]:
                print("  冲突处理：", c)
            if confirm is None:
                return {"status": "awaiting_confirmation", "proposal": plan}

            return self.confirm(plan, confirm)

        return result

    def confirm(self, plan: dict, confirm: bool) -> dict:
        """对用户展示的提案执行确认或取消，并做回读核验。"""
        if not confirm:
            self.trace.log("用户取消改期", state=self.store.snapshot())
            print("已取消，任务表保持原值。")
            return {"status": "cancelled", "state": self.store.snapshot()}

        try:
            committed = self.store.commit_changes(
                updates=plan["updates"], expected=plan.get("expected")
            )
        except WriteFailed as exc:
            self.trace.log("写入失败", error=str(exc), state=self.store.snapshot())
            print("写入失败，已保留原值：", exc)
            return {"status": "write_failed", "error": str(exc),
                    "state": self.store.snapshot()}
        self.trace.log("写入并回读核验", before=committed["before"], after=committed["after"])
        print("已确认并回读核验，当前任务表：", committed["after"])
        return {"status": "confirmed", "proposal": plan, "committed": committed}
