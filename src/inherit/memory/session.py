"""会话短记忆：保留任务编号映射与交互轨迹，配合持久化任务表形成记忆机制。"""
from __future__ import annotations


class SessionMemory:
    def __init__(self) -> None:
        self.events: list[dict] = []
        self.aliases: dict[str, str] = {}
        self.pending_proposal: dict | None = None

    def remember(self, kind: str, **payload: object) -> None:
        self.events.append({"kind": kind, **payload})

    def bind_alias(self, alias: str, task_id: str) -> None:
        self.aliases[alias] = task_id

    def recent(self, limit: int = 10) -> list[dict]:
        return self.events[-limit:]

    def clear(self) -> None:
        self.events.clear()
        self.aliases.clear()
        self.pending_proposal = None
