# Known Risks

> generated_by: harness-context-engine
> generated_at: 2026-05-11
> confidence: high
> source: 基于 2026-05-11 工单发现报告和代码分析

## Observed Risks (已观察到的风险)

### 1. Stale Claim - WEB-share #1

| Field | Value |
|-------|-------|
| Issue | WEB-share #1 |
| Type | claimed_but_branch_missing |
| Branch | `feat/issue-1-issue-f8c8d6` |
| Status | 分支已删除，但 state.claimed 仍保留 |
| Impact | Poller 可能重复处理此 issue |
| Recommended Action | 清理 state.claimed 中的此条目 |

**Evidence**: 工单发现报告 2026-05-11，blockers 部分

### 2. State Anomalies 丢失

| Field | Value |
|-------|-------|
| Issue | yaml_anomalies 构建逻辑 |
| Type | 代码逻辑缺陷 |
| Location | `stage1_discovery.py:543-558` |
| Problem | 只序列化 `count_mismatch` 类型，其他类型丢失 |
| Impact | `claimed_branch_missing` 等异常不出现在 `state_anomalies` 中 |
| Recommended Action | 修改构建逻辑，包含所有异常类型 |

**Evidence**: 工单发现报告 `state_anomalies: []` 为空，但实际存在异常

### 3. 跨 Owner 同名 Repo 误匹配

| Field | Value |
|-------|-------|
| Issue | claimed 判断逻辑 |
| Type | 数据一致性风险 |
| Location | `stage1_discovery.py:166` |
| Problem | 只校验 `claim.repo == repo`，未校验 owner |
| Impact | 不同 owner 的同名 repo 可能错误匹配 claimed issue |
| Recommended Action | 同时校验 owner 和 repo |

**Evidence**: 代码分析 `if claim.get("repo") == repo:`

## Inferred Risks (推断的风险)

### 4. Token 泄露风险

| Field | Value |
|-------|-------|
| Issue | Gitea Token 硬编码 |
| Type | 安全风险 |
| Location | `stage1_discovery.py:19`, `gitea_issue_poller.py:31` |
| Problem | Token 直接写在源码中，可能被提交到 git |
| Impact | Gitea 访问权限暴露 |
| Recommended Action | 迁移到环境变量 |

**Evidence**: 代码审查发现

### 5. 分支缓存 Key 冲突

| Field | Value |
|-------|-------|
| Issue | branch_cache 使用 repo 名作为 key |
| Type | 数据一致性风险 |
| Location | `stage1_discovery.py:171` |
| Problem | 只用仓库名，未包含 owner |
| Impact | 不同 owner 的同名仓库分支缓存冲突 |
| Recommended Action | 改用 `(owner, repo)` 元组作为 key |

**Evidence**: 代码分析 `branch_cache[repo] = set(get_branches(owner, repo))`

## Resolved Risks (已解决)

### 6. IndentationError 隐藏

| Field | Value |
|-------|-------|
| Issue | 第151行缩进错误 |
| Status | **未触发** - 所有 issues 都是 new/abnormal，未进入 processed 分支 |
| Problem | 缩进错误存在但未被执行 |
| Recommended Action | 修复缩进问题 |
| Note | 需要 processed issue 才能触发 |

**Evidence**: 当前 `processed_issues_count: 0`

## Risk Summary

| ID | Risk | Severity | Status | Action Required |
|----|------|----------|--------|----------------|
| 1 | Stale Claim WEB-share#1 | HIGH | OPEN | 清理 state.claimed |
| 2 | yaml_anomalies 丢失 | MEDIUM | OPEN | 修复序列化逻辑 |
| 3 | 跨 owner 误匹配 | MEDIUM | OPEN | 添加 owner 校验 |
| 4 | Token 泄露 | HIGH | OPEN | 迁移到环境变量 |
| 5 | 缓存 key 冲突 | MEDIUM | OPEN | 改用元组 key |
| 6 | IndentationError | CRITICAL | HIDDEN | 修复缩进 |

## Recommended Priority

1. **P0**: 修复 stage1_discovery.py 的5个致命Bug（语法/变量）
2. **P1**: Token 迁移到环境变量（安全）
3. **P2**: 清理 stale claim（数据一致性）
4. **P3**: 修复 yaml_anomalies 和 owner 校验（数据完整性）
