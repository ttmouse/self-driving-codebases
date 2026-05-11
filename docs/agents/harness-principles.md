# Harness Principles

这些原则约束本项目所有阶段文档、脚本、skill 和自动化代理行为。

## 核心优先级

```text
AI agent 可稳定执行
  >
结构化阶段交接
  >
人类可读说明
```

## 非协商原则

1. **AI-first**
   阶段产物首先给下一个 AI agent 消费。人类阅读只是辅助和审计。

2. **Contract-first**
   每个阶段的主产物是 `structured_output`，不是 Markdown 报告。

3. **Minimal handoff**
   主输出只包含下一阶段必须消费的字段。调试信息、长附录、完整列表默认不进入主输出。

4. **Structured source of truth**
   如果自然语言说明和结构化输出冲突，以结构化输出为准，并将阶段标记为 `blocked`。

5. **Machine-parseable**
   结构化输出必须能被标准库解析。Python 脚本优先输出 JSON；若输出 YAML，必须做解析校验。
   阶段协议文档可以用 YAML-like 形式表达字段契约，但实际阶段产物优先落盘为 JSON。

6. **Evidence-linked decisions**
   所有关键决策必须引用 `evidence_refs`。不允许只有自然语言理由。

7. **Side-effect separation**
   区分本地输出副作用和外部副作用：
   - `side_effects`: 本地报告、日志、输出文件等。
   - `external_side_effects`: Gitea、state、branch、OpenCode、label、comment、close 等。

8. **No report bloat**
   不为了“看起来完整”生成大报告。审计信息放 `human_summary`，调试信息放 `debug_appendix`。
   “报告”不能成为下一阶段的默认输入；下一阶段只消费结构化输出。

9. **Replayable**
   后续 agent 必须能通过 `run_id`、`stage_attempt_id`、`inputs`、`evidence_refs`、`decisions` 还原阶段判断。

10. **No silent repair**
    后续阶段发现前序输出缺字段或证据不足时，不能静默补设事实，必须标记 `blocked` 或记录重新取证原因。

## 阶段产物结构

每个阶段的输出按三层组织：

```text
structured_output  # 主产物，给下一阶段 agent
human_summary      # 可选，给初期人工审计
debug_appendix     # 可选，给问题定位
```

下一阶段默认只读取 `structured_output.outputs`，除非本阶段协议明确允许读取审计或调试材料。
