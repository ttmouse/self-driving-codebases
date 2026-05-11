# Docs/Agents — Agent 上下文层

> generated_by: init-deep
> generated_at: 2026-05-11

## 概述

此元项目的 Agent 面向文档。

## 文件

| 文件 | 用途 |
|------|------|
| `domain.md` | 此项目的多上下文布局 |
| `harness-principles.md` | AI-first / contract-first 原则（输出的事实来源） |
| `issue-tracker.md` | Issue 追踪器配置 |
| `triage-labels.md` | Matt Pocock triage 标签词汇 |

## 核心原则（来自 harness-principles.md）

- **AI-first**: 阶段产物首先给下一个 AI agent 消费，人类阅读只是辅助
- **Contract-first**: 阶段输出 = 结构化 JSON/YAML 契约，不是 Markdown 叙事
- **Minimal handoff**: 只把下一阶段必须消费的字段放进主输出
- **Structured source of truth**: 如果自然语言与结构化输出冲突，以结构化输出为准
- **Machine-parseable**: 优先使用 JSON，YAML 必须通过解析校验
- **Evidence-linked decisions**: 每个决策必须引用 `evidence_refs`
- **Side-effect separation**: 区分本地报告与外部（Gitea/state/OpenCode）副作用

## 备注

- 这些文件定义 agent 应该如何行为，不是实现细节
- `harness-principles.md` 是最关键的 — 被 AGENTS.md 的 Entry Rule 引用
