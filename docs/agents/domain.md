# Domain Docs

How the engineering skills should consume this repo's domain documentation.

## Layout: Multi-context

This repo has `CONTEXT-MAP.md` at the root, indicating multiple contexts.

## Before exploring, read these

- **`CONTEXT-MAP.md`** at the repo root — points to context-specific files
- **`docs/adr/`** — architectural decision records

## Task Type Routing

| Task Type | Required Context |
|---|---|
| poller bug-fix | scripts/gitea_issue_poller.py + docs/架构设计.md |
| skill 新增/修改 | skills/intake.md / task-rewrite.md / evaluation.md |
| 架构调整 | docs/架构设计.md + skills/ 对应文件 |

## Flag ADR Conflicts

If your output contradicts an existing ADR, surface it explicitly.
