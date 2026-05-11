# Evaluation Skill

> 验证 OpenCode 执行结果是否满足 acceptance criteria。

## 对应阶段

第八阶段：阶段验收。

验收不是最后才做一次。当前第一版先聚焦 OpenCode 完成后的机械验收，后续再扩展到派发前验收、集成验收和关闭前验收。

## 触发条件

- OpenCode agent 已完成（branch 创建 / PR 提交）
- 下次 poller 触发时，检查 claimed issues 的 agent 状态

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
state: {
  claimed: {
    [issue_num]: {
      agent_id: string
      branch: string
      tasks: string  # tasks.md 内容
    }
  }
}
```

## 判断流程

```
Agent 已完成
    ↓
Step 1: 检查 branch / PR 是否创建
    ├── branch 不存在 → fail（agent 没干活）
    └── branch 存在 → 下一步
    ↓
Step 2: 检查 Acceptance Criteria
    读取 tasks.md 的 Acceptance Criteria 章节
    逐条验证：
    ├── 构建通过 → npm run build
    ├── 只修改了允许的文件 → git diff --name-only
    └── 未改变现有功能行为 → diff 内容审查
    ↓
Step 3: 验证命令执行
    在项目目录运行验证命令：
    - npm run build
    - npm run test（如有）
    ↓
Step 4: 输出决策
```

## 决策输出

| 决策 | 条件 | 动作 |
|------|------|------|
| `pass` | 满足全部 criteria | 更新 issue → close |
| `fail` | 部分 criteria 不满足 | 继续 dispatch 或 needs-info |
| `error` | 执行错误或 agent 无响应 | 重新 dispatch 或 skip |

## 验证检查清单

从 tasks.md 的 `## 13. Evaluator Checklist` 读取，逐项核对：

```markdown
- [ ] 只修改 Allowed Files
- [ ] 未触碰 Forbidden Scope
- [ ] 满足 Acceptance Criteria
- [ ] 构建通过
- [ ] 没有无关功能
- [ ] 没有删除现有功能
- [ ] 有风险说明
```

## 验证方法

### 构建验证

```bash
cd /path/to/project
npm run build
```

### 文件范围验证

```bash
git diff --name-only origin/main...HEAD
# 或
git diff --name-only $(git merge-base HEAD origin/main)...HEAD
```

对比 tasks.md 的 Allowed Files，禁止范围外文件被修改。

### Forbidden Scope 验证

tasks.md 的 Forbidden Scope：
- 不允许修改数据模型
- 不允许修改 API 接口
- 不允许修改认证/权限逻辑
- 不允许重写整个模块
- 不允许新增架构

逐项检查 diff，如有违规 → `fail`

### 风险说明检查

agent 的最终报告必须包含"风险说明"。
没有 → `fail`（未完成 Required Output）

## 二次 dispatch 判断

如果 `fail`，判断是否值得重新 dispatch：

| 失败原因 | 决策 |
|----------|------|
| agent 没动（branch 不存在） | 重新 dispatch（最多 3 次） |
| 只差一点点（构建错误） | 重新 dispatch |
| 方向错了（理解偏差） | needs-info（需要人工介入） |
| 3 次 dispatch 都失败 | skip（标记为难任务，人工处理） |

## 与 Poller 的接口

Poller 目前没有完整 evaluation 逻辑。
升级路径：
1. poller 检查 `state.claimed` 中各 issue 的 agent 状态
2. 调用 `hermes chat --skill evaluation` 验证
3. 根据决策更新 issue（close / 重新 dispatch / needs-info）

## 运行事实要求

第八阶段输出必须符合 `docs/阶段执行指南.md` 的通用 `structured_output` 契约，并额外保证：

- 继承前序阶段的 `run_id`。
- 生成新的 `stage_attempt_id`。
- `policy_versions.skill` 指向当前 `skills/evaluation.md` 版本。
- 分支检查、文件范围检查、禁止范围检查、验证命令结果、验收标准检查和风险检查都必须写入 `evidence_refs`。
- 失败时必须填充 `failure`，并区分 `handoff_error`、`worker_error`、`validation_error`、`environment_error` 和 `human_input_needed`。
- 本阶段不关闭 issue，不生成后续任务；`side_effects` 必须为 `kind: none`。

示例：

```yaml
failure:
  category: worker_error
  code: modified_file_outside_allowed_scope
  caused_by_stage: 执行派发
  detected_at_stage: 阶段验收
  retryable: true
  recommended_action: create_followup_fix_task
  evidence_refs:
    - diff-001
```

## 特殊情况处理

### Agent 超时不响应

```python
if agent_is_stale(agent_id, max_minutes=60):
    # agent 运行超过 60 分钟无响应
    → 重新 dispatch
```

### PR 已创建但未合并

- 如果 acceptance criteria 满足 → close issue（PR 后续合并）
- 如果 criteria 不满足 → 评论 issue 要求修复

### Merge conflict

→ `fail` + 评论说明冲突，要求 agent 解决

## 示例验证报告

```markdown
## Evaluation Report: WEB-share #1

### Build Status
✅ `npm run build` 通过

### Files Modified
✅ 仅修改了 Allowed Files：
- src/components/HTMLPreviewManager.tsx
- src/data/types.ts

❌ 修改了禁止范围外的文件：
- src/utils/helpers.ts（不在 Allowed Files 中）

### Acceptance Criteria
✅ 构建通过
✅ 只修改了任务范围内的文件
✅ 未改变现有功能行为

### Risk Disclosure
✅ 包含风险说明

### Decision
FAIL — 修改了禁止范围外的文件
→ 需要 agent 修复：还原 src/utils/helpers.ts
```

## Stop Conditions

- Issue 已 close → skip
- 连续 3 次 fail → skip（标记为难任务）
- 无法获取 agent 状态 → error（需要人工检查）
