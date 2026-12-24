"""测试用例与实测记录：在项目根目录执行 python tests/test_cases.py"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from agents.meeting.meeting_agent import MeetingTaskAgent  # noqa: E402
from config import load_config  # noqa: E402
from inherit.utils.logger import TraceLogger  # noqa: E402
from tools.task_store import TaskStore  # noqa: E402


INITIAL_STATE = ROOT / "data" / "tasks.json"
WORK_DIR = ROOT / "docs" / "test_states"
TRACE_DIR = ROOT / "docs" / "traces"


def setup_state(name: str, extra_tasks: list[dict] | None = None) -> Path:
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    path = WORK_DIR / f"{name}.json"
    shutil.copyfile(INITIAL_STATE, path)
    if extra_tasks:
        store = TaskStore(path)
        state = store.load()
        state["tasks"].extend(extra_tasks)
        path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def run_case(cfg: dict, code: str, title: str, request: str,
             expected: dict, confirm: bool | None = None,
             extra_tasks: list[dict] | None = None,
             fail_next_write: bool = False,
             show_status: str | None = None) -> dict:
    print(f"\n{'=' * 72}\n{code} {title}\n请求：{request}\n{'=' * 72}")
    state = setup_state(code.lower(), extra_tasks)
    trace = TraceLogger(TRACE_DIR, name=f"case_{code.lower()}")
    agent = MeetingTaskAgent(cfg, state_file=str(state), trace=trace,
                             fail_next_write=fail_next_write)
    outcome = agent.handle(request, confirm=confirm)

    if show_status == "restart":
        agent2 = MeetingTaskAgent(cfg, state_file=str(state), trace=trace)
        final_state = agent2.store.snapshot()
    else:
        final_state = TaskStore(state).snapshot()

    actual = {"status": outcome["status"], "state": final_state}
    if outcome["status"] == "pending_confirmation" or outcome["status"] == "awaiting_confirmation":
        pass
    checks = {k: (v == actual.get(k)) for k, v in expected.items()}
    passed = all(checks.values())
    trace.log("用例断言", expected=expected, actual=actual, checks=checks, passed=passed)
    trace.save()
    return {
        "code": code, "title": title, "request": request,
        "expected": expected, "actual": actual, "checks": checks, "passed": passed,
    }


def main() -> int:
    cfg = load_config()
    print("模型模式：", "LLM(" + cfg["llm_model"] + ")" if cfg["llm_api_key"] else "离线确定性")
    print("参考日期：", cfg["reference_date"], " 初始任务表：", INITIAL_STATE)

    results = []
    results.append(run_case(
        cfg, "T1", "周三初稿改到周五（依赖顺延）",
        "把 A01 初稿从本周三改到本周五",
        {"status": "confirmed", "state": {"A01": "2026-12-25", "A02": "2026-12-28"}},
        confirm=True,
    ))
    results.append(run_case(
        cfg, "T2", "初稿与审校改为同一天（冲突识别）",
        "把 A01 初稿和 A02 审校都改到本周五",
        {"status": "confirmed", "state": {"A01": "2026-12-25", "A02": "2026-12-28"}},
        confirm=True,
    ))
    results.append(run_case(
        cfg, "T3", "同名任务有两条（追问编号）",
        "把初稿改到本周五",
        {"status": "need_info", "state": {"A01": "2026-12-23", "A02": "2026-12-24", "A03": "2026-12-26"}},
        extra_tasks=[{
            "id": "A03", "title": "小林交初稿", "owner": "小林",
            "due": "2026-12-26", "deps": [], "status": "pending", "source": "模拟会议纪要",
        }],
    ))
    results.append(run_case(
        cfg, "T4", "用户取消改期（保持原值）",
        "把 A01 初稿从本周三改到本周五",
        {"status": "cancelled", "state": {"A01": "2026-12-23", "A02": "2026-12-24"}},
        confirm=False,
    ))
    results.append(run_case(
        cfg, "T5", "写入失败（原子回滚）",
        "把 A01 初稿从本周三改到本周五",
        {"status": "write_failed", "state": {"A01": "2026-12-23", "A02": "2026-12-24"}},
        confirm=True, fail_next_write=True,
    ))
    results.append(run_case(
        cfg, "T6", "重启后查询（记忆持久化）",
        "把 A01 初稿从本周三改到本周五",
        {"status": "confirmed", "state": {"A01": "2026-12-25", "A02": "2026-12-28"}},
        confirm=True, show_status="restart",
    ))
    results.append(run_case(
        cfg, "T7", "审校晚于初稿（保留原日期）",
        "把 A01 初稿改到本周五，A02 审校改到下周一",
        {"status": "confirmed", "state": {"A01": "2026-12-25", "A02": "2026-12-28"}},
        confirm=True,
    ))

    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    summary = TRACE_DIR / "test_summary.json"
    summary.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    passed = sum(1 for r in results if r["passed"])
    print(f"\n{'=' * 72}\n汇总：{passed}/{len(results)} 通过；明细见 {summary}\n{'=' * 72}")
    for r in results:
        print(f"{r['code']} {'PASS' if r['passed'] else 'FAIL'} {r['title']} -> {r['actual']}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
