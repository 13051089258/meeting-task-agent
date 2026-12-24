"""任务数据模型。"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Task:
    id: str
    title: str
    owner: str
    due: str
    deps: list[str] = field(default_factory=list)
    status: str = "pending"
    source: str = "会议纪要"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "owner": self.owner,
            "due": self.due,
            "deps": list(self.deps),
            "status": self.status,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Task":
        return cls(
            id=data["id"],
            title=data["title"],
            owner=data.get("owner", ""),
            due=data["due"],
            deps=list(data.get("deps", [])),
            status=data.get("status", "pending"),
            source=data.get("source", "会议纪要"),
        )
