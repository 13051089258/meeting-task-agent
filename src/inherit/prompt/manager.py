"""提示词模板管理：沿用课程 prompt 目录约定，使用轻量级 {{var}} 替换。"""
from __future__ import annotations

from pathlib import Path


class PromptManager:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def render(self, relative_path: str, **kwargs: object) -> str:
        text = (self.root / relative_path).read_text(encoding="utf-8")
        for key, value in kwargs.items():
            text = text.replace("{{" + key + "}}", str(value))
        return text.strip()
