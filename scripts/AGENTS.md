# Scripts — 流水线执行引擎

> 元项目核心：Python 脚本负责扫描、分拣和调度 Gitea Issues。
> generated_by: init-deep
> generated_at: 2026-05-11

## 结构

```
scripts/
├── gitea_issue_poller.py     # Cron 触发调度器 (55KB)
├── stage1_discovery.py        # 阶段一验证 (37KB)
├── validate_stage_output.py    # 共享验证库 (8KB) — 被导入
└── stage_regression_runner.py # 回归测试运行器 (13KB)
```

## 脚本

| 脚本 | 职责 | 入口命令 | 大小 |
|------|------|----------|------|
| `gitea_issue_poller.py` | Cron 调度器，harness bootstrap | `python3 scripts/gitea_issue_poller.py` | 55KB |
| `stage1_discovery.py` | 只读 Issue 扫描 | `python3 scripts/stage1_discovery.py` | 37KB |
| `validate_stage_output.py` | **共享库**（被导入） | — | 8KB |
| `stage_regression_runner.py` | 回归测试 | `python3 scripts/stage_regression_runner.py` | 13KB |

## 依赖关系

```
gitea_issue_poller.py  ← 独立运行 (cron)
stage1_discovery.py     ← 独立运行
stage_regression_runner.py ← 导入 validate_stage_output.py
validate_stage_output.py    ← 被 stage_regression_runner.py 导入
```

**缺口**：`gitea_get/post/patch` 在 poller 和 stage1 中重复定义，缺少共享 Gitea 客户端模块。

## 核心符号

| 符号 | 类型 | 位置 | 引用数 | 说明 |
|------|------|------|--------|------|
| `gitea_get` | function | poller.py, stage1 | 2 | 重复定义 — 应提取为共享模块 |
| `classify_issue` | function | stage1_discovery.py | 1 | 核心分类逻辑 |
| `validate` | function | validate_stage_output.py | 1 | 验证主入口 |
| `dispatch_opencode` | function | poller.py | 1 | 调度 OpenCode agent |
| `check_harness_quality` | function | poller.py | 1 | Harness 完整性检查 |

## 规范

- **Python 3 only** — 标准库，无外部依赖
- **4 空格缩进**
- **snake_case** 函数/变量，**PascalCase** 类名
- **120 字符** 行长度上限
- **Shebang** `#!/usr/bin/env python3` 用于入口脚本
- **State 文件**: `~/.hermes/cron/gitea_issue_poller_state.json` — poller 读写，stage1 只读

## 禁止事项

- `gitea_issue_poller.py` — **禁止修改**（稳定执行引擎）
- 禁止向任何脚本添加外部依赖
- 禁止从其他脚本调用 `gitea_issue_poller.py`（独立 cron 目标）
- 禁止提交 Token — `GITEA_TOKEN` 在 poller 和 stage1 中硬编码

## 备注

- `validate_stage_output.py` 是唯一的共享库 — 被 `stage_regression_runner.py` 导入
- 所有脚本使用 `subprocess.run(["curl", ...])` 调用 Gitea API — 不使用 `requests` 库
- State 文件是 JSON，keys：`processed`、`claimed`、`bootstrapped`、`last_run`
