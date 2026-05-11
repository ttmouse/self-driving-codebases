# Task Rewrite Skill

> 将 Gitea Issue 转化为可执行的 tasks.md，同时验证代码真实状态。

## 对应阶段

第五阶段：任务合约生成。

触发条件：

- 工单已通过“任务类型判断”
- 小任务可以直接进入任务合约
- 复杂任务必须先完成“范围确认”
- Issue 被 claim 之前生成冻结的 tasks.md

## 输入

```yaml
run:
  run_id: string
  stage_attempt_id: string
issue:
  number: int
  title: string
  body: string | null
owner: string
repo: string
project_ctx:   # Poller 传递的 harness 上下文
  hot: {filename: content}      # AGENTS.md, CONTEXT-MAP.md
  warm: {filename: content}     # .harness/commands.md, .harness/task-workflow.md
  cold: {filename: content}     # .harness/code-review.md 等
  verification: [{command, source}]
```

## 核心原则

**Task Rewrite = Issue + Harness → Code 交叉验证**

必须验证代码，不能只读 harness 就 dispatch。

## 工作流

```
Issue 进来
    ↓
Step 1: 读取 Harness 上下文
    ├── AGENTS.md（项目概述）
    ├── CONTEXT-MAP.md（文件路由）
    └── .harness/working-boundaries.md（禁止范围）
    ↓
Step 2: 从 Issue 提取功能关键词
    ↓
Step 3: Code 交叉验证（关键！）
    搜索相关模块：
    - grep -rn "关键词" src/
    - 读关键接口/类型定义
    ↓
Step 4: 决策矩阵
    ├── 代码有 + Harness 有 → close (duplicate)
    ├── 代码有 + Harness 没有 → needs-info (代码有但 harness 未同步)
    ├── 代码没有 + Harness 有 → needs-harness-sync (Harness 过时)
    └── 代码没有 + Harness 没有 → dispatch（功能缺失）
    ↓
Step 5: 生成 tasks.md（仅当 dispatch）
```

## 决策矩阵

| 代码 | Harness | 决策 | 动作 |
|------|---------|------|------|
| 有 | 有 | `close` | 功能已实现，标记 duplicate |
| 有 | 没有 | `needs-info` | 代码已有但 harness 未记录 |
| 没有 | 有 | `needs-harness-sync` | Harness 说有但代码没有，Harness 过时 |
| 没有 | 没有 | `dispatch` | 功能缺失，需要实现 |

## Code 验证方法

不要全量扫描。用关键词定位：

```bash
# 搜索功能关键词
grep -rn "alias\|rename\|custom.*name" src/

# 读关键接口/类型
cat src/components/HTMLPreviewManager.tsx | grep "interface\|type"

# 读渲染逻辑
grep -n "file\.name\|displayName" src/
```

## 验证命令来源

从 `project_ctx['verification']` 读取。
如果为空，从 `package.json` 的 `scripts.build` 推断。

## tasks.md 格式

```markdown
# Task: {title}

## 1. Issue Source

Issue: #{issue_number}
Title: {title}

## 2. Task Goal

{body if body else "(无详细描述，请根据标题推断目标，保持最小改动)"}

## 3. Context Used

- {owner}/{repo}/AGENTS.md
- {owner}/{repo}/CONTEXT-MAP.md
- {owner}/{repo}/.harness/working-boundaries.md

## 4. Rules Loaded

- {global_rules}
- {owner}/{repo}/.harness/working-boundaries.md

## 5. Facts

（从项目 wiki 和代码中补齐）

## 6. Assumptions

- 假设本次只改局部，不扩大范围

## 7. Missing / Need Human Confirmation

（如果存在阻塞执行的信息，本任务不能进入 ready）

## 8. Allowed Files

（根据 Issue 内容推断，范围尽量小）

## 9. Forbidden Scope

- 不允许修改数据模型
- 不允许修改 API 接口
- 不允许修改认证/权限逻辑
- 不允许重写整个模块
- 不允许新增架构

## 10. Concrete Tasks

1. 阅读相关代码，了解现有结构
2. 做最小必要改动
3. 运行验证命令确认构建通过

## 11. Acceptance Criteria

- 构建通过
- 只修改了任务范围内的文件
- 未改变现有功能行为

## 12. Verification Commands

```bash
{npm run build / npm run test}
```

## 13. Evaluator Checklist

- [ ] 只修改 Allowed Files
- [ ] 未触碰 Forbidden Scope
- [ ] 满足 Acceptance Criteria
- [ ] 构建通过
- [ ] 没有无关功能
- [ ] 没有删除现有功能
- [ ] 有风险说明

## 14. Required Output

执行完成后必须输出：
- 修改摘要
- 修改文件列表
- 验证命令结果
- 未验证内容
- 风险说明
```

## Allowed Files 的确定方法

从代码验证中推断：
1. 找到相关模块的入口文件
2. 确定改动扩散范围（尽量小）
3. 禁止泛泛写 `src/` 或 `src/**`

## 示例：WEB-share #1

**Issue**: 希望左侧列表里面能够增加一个自定义名称。改的不是网页文件的原始名称。是改成用户更好去理解，更好去检索搜索的一个名称。

**Code 验证**:
```typescript
interface HtmlFile {
  name: string    // ← 无 alias 字段
  ctime: string
}
// 渲染：{file.name.replace(/\.(html|tsx)$/, '')}
// ← 无别名支持
```

**Decision**: `dispatch`

**Allowed Files**:
- `src/components/HTMLPreviewManager.tsx`
- `src/data/types.ts`（如有）

**Concrete Tasks**:
1. 扩展 `HtmlFile` 接口，增加 `alias` 字段（可选）
2. 修改列表渲染逻辑，优先显示 alias，无 alias 时显示 name
3. 增加别名编辑功能（双击/右键菜单/编辑按钮）
4. 别名数据持久化到 localStorage
5. 运行 `npm run build` 验证构建通过

## 与 Poller 的接口

当前 poller 仍是简化实现：发现 issue 后直接 dispatch，尚未真正调用任务合约生成阶段。

升级路径：
1. 工单发现验证：只读发现 open issues，不派发
2. 队列规划验证：把新发现 issue 放入队列视图
3. 任务类型判断：判断小任务 / 复杂任务 / 需要确认范围
4. 范围确认：复杂任务等待人工确认
5. task-rewrite skill 调用 → 生成冻结 tasks.md
6. tasks.md 写入 state.claimed[issue_num].tasks
7. poller 读取 tasks_content dispatch 给 OpenCode

## 运行事实要求

第五阶段输出必须符合 `docs/阶段执行指南.md` 的通用 `structured_output` 契约，并额外保证：

- 继承前序阶段的 `run_id`。
- 生成新的 `stage_attempt_id` 和 `contract_id`。
- `policy_versions.skill` 指向当前 `skills/task-rewrite.md` 版本。
- 每个 `code_facts`、`allowed_files`、`forbidden_scope` 和 `acceptance_criteria` 的关键判断都能追溯到 `evidence_refs`。
- 如果不能生成冻结任务合约，必须填充 `failure`，优先使用 `contract_error`、`scope_error`、`classification_error` 或 `human_input_needed`。
- 本阶段不派发 Worker；如果只生成 tasks.md，`side_effects` 只能记录文件产出或 `kind: none`，不能记录 dispatch。

示例：

```yaml
failure:
  category: contract_error
  code: allowed_files_missing
  caused_by_stage: 任务合约生成
  detected_at_stage: 任务合约生成
  retryable: false
  recommended_action: refine_task_contract
  evidence_refs:
    - contract-001
```

## Stop Conditions

- Issue 标题/正文为空 → `close` (invalid)
- Issue 重复 → `close` (duplicate)
- 功能已在代码中 → `close` (already implemented)
- Harness 说有但代码没有 → `needs-harness-sync`（先同步 harness）
