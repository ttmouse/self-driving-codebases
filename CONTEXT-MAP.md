# Context Map

## Routing Rule

这个项目是 meta 项目（流水线本身），不是被处理的代码库。
Context 路由按任务类型分：

## Task Type Routing

| Task Type | Required Context |
|---|---|
| poller bug-fix | scripts/gitea_issue_poller.py + docs/架构设计.md |
| skill 新增/修改 | skills/task-rewrite.md / evaluation.md |
| 架构调整 | docs/架构设计.md + skills/ 对应文件 |
| 任务生命周期调整 | docs/任务生命周期.md + docs/架构设计.md |
| 运行事实 / 复盘协议调整 | docs/运行复盘.md + docs/任务生命周期.md + docs/阶段执行指南.md |
| 新增项目接入 | docs/架构设计.md + 参考/cursor_self_driving_codebases.md |
| 阶段执行 | docs/阶段执行指南.md + docs/任务生命周期.md |
| 阶段协议调整 | docs/agents/harness-principles.md + docs/阶段执行指南.md + tests/阶段*.md |
| 阶段回归测试 | docs/阶段回归测试.md + tests/run_stage.py |
| 测试验证（阶段协议） | tests/阶段*.md / tests/WEB-share-issue-1-task-rewrite.md |
| 工单发现验证 | docs/任务生命周期.md + scripts/gitea_issue_poller.py + state file（只读） |

## 特殊路由

| 场景 | Required Context |
|---|---|
| Gitea API 404 排查 | scripts/gitea_issue_poller.py + ~/.hermes/cron/gitea_issue_poller_state.json |
| OpenCode dispatch 失败 | skills/evaluation.md + poller.py dispatch_opencode() |
| Stale claim 清理 | scripts/gitea_issue_poller.py discover_repos() + state file |
| 新项目 bootstrap | docs/架构设计.md 参考/cursor_self_driving_codebases.md |

## Missing Context Rule

如果引用的 context 文件不存在，不要invent。在 report 中标记 `MISSING_CONTEXT`。

## 热上下文（每次任务都需要）

- skills/{task-rewrite,evaluation}.md（对应 task type）
- docs/架构设计.md（架构背景）
- docs/agents/harness-principles.md（AI-first / contract-first harness 原则）
- docs/任务生命周期.md（中文阶段定义）
- docs/阶段执行指南.md（阶段执行步骤）
- docs/运行复盘.md（run 结束后的失败归因、指标和改进提案）
- docs/阶段回归测试.md（阶段回归测试协议）

## 冷上下文（按需）

- 参考/cursor_self_driving_codebases.md（编排经验）
- tests/WEB-share-issue-1-task-rewrite.md（task-rewrite 实测记录）
