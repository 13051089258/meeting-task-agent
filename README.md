# 面向项目组的会议任务跟踪智能体

针对会议决议改动后依赖任务日期容易冲突的问题，实现一套可独立运行的会议任务跟踪智能体。模型负责从自然语言中抽取意图并按 ReAct 模式选择工具，程序负责日期约束检查、用户确认、原子写入与回读核验。

## 功能与项目目录

```
meeting-task-agent/
├── README.md
├── requirements.txt
├── config.yaml.example          # 配置样例（不含密钥）
├── prompts/agents/meeting/      # 提示词模板（抽取与 ReAct）
├── data/
│   ├── tasks.json               # 任务表（持久化状态）
│   └── sample_meeting.txt       # 脱敏模拟会议纪要
├── docs/
│   ├── screenshots/run.png      # 核心功能运行截图
│   └── traces/                  # 运行轨迹与测试实测记录
├── tests/test_cases.py          # 7 个测试用例
└── src/
    ├── main.py                  # 程序入口
    ├── config.py
    ├── agents/meeting/
    │   ├── meeting_agent.py     # 主流程与确认/取消
    │   ├── task_extractor.py    # 意图与纪要抽取
    │   ├── react_controller.py  # ReAct 决策循环
    │   └── task_planner.py      # 依赖冲突检查与日期建议
    ├── models/task.py
    ├── tools/
    │   ├── task_store.py        # 原子写入与回读核验
    │   └── calendar.py          # 工作日计算
    └── inherit/                 # 沿用课程实验 16 的接口风格
        ├── llm/client.py
        ├── prompt/manager.py
        ├── memory/session.py
        └── utils/logger.py
```

## Python 版本与依赖

Python 3.10+；仅使用标准库，无需安装第三方包。

## 配置与启动

在项目根目录执行：

```bash
cp config.yaml.example config.yaml
# 在 config.yaml 中填写 llm_api_key，或设置环境变量 SILICONFLOW_API_KEY
python src/main.py --show
python src/main.py --request "把 A01 初稿从本周三改到本周五" --confirm yes
```

Windows 用户可复制 `config.yaml.example` 并手动改名为 `config.yaml`。未配置密钥时自动降级为离线确定性模式，核心流程仍可演示。

示例输入（会议纪要抽取）：

```bash
python src/main.py --meeting data/sample_meeting.txt --extract-only
```

## 示例输入与预期输出

初始状态：A01 小林交初稿 2026-12-23（周三），A02 小周审校 2026-12-24（周四），A02 依赖 A01。

| 输入 | 预期 |
|---|---|
| 把 A01 初稿从本周三改到本周五 | 提案 A01→2026-12-25，A02→2026-12-28；确认后写入并回读 |
| 把 A01 初稿和 A02 审校都改到本周五 | 识别同日冲突，A02 顺延至 2026-12-28 |
| 把初稿改到本周五（库中有两条初稿） | 追问任务编号，不写入 |
| 取消改期 | A01、A02 日期保持原值 |

## 测试方法与运行截图

```bash
python tests/test_cases.py
```

实测结果见 `docs/traces/test_summary.json` 与 `docs/traces/case_*.jsonl`；运行截图见 `docs/screenshots/run.png`。

## 课程代码复用与自主开发

- `src/inherit/llm/`、`src/inherit/prompt/`、`src/inherit/memory/`、`src/inherit/utils/`：参考课程实验 16（ch06-review-agent）的接口划分，按本项目配置与轨迹格式重写。
- `src/agents/meeting/`、`src/tools/`、`src/models/`、`prompts/agents/meeting/`：自主开发，实现改期意图抽取、依赖冲突检查、工作日计算、用户确认、原子写入与回读核验。
