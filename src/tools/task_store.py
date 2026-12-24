"""任务表读写工具：原子写入 + 回读核验，避免部分更新。"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from models.task import Task


class WriteFailed(Exception):
    """写入或回读核验失败。"""


class TaskStore:
    def __init__(self, path: str | Path, fail_next_write: bool = False):
        self.path = Path(path)
        self.fail_next_write = fail_next_write

    def load(self) -> dict:
        if not self.path.exists():
            return {"tasks": [], "meta": {"weekdays_only": True}}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def tasks(self) -> list[Task]:
        return [Task.from_dict(t) for t in self.load()["tasks"]]

    def get(self, task_id: str) -> Task | None:
        for task in self.tasks():
            if task.id == task_id:
                return task
        return None

    def query(self, keyword: str | None = None, task_id: str | None = None) -> list[Task]:
        result = self.tasks()
        if task_id:
            result = [t for t in result if t.id == task_id]
        if keyword:
            kw = keyword.strip()
            result = [t for t in result
                      if kw in t.title or kw in t.owner or kw in t.id]
        return result

    def next_id(self) -> str:
        nums = [int(t.id[1:]) for t in self.tasks() if t.id.startswith("A") and t.id[1:].isdigit()]
        return f"A{max(nums, default=0) + 1:02d}"

    def _atomic_write(self, state: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".tasks-", suffix=".json", dir=str(self.path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(state, fh, ensure_ascii=False, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            if self.fail_next_write:
                self.fail_next_write = False
                raise WriteFailed("注入的写入故障：目标文件替换前中断")
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def commit_changes(self, updates: dict[str, str], expected: dict[str, str] | None = None,
                       new_tasks: list[Task] | None = None) -> dict:
        """一次性提交所有变更并回读核验；失败则保持原文件不变。"""
        state = self.load()
        before = {t["id"]: t["due"] for t in state["tasks"]}
        if expected:
            for tid, due in expected.items():
                if before.get(tid) != due:
                    raise WriteFailed(f"并发变更：{tid} 原期限为 {before.get(tid)}，预期 {due}")

        for raw in state["tasks"]:
            if raw["id"] in updates:
                raw["due"] = updates[raw["id"]]
        for task in new_tasks or []:
            state["tasks"].append(task.to_dict())

        self._atomic_write(state)
        # 回读核验：检查每条变更是否真实落盘
        after = {t["id"]: t["due"] for t in self.load()["tasks"]}
        for tid, due in updates.items():
            if after.get(tid) != due:
                raise WriteFailed(f"回读核验失败：{tid} 期望 {due}，实际 {after.get(tid)}")
        return {"before": before, "after": after}

    def snapshot(self) -> dict[str, str]:
        return {t.id: t.due for t in self.tasks()}

    def export_dir(self, target: str | Path) -> None:
        """将当前任务表复制到指定路径，便于测试隔离。"""
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.path, target)
