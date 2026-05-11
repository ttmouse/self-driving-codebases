# Domain Docs

How the engineering skills should consume this repo's domain documentation.

## Layout: Multi-context

This repo has `CONTEXT-MAP.md` at the root, indicating multiple contexts.

## Before exploring, read these

- **`CONTEXT-MAP.md`** at the repo root — points to context-specific files
- **`docs/adr/`** — architectural decision records
- **`docs/agents/harness-principles.md`** — AI-first / contract-first harness principles

## Task Type Routing

| Task Type | Required Context |
|---|---|
| poller bug-fix | scripts/gitea_issue_poller.py + docs/架构设计.md |
| skill 新增/修改 | skills/task-rewrite.md / evaluation.md（intake 已废弃，仅作历史参考） |
| 架构调整 | docs/架构设计.md + skills/ 对应文件 |
| 任务生命周期调整 | docs/任务生命周期.md + docs/架构设计.md |
| 运行事实 / 复盘协议调整 | docs/运行复盘.md + docs/任务生命周期.md + docs/阶段执行指南.md |
| 工单发现验证 | docs/任务生命周期.md + tests/阶段一-工单发现验证.md + scripts/gitea_issue_poller.py（只读参考） |
| 阶段协议调整 | docs/agents/harness-principles.md + docs/阶段执行指南.md + tests/阶段*.md |

## Flag ADR Conflicts

If your output contradicts an existing ADR, surface it explicitly.
