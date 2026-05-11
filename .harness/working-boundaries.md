# Working Boundaries

> generated_by: harness-context-engine
> generated_at: 2026-05-11
> confidence: high

## Absolute Non-negotiable (不要修改)

| File/Directory | Reason | Source |
|---------------|--------|--------|
| `scripts/gitea_issue_poller.py` | 执行器，稳定 | AGENTS.md:26 |
| `~/.hermes/cron/gitea_issue_poller_state.json` | State文件，手动编辑会破坏状态机 | AGENTS.md:28 |

## Risk Areas

### Security Risks

| Item | Location | Risk Level | Recommendation |
|------|----------|------------|----------------|
| Gitea Token 硬编码 | `stage1_discovery.py:19` | HIGH | 迁移到环境变量 `GITEA_TOKEN` |
| Gitea Token 硬编码 | `gitea_issue_poller.py:31` | HIGH | 迁移到环境变量 `GITEA_TOKEN` |

### Code Quality Risks

| Item | Location | Risk Level | Recommendation |
|------|----------|------------|----------------|
| 阶段输出契约漂移 | `tests/阶段*.md` / `docs/阶段执行指南.md` | HIGH | 保持 AI-first / contract-first；实际产物优先 JSON |
| 报告膨胀 | `tests/阶段*.md` / 阶段脚本 | MEDIUM | 主输出只放下一阶段必需字段，审计材料放 `human_summary` |

### Data Consistency Risks

| Item | Location | Risk Level | Recommendation |
|------|----------|------------|----------------|
| 分支缓存 key 缺 owner | `stage1_discovery.py:171` | MEDIUM | 改用 `(owner, repo)` 元组 |
| claimed 判断缺 owner 校验 | `stage1_discovery.py:166` | MEDIUM | 添加 owner 检查 |
| yaml_anomalies 丢失异常 | `stage1_discovery.py:543-558` | MEDIUM | 补全所有异常类型序列化 |

## Change Rules

### Skills 修改

- Skills (`skills/*.md`) 是推理层
- 修改前必须确认逻辑等价
- 不确定时咨询 human

### 运行复盘

- 只能生成改进提案
- **不能**在业务 run 中直接改长期规则
- 改进提案需要 human review 后才能落地

### 阶段协议调整

- 修改前阅读 `docs/agents/harness-principles.md`
- 遵循 AI-first / Contract-first 原则
- 结构化输出优先于自然语言
- 实际阶段产物优先输出 JSON；YAML 只可作为文档字段契约或经过解析校验的替代格式
- 不要把 Markdown 报告正文设计成下游 agent 的输入

## Boundary Violations (will fail)

| Violation | Consequence |
|-----------|-------------|
| 修改 `gitea_issue_poller.py` | 破坏 poller 稳定性 |
| 手动编辑 state 文件 | 破坏状态机一致性 |
| 在业务 run 中改长期规则 | 违反复盘协议 |
| 跳过 Evaluate 直接部署 | 可能引入未验证变更 |

## File Permissions

| File | Read | Write | Delete |
|------|------|-------|--------|
| `scripts/*.py` | all | human only | human only |
| `.harness/*` | all | human only | human only |
| `docs/*` | all | human only | human only |
| `tests/*` | all | poller (append) | human only |
| `~/.hermes/cron/gitea_issue_poller_state.json` | all | **NEVER** | **NEVER** |
