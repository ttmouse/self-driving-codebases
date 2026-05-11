# Intake Skill（已废弃）

> 状态：**已废弃**（2026-05-11）
> 废弃原因：所有 issue 均来自 owner 本人，已做过人工筛选，无需预过滤。

## 原设计（保留供参考）

intake 原本负责判断 issue 是否可执行、是否重复、信息是否完整。
由于所有 issue 都来自 owner 本人，这一层被移除，简化为：

```
Issue → task-rewrite → dispatch → evaluation → close
```

如需恢复此层，参考 git history。

> 判断 Gitea Issue 是否可以进入 Task Rewrite 阶段。

## 触发条件

- Poller 发现新 open issue
- Issue 未被 claim（不在 state.claimed 中）
- Issue 未被 processed（不在 state.processed 中）

## 输入

```yaml
issue:
  number: int
  title: string
  body: string | null
  state: "open"
owner: string  # Gitea repo owner
repo: string   # Gitea repo name
```

## 判断流程

```
Issue 进来
    ↓
Step 1: 基本有效性检查
    ├── title 为空 → close (invalid)
    └── state ≠ open → skip
    ↓
Step 2: Labels 检查（优先于 title/body）
    ├── 有 "needs-triage" → needs-info（需人工确认，不自动 dispatch）
    ├── 有 "bug" / "feature" → 参考（不阻塞）
    └── 其他 label → 继续
    ↓
Step 3: Comments 检查
    ├── 有 needs-info 追问 + human 回复 → 合并上下文，继续
    └── 全是自动化消息（无 human 回复）→ 忽略 comments
    ↓
Step 4: 模糊度检测
    ├── 标题 < 10 字
    ├── 含模糊词：重构一下、优化一下、看看、处理下、搞一下、改改、看下
    └── 无正文（body < 20 字）
    ↓
    满足 → needs-info（返回 3 个追问）
    ↓
Step 5: 信息完整度检测（特别针对 bug report）
    bug report 特征：标题含"没有效果"/"不工作"/"报错"/"崩溃"
    如果 body 只有：
      - 截图/附件（无文字描述实际现象）
      - 一句期望行为（无实际结果）
    → needs-info（缺"实际发生了什么"）
    ↓
Step 6: 项目 harness 检查
    读取 {owner}/{repo}/AGENTS.md
    读取 {owner}/{repo}/.harness/working-boundaries.md
    ↓
Step 7: 重复检测
    搜索已 processed issues 中标题/正文相似者
    → 相似 → close (duplicate)
    ↓
Step 8: 输出决策
```

## 决策输出

| 决策 | 条件 | 返回 |
|------|------|------|
| `ready` | 标题清晰、有正文、不是 question | `("ready", branch_name)` |
| `needs-info` | 模糊标题 或 正文不足 | `("needs-info", [questions])` |
| `skip` | 重复、invalid | `("skip", reason)` |

## Branch 命名规则

```
feat/issue-{issue_number}-{slugified_title}
```

例：`feat/issue-1-zuo-ce-lie-biao-de-ming-cheng`

## 追问问题模板（当 needs-info 时）

```python
vague_patterns = ["重构一下", "优化一下", "看看", "处理下", "搞一下", "改改", "看下"]
is_vague = len(title) < 10 or any(p in title for p in vague_patterns)
has_body = len(body) > 20

if is_vague and not has_body:
    questions = [
        "具体是哪个文件/哪个功能？",
        "期望改成什么样？",
        "有什么验收标准？",
    ]
```

## 注意事项

- **不要仅凭标题做 dispatch 决策**。模糊标题 + 无正文是最高风险组合。
- Issue 类型判断：读 body 第一行或标题关键词（"bug"、"feature"、"question"、"怎么"）
- 追问应该**具体**，不要用"请提供更多信息"这种废话

## 与 Poller 的接口

Poller 的 `check_intake()` 函数目前用 Python 实现了简化版。
升级路径：poller 调用 `hermes chat --skill intake` 替代本地 Python 逻辑。

## 示例

**输入**：Issue #1, title="左侧列表的名称。", body=空
**判断**：`needs-info`
**追问**：
1. 具体是哪个文件/哪个功能？
2. 期望改成什么样？
3. 有什么验收标准？

---

**输入**：Issue #2, title="增加别名功能", body="希望左侧列表能支持自定义名称，类似别名的概念，便于记忆和搜索"
**判断**：`ready`
**Branch**：`feat/issue-2-zeng-jia-bie-ming-gong-neng`
