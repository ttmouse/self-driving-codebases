# Self-Driving Codebases

> Hermes 主控的多 Agent 自动化研发流水线

## 目标

让 Hermes 作为主控 Agent，串联 Gitea Issue → Task Rewrite → OpenCode 执行 → Evaluation 的完整流程，实现真正的自动化闭环。

## 架构

```
Hermes（主控）
├── 心跳触发（cron job）
├── 扫描层（读取 Gitea Issue 状态）
├── 推理层（Skill 执行）
│   ├── intake判断
│   ├── Task Rewrite（生成 tasks.md）
│   └── evaluation（验证结果）
└── 执行层（dispatch OpenCode 子 Agent）

Python Poller（传感器）
├── Gitea API 调用
├── 状态文件读写
└── Issue 状态更新
```

## 核心参考

- Cursor 多 Agent 编排经验：参考/cursor_self_driving_codebases.md

## 推进步骤

- [ ] 第一步：Task Rewrite 单独跑通（用 WEB-share #1 验证）
- [ ] 第二步：Task Rewrite Skill 化
- [ ] 第三步：接入 poller 状态文件
- [ ] 第四步：evaluation Skill

## 目录结构

```
docs/           - 项目文档
scripts/        - 脚本
skills/         - Hermes Skills
tests/          - 测试用例
```
