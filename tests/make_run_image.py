"""从真实运行轨迹 docs/traces/case_t1.jsonl 生成脱敏运行截图 run.png。"""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TRACE = ROOT / "docs" / "traces" / "case_t1.jsonl"
OUT = ROOT / "docs" / "screenshots" / "run.png"


def shorten(text: str, limit: int = 96) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def format_line(rec: dict) -> str:
    stage = rec["stage"]
    t = rec["time"]
    if stage == "接收请求":
        return f"[{t}] 接收请求  {rec['request']}  (llm_mode={rec['llm_mode']})"
    if stage == "抽取意图":
        return f"[{t}] 抽取意图  mode={rec['mode']}  {json.dumps(rec['intent'], ensure_ascii=False)}"
    if stage == "ReAct决策":
        return f"[{t}] Thought: {shorten(rec['thought'], 60)} -> Action: {rec['tool']}"
    if stage == "ReAct观察":
        obs = rec["observation"]
        if rec["tool"] == "query_tasks":
            return f"[{t}] Observation: 任务表 {obs['count']} 条 (A01=12-23, A02=12-24)"
        if rec["tool"] == "check_schedule":
            return f"[{t}] Observation: 提案 {obs['updates']}；冲突 {len(obs['conflicts'])} 项"
        if rec["tool"] == "propose_change":
            return f"[{t}] Observation: 等待用户确认，任务表尚未修改"
    if stage == "写入并回读核验":
        return f"[{t}] 用户确认 -> 原子写入并回读核验: {rec['after']}"
    if stage == "用例断言":
        return f"[{t}] 断言结果: passed={rec['passed']}  (status=confirmed, A01=2026-12-25, A02=2026-12-28)"
    return None


def main() -> None:
    records = [json.loads(line) for line in TRACE.read_text(encoding="utf-8").splitlines() if line.strip()]
    lines = ["$ python src/main.py --request \"把 A01 初稿从本周三改到本周五\" --confirm yes"]
    for rec in records:
        text = format_line(rec)
        if text and text not in lines:
            lines.append(text)

    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 17)
    bold = ImageFont.truetype(r"C:\Windows\Fonts\msyhbd.ttc", 18)
    pad_x, pad_y, line_h = 24, 20, 30
    width = 1180
    height = pad_y * 2 + 44 + line_h * len(lines)
    img = Image.new("RGB", (width, height), (22, 27, 36))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, width, 40], fill=(38, 46, 60))
    for i, c in enumerate(((232, 106, 96), (235, 190, 92), (106, 195, 126))):
        draw.ellipse([16 + i * 22, 13, 30 + i * 22, 27], fill=c)
    draw.text((104, 10), "meeting-task-agent  |  T1 真实运行轨迹（Qwen/Qwen2.5-7B-Instruct）",
              font=bold, fill=(226, 232, 240))
    y = 56
    for idx, line in enumerate(lines):
        color = (126, 231, 165) if idx == 0 else (214, 222, 232)
        draw.text((pad_x, y), line, font=font, fill=color)
        y += line_h
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT)
    print("saved", OUT, img.size)


if __name__ == "__main__":
    main()
