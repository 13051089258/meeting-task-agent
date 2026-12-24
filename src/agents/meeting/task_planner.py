"""任务规划与日期约束检查：日期计算完全由程序完成，不依赖模型算术。"""
from __future__ import annotations

import re

from tools.calendar import next_workday
from tools.task_store import TaskStore


ID_PATTERN = re.compile(r"A(\d{2})", re.I)


def resolve_target(store: TaskStore, hint: str) -> tuple[str | None, str | None]:
    """按编号或关键词定位任务；兼容模型将编号与名称拼接的写法。"""
    hint = (hint or "").strip()
    if not hint:
        return None, "缺少任务名称或编号，请说明要修改哪一条任务。"
    by_id = store.get(hint.upper())
    if by_id:
        return by_id.id, None
    # 模型可能输出 "A01初稿" 这类编号+名称拼接形式，优先取编号
    m = ID_PATTERN.search(hint)
    if m:
        tid = "A" + m.group(1)
        if store.get(tid):
            return tid, None
    keyword = ID_PATTERN.sub("", hint).strip() or hint
    matched = store.query(keyword=keyword)
    if len(matched) == 1:
        return matched[0].id, None
    if len(matched) > 1:
        ids = "、".join(f"{t.id}（{t.owner}，{t.due}）" for t in matched)
        return None, f"找到 {len(matched)} 条同名或相近任务：{ids}。请指定任务编号，避免误改。"
    return None, f"任务表中未找到“{hint}”，请核对任务名称或编号。"


def dependents_of(store: TaskStore, task_id: str) -> list[str]:
    """找出所有直接/间接依赖 task_id 的任务编号。"""
    tasks = store.tasks()
    result: list[str] = []
    frontier = [task_id]
    while frontier:
        cur = frontier.pop()
        for t in tasks:
            if cur in t.deps and t.id not in result:
                result.append(t.id)
                frontier.append(t.id)
    return result


def evaluate_changes(store: TaskStore, changes: list[dict]) -> dict:
    """检查变更请求，返回待确认的变更提案或追问信息。"""
    original = store.snapshot()
    updates: dict[str, str] = {}
    issues: list[str] = []
    reasons: list[str] = []

    # 去重：同一任务可能被抽取多次（如“A01初稿”与“初稿”），优先保留带编号的明确项
    normalized: dict[str, tuple[str, bool]] = {}
    for item in changes:
        raw_target = str(item.get("target", ""))
        tid, err = resolve_target(store, raw_target)
        if err:
            issues.append(err)
            continue
        due = str(item.get("new_due", "")).strip()
        if not due:
            issues.append(f"{tid} 缺少新的截止日期，请补充。")
            continue
        explicit = bool(ID_PATTERN.search(raw_target))
        if tid not in normalized or (explicit and not normalized[tid][1]):
            normalized[tid] = (due, explicit)

    for tid, (due, _) in normalized.items():
        updates[tid] = due
        reasons.append(f"{tid} 期限由 {original.get(tid)} 调整为 {due}")

    if issues:
        return {"status": "need_info", "questions": issues, "updates": {}, "conflicts": []}

    conflicts: list[str] = []
    for tid, due in list(updates.items()):
        for dep_id in dependents_of(store, tid):
            dep_task = store.get(dep_id)
            if dep_task is None:
                continue
            dep_due = updates.get(dep_id, original.get(dep_id, ""))
            if not dep_due or dep_due <= due:
                fixed = next_workday(due)
                updates[dep_id] = fixed
                conflicts.append(
                    f"{dep_id}（{dep_task.title}）原定 {dep_due} 不晚于前置任务 {tid} 的 {due}；"
                    f"按“后续任务安排在前置任务后的下一工作日”，建议改为 {fixed}"
                )
                reasons.append(f"{dep_id} 顺延至 {fixed}（依赖 {tid}）")

    effective = {k: v for k, v in updates.items() if original.get(k) != v}
    status = "pending_confirmation" if effective else "no_change"
    return {
        "status": status,
        "updates": updates,
        "expected": {k: original[k] for k in effective if k in original},
        "before": original,
        "conflicts": conflicts,
        "reasons": reasons,
    }
