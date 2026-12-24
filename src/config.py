"""配置加载：仅读取本机 config.yaml 与环境变量，绝不写入密钥。"""
from __future__ import annotations

import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _parse_simple_yaml(text: str) -> dict:
    result = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip().strip('"').strip("'")
        if value and value[0] == "#":
            value = ""
        result[key.strip()] = value
    return result


def load_config(config_path: str | Path | None = None) -> dict:
    path = Path(config_path) if config_path else PROJECT_ROOT / "config.yaml"
    cfg = {
        "llm_base_url": "https://api.siliconflow.cn/v1",
        "llm_model": "Qwen/Qwen2.5-7B-Instruct",
        "llm_api_key": "",
        "llm_temperature": "0",
        "llm_timeout": "30",
        "reference_date": "2026-12-22",
        "state_file": "data/tasks.json",
        "trace_dir": "docs/traces",
    }
    if path.exists():
        cfg.update(_parse_simple_yaml(path.read_text(encoding="utf-8")))

    # 环境变量优先级最高，便于在不落盘密钥的情况下运行
    cfg["llm_api_key"] = (
        os.environ.get("SILICONFLOW_API_KEY")
        or os.environ.get("LLM_API_KEY")
        or cfg["llm_api_key"]
    )
    if os.environ.get("LLM_BASE_URL"):
        cfg["llm_base_url"] = os.environ["LLM_BASE_URL"]
    if os.environ.get("LLM_MODEL"):
        cfg["llm_model"] = os.environ["LLM_MODEL"]

    cfg["state_file"] = str((PROJECT_ROOT / cfg["state_file"]).resolve())
    cfg["trace_dir"] = str((PROJECT_ROOT / cfg["trace_dir"]).resolve())
    cfg["llm_temperature"] = float(cfg["llm_temperature"])
    cfg["llm_timeout"] = int(cfg["llm_timeout"])
    return cfg
