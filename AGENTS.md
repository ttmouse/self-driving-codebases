# Self-Driving Codebases

## Purpose

Hermes 主控的多 Agent 自动化研发流水线。当前项目按“任务生命周期”推进，而不是简单的“Issue → Agent → Done”线性流程。

对外沟通和项目文档优先使用中文阶段名；代码内部可以保留英文函数名、状态名和字段名。

定时扫描所有 Gitea repos：
1. 没有 .harness/ 的项目 → 自动 bootstrap 生成
2. 有 .harness/ 但不完整 → 尝试重新生成 → 成功则继续，失败则跳过
3. 有 .harness/ 且完整 → 正常处理 Issue

## Entry Rule

处理 Issue 前：
1. 读 `CONTEXT-MAP.md` 确认 context 文件路径
2. 读 `docs/任务生命周期.md` 理解当前九个验证关卡
3. 读 `docs/阶段执行指南.md` 理解通用 structured_output 契约
4. 如涉及 run 结束、失败归因或改进提案，读 `docs/运行复盘.md`
5. 读对应 skill（skills/task-rewrite.md / evaluation.md）
6. 读 docs/架构设计.md 理解全流程

## Non-negotiable Rules

- 不要修改 scripts/gitea_issue_poller.py（执行器，稳定）
- Skills 是推理层，修改前要确认逻辑等价
- State 文件（~/.hermes/cron/gitea_issue_poller_state.json）不要手动编辑
- Gitea API 能力受自托管版本限制，先验证再假设
- 运行复盘只能生成改进提案，不能在业务 run 中直接改长期规则

## Agent skills

### Issue tracker

GitHub issues 用于管理 meta 项目自身（poller 优化、skill 开发等）。Gitea issues 由 poller 自动扫描处理。详见 `docs/agents/issue-tracker.md`。

### Triage labels

使用 Matt Pocock 默认值。详见 `docs/agents/triage-labels.md`。

### Domain docs

Multi-context 布局。详见 `docs/agents/domain.md`。

## Key Commands

| Purpose | Command |
|---------|---------|
| Run poller | `python3 scripts/gitea_issue_poller.py` |
| Check state | `cat ~/.hermes/cron/gitea_issue_poller_state.json` |

## Coding Style

- **Python 3** — scripts use standard library only (no external dependencies)
- **Indentation** — 4 spaces
- **Naming** — `snake_case` for functions/variables, `PascalCase` for classes
- **Line length** — max 120 characters
- **Shebang** — `#!/usr/bin/env python3`

## Testing

This is a script project without a test framework. Skill validation is documented in `tests/*.md`.

## Commits & Pull Requests

- Commits follow conventional format: `type: description` (e.g., `docs: add architecture diagram`)
- PRs should reference Gitea issue numbers
- Small, focused changes preferred

## Source

- generated_by: harness-context-engine
- generated_at: 2026-05-11
- confidence: medium（项目本身是 meta 项目，harness 结构不同于常规代码项目）
