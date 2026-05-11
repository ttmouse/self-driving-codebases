# Self-Driving Codebases

> Hermes 主控的多 Agent 自动化研发流水线

## 目标

让 Hermes 作为主控，串联 **Gitea 工单 → 任务拆解 → AI执行 → 验证** 的完整流程，实现自动化闭环。

## 架构

```
Hermes（主控）
├── 定时触发（每分钟检查一次）
├── 扫描层（读取 Gitea 工单状态）
├── 推理层（Skill 执行）
│   ├── intake判断（判断工单能不能执行）
│   ├── Task Rewrite（生成任务清单）
│   └── evaluation（验证结果）
└── 执行层（派给 OpenCode AI 去执行）

Python 脚本（定时任务）
├── Gitea API 调用
├── 状态文件读写
└── 工单状态更新
```

## 推进步骤

- [x] 第一步：任务拆解单独跑通（用 WEB-share #1 验证）
- [x] 第二步：第一层过滤优化（只查有工单的项目）
- [ ] 第三步：集成测试（完整流程跑通）

## 核心文件

| 文件 | 说明 |
|------|------|
| `scripts/gitea_issue_poller.py` | 工单轮询脚本 |
| `docs/架构设计.md` | 架构文档 |

## 项目学习

项目学习已存到 Nowledge Mem（id: 05d9bfaa）。