# Task Workflow

> generated_by: harness-context-engine
> generated_at: 2026-05-11
> confidence: high

## Task Type Routing

根据 `CONTEXT-MAP.md` 的路由规则：

| Task Type | Start Here |
|-----------|------------|
| poller bug-fix | `scripts/gitea_issue_poller.py` + `docs/架构设计.md` |
| skill 新增/修改 | `skills/task-rewrite.md` / `skills/evaluation.md` |
| 架构调整 | `docs/架构设计.md` + skills/ 对应文件 |
| 任务生命周期调整 | `docs/任务生命周期.md` + `docs/架构设计.md` |
| 运行事实/复盘协议 | `docs/运行复盘.md` + `docs/任务生命周期.md` |
| 新增项目接入 | `docs/架构设计.md` + `参考/cursor_self_driving_codebases.md` |
| 阶段执行 | `docs/阶段执行指南.md` + `docs/任务生命周期.md` |
| 阶段协议调整 | `docs/agents/harness-principles.md` + `docs/阶段执行指南.md` |
| 测试验证 | `tests/阶段*.md` |
| 工单发现验证 | `docs/任务生命周期.md` + `scripts/gitea_issue_poller.py` + state file (只读) |

## Standard Task Flow

### 1. Understand Context

1. 读 `CONTEXT-MAP.md` 确认需要的 context 文件
2. 按路由表读取对应文档
3. 确认没有 `MISSING_CONTEXT`

### 2. Analyze

1. 理解任务目标
2. 检查相关脚本代码
3. 识别 affected files
4. 识别风险区域
5. 如果任务涉及阶段协议或阶段脚本，先读取 `docs/agents/harness-principles.md`

### 2.5. Preserve Harness Principles

1. 阶段产物首先给 AI agent 消费，人类摘要只是审计层
2. 主产物必须是可解析的 `structured_output`，实际产物优先 JSON
3. Markdown 报告不能作为下一阶段默认输入
4. 关键决策必须有 `evidence_refs`
5. 必须区分本地副作用 `side_effects` 和外部副作用 `external_side_effects`
6. 只读阶段的 `external_side_effects` 必须只有 `kind: none`
7. 如果前序结构化输出缺字段，不能静默补猜，必须标记 blocked 或重新取证

### 3. Implement

1. 遵循 Working Boundaries（不要修改非授权文件）
2. 遵循 Coding Style（AGENTS.md）：
   - Python 3, standard library only
   - 4 spaces indentation
   - snake_case 函数/变量, PascalCase 类
   - max 120 characters line length
   - `#!/usr/bin/env python3` shebang

### 4. Verify

1. 运行 `.harness/testing-and-verification.md` 中的验证命令
2. 检查语法：`python3 -m py_compile`
3. 功能测试（如有）

### 5. Commit

1. 遵循 conventional commits：`type: description`
2. PR 应引用 Gitea issue number
3. 保持小而专注的变更

## Meta Project Special Cases

### 这是什么

这是 **meta 项目**（Hermes 主控流水线），不是被管理的代码库。
- 没有标准 source 目录（`src/`, `lib/` 等）
- 没有外部依赖（纯标准库）
- 没有 CI/CD（手动触发）

### 意味着什么

- **不要**期望有 `npm run build` 或 `pytest` 等标准命令
- **不要**创建 source 目录结构
- **应该**关注 scripts 和 docs 的维护

## Missing Context Handling

如果引用的 context 文件不存在：
1. 不要 invent 内容
2. 在输出中标记 `MISSING_CONTEXT: {file_path}`
3. 报告给 human

## Exit Criteria

| Task Type | Exit Criteria |
|-----------|---------------|
| bug-fix | 问题修复，验证通过 |
| feature | 功能实现，验证通过 |
| refactor | 代码改进，可运行 |
| harness | `structured_output` 可解析，关键字段完整，Evaluate 通过，无 Hard Fail |
