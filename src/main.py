"""会议任务跟踪智能体入口。在项目根目录执行：python src/main.py ..."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
sys.path.insert(0, str(SRC))

from agents.meeting.meeting_agent import MeetingTaskAgent  # noqa: E402
from agents.meeting.task_extractor import extract_meeting_tasks  # noqa: E402
from config import PROJECT_ROOT, load_config  # noqa: E402
from inherit.llm.client import LLMClient  # noqa: E402
from inherit.prompt.manager import PromptManager  # noqa: E402
from inherit.utils.logger import TraceLogger  # noqa: E402
from tools.task_store import TaskStore  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="面向项目组的会议任务跟踪智能体")
    parser.add_argument("--request", help="改期请求，例如：把 A01 初稿从本周三改到本周五")
    parser.add_argument("--confirm", choices=["yes", "no"], help="是否确认变更提案")
    parser.add_argument("--meeting", help="会议纪要文件路径，抽取任务并写入任务表")
    parser.add_argument("--extract-only", action="store_true", help="仅抽取纪要任务，不写入")
    parser.add_argument("--show", action="store_true", help="显示当前任务表")
    parser.add_argument("--state", help="指定任务表路径（测试隔离用）")
    parser.add_argument("--trace-name", default="run", help="轨迹文件名")
    args = parser.parse_args()

    cfg = load_config()
    trace = TraceLogger(cfg["trace_dir"], name=args.trace_name)
    state_file = args.state or cfg["state_file"]
    store = TaskStore(state_file)

    if args.show:
        print(json.dumps(store.load(), ensure_ascii=False, indent=2))
        return 0

    if args.meeting:
        text = Path(args.meeting).read_text(encoding="utf-8")
        llm = LLMClient(cfg["llm_base_url"], cfg["llm_api_key"], cfg["llm_model"],
                        cfg["llm_temperature"], cfg["llm_timeout"])
        result = extract_meeting_tasks(text, cfg["reference_date"], llm,
                                       PromptManager(PROJECT_ROOT), trace)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not args.extract_only and result["tasks"]:
            from models.task import Task
            existing = {t.title for t in store.tasks()}
            new_tasks = [Task.from_dict({
                "id": store.next_id(),
                "title": t["title"],
                "owner": t.get("owner", ""),
                "due": t.get("due", ""),
                "deps": t.get("deps", []),
            }) for t in result["tasks"] if t.get("title") and t["title"] not in existing]
            if new_tasks:
                store.commit_changes({}, new_tasks=new_tasks)
                print("已写入新任务：", [t.to_dict() for t in new_tasks])
        trace.save()
        return 0

    request = args.request
    if not request:
        request = input("请输入改期请求（输入 q 退出）：").strip()
        if not request or request.lower() == "q":
            return 0

    confirm = None if args.confirm is None else (args.confirm == "yes")
    if confirm is None:
        agent = MeetingTaskAgent(cfg, state_file=state_file, trace=trace)
        outcome = agent.handle(request, confirm=None)
        if outcome["status"] == "awaiting_confirmation":
            answer = input("是否确认以上变更？输入 yes/no：").strip().lower()
            outcome = agent.confirm(outcome["proposal"], answer == "yes")
    else:
        agent = MeetingTaskAgent(cfg, state_file=state_file, trace=trace)
        outcome = agent.handle(request, confirm=confirm)

    trace.save()
    print("轨迹文件：", trace.trace_dir / f"{args.trace_name}.jsonl" if trace.trace_dir else "-")
    return 0 if outcome["status"] in ("confirmed", "cancelled", "done", "need_info") else 1


if __name__ == "__main__":
    raise SystemExit(main())
