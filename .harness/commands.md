# Harness Commands

> Meta 项目（Hermes 主控流水线），不是被管理的代码库。
> generated_by: harness-context-engine
> generated_at: 2026-05-11
> confidence: high

## Poller Operations

| Purpose | Command | Source | Status |
|---------|---------|--------|--------|
| Run poller | `python3 scripts/gitea_issue_poller.py` | AGENTS.md | verified |
| Check state | `cat ~/.hermes/cron/gitea_issue_poller_state.json` | AGENTS.md | verified |

## Stage Scripts

| Stage | Script | Purpose | Status |
|-------|--------|---------|--------|
| 1 | `python3 scripts/stage1_discovery.py` | 工单发现验证，生成含 JSON `structured_output` 的审计文件 | verified |
| 2-9 | (not implemented) | - | - |

## Project Scan (harness-context-engine)

| Purpose | Command | Source | Status |
|---------|---------|--------|--------|
| Scan project | `python3 /Users/douba/.hermes/skills/harness-context-engine/scripts/scan_project.py {path}` | SKILL.md | verified |
| Validate context map | `python3 /Users/douba/.hermes/skills/harness-context-engine/scripts/validate_context_map.py {path}` | SKILL.md | verified |
| Check commands | `python3 /Users/douba/.hermes/skills/harness-context-engine/scripts/check_commands.py {harness} {project}` | SKILL.md | verified |

## Skill Operations

| Purpose | Command | Source | Status |
|---------|---------|--------|--------|
| Task rewrite | `skills/task-rewrite.md` | CONTEXT-MAP.md | verified |
| Evaluation | `skills/evaluation.md` | CONTEXT-MAP.md | verified |

## Sensitive Operations

| Item | Location | Risk | Recommended Action |
|------|----------|------|-------------------|
| Gitea Token | `stage1_discovery.py:19` | 硬编码在源码 | 迁移至环境变量 `GITEA_TOKEN` |
| Gitea Token | `gitea_issue_poller.py:31` | 硬编码在源码 | 迁移至环境变量 `GITEA_TOKEN` |
| State File | `~/.hermes/cron/gitea_issue_poller_state.json` | 不要手动编辑 | 使用 poller 命令只读 |

## Performance Notes

| Operation | Current | Issue | Recommendation |
|-----------|---------|-------|----------------|
| stage1 API calls | 串行 curl | 26 repos 时慢 | 未来用 ThreadPoolExecutor 并发 |

## Verification Commands

```bash
# 检查报告是否生成
ls -la tests/阶段一-工单发现报告-*.md

# 检查脚本语法
python3 -m py_compile scripts/stage1_discovery.py

# 运行阶段一
python3 scripts/stage1_discovery.py

# 验证阶段一 structured_output 可解析
python3 - <<'PY'
import json, pathlib, re
p = sorted(pathlib.Path("tests").glob("阶段一-工单发现报告-*.md"))[-1]
m = re.search(r"```json\n(.*?)\n```", p.read_text(), re.S)
assert m, "missing json block"
data = json.loads(m.group(1))
assert "structured_output" in data
assert data["structured_output"]["outputs"]["discovered_issues"]
print("ok", p)
PY

# 验证 harness 结构
python3 /Users/douba/.hermes/skills/harness-context-engine/scripts/validate_context_map.py /Users/douba/Projects/self-driving-codebases
```
