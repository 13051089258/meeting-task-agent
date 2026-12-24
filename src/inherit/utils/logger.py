"""运行轨迹记录：输出可追溯的工具调用与状态变化证据。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path


class TraceLogger:
    def __init__(self, trace_dir: str | Path | None = None, name: str = "run") -> None:
        self.records: list[dict] = []
        self.trace_dir = Path(trace_dir) if trace_dir else None
        self.name = name
        if self.trace_dir:
            self.trace_dir.mkdir(parents=True, exist_ok=True)

    def log(self, stage: str, **data: object) -> None:
        rec = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "stage": stage,
            **data,
        }
        self.records.append(rec)
        brief = json.dumps(rec, ensure_ascii=False, default=str)
        print(f"[{rec['time']}] {brief}", flush=True)

    def save(self) -> Path | None:
        if not self.trace_dir:
            return None
        path = self.trace_dir / f"{self.name}.jsonl"
        path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in self.records) + "\n",
            encoding="utf-8",
        )
        return path
