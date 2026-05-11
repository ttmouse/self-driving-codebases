# Self-Driving Codebases

## Purpose

Hermes 主控的多 Agent 自动化研发流水线。定时扫描 Gitea repos，处理带 .harness/ 的项目 Issue。

## Entry Rule

处理 Issue 前：
1. 读 `CONTEXT-MAP.md` 确认 context 文件路径
2. 读对应 skill（skills/intake.md / task-rewrite.md / evaluation.md）
3. 读 docs/架构设计.md 理解全流程

## Non-negotiable Rules

- 不要修改 scripts/gitea_issue_poller.py（执行器，稳定）
- Skills 是推理层，修改前要确认逻辑等价
- State 文件（~/.hermes/cron/gitea_issue_poller_state.json）不要手动编辑
- Gitea API 能力受自托管版本限制，先验证再假设

## Context Files

- 架构：docs/架构设计.md
- Skills：skills/intake.md, skills/task-rewrite.md, skills/evaluation.md
- 测试记录：tests/WEB-share-issue-1-task-rewrite.md
- Project Profile：.project-profile.md（内部用）

## Source

- generated_by: harness-context-engine
- generated_at: 2026-05-11
- confidence: medium（项目本身是 meta 项目，harness 结构不同于常规代码项目）
