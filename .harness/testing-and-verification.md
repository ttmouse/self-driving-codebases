# Testing and Verification

> generated_by: harness-context-engine
> generated_at: 2026-05-11
> updated_at: 2026-05-11
> confidence: high

## Stage Scripts Verification

| Stage | Script | Regression Test | Status |
|-------|--------|-----------------|--------|
| 1 | `stage1_discovery.py` | ✅ `python tests/run_stage.py 1` | PASS (6/6 checks) |
| 2 | simulated in runner | ✅ `python tests/run_stage.py 2 --check` | PASS (9/9 checks) |
| 3 | simulated in runner | ✅ `python tests/run_stage.py 3 --check` | PASS (8/8 checks) |
| 4 | simulated in runner | ✅ `python tests/run_stage.py 4 --check` | PASS (9/9 checks) |
| 5 | simulated in runner | ✅ `python tests/run_stage.py 5 --check` | PASS (12/12 checks) |
| 6-9 | (not implemented) | ❌ blocked (missing fixture / runner) | - |

## Regression Test Infrastructure

| Component | Path | Status |
|-----------|------|--------|
| Unified entry | `tests/run_stage.py` | ✅ operational |
| Regression runner | `scripts/stage_regression_runner.py` | ✅ operational |
| Output validator | `scripts/validate_stage_output.py` | ✅ operational |
| Stage 1 fixture | `tests/fixtures/stage1_fixture.json` | ✅ exists |
| Test results | `tests/reports/stage{N}_result_*.json` | ✅ generated |
| Test protocol | `docs/阶段回归测试.md` | ✅ official |

### Run Commands

```bash
# Single stage regression test. This is the current verification standard.
python tests/run_stage.py <stage> --check

# Do not use all as the current acceptance gate.
# It is reserved for future aggregate regression after stages 1-9 are implemented.

# With Ralph Loop
/ralph-loop "python tests/run_stage.py <stage> --check" --max-iterations=15
```

## Known Bugs

当前没有记录中的阻塞级阶段一脚本 bug。后续发现问题时，必须同时记录：

- 复现命令
- 失败阶段
- 失败分类
- 影响的结构化字段
- 修复后的验证命令

## Verification Test Cases

### Test 1: 语法检查

```bash
python3 -m py_compile scripts/stage1_discovery.py
# Expected: 无输出（成功）
```

### Test 2: 阶段一运行

```bash
cd /Users/douba/Projects/self-driving-codebases
python3 scripts/stage1_discovery.py
# Expected: 生成报告，status: pass
```

### Test 3: 结构化输出检查

输出应包含可解析 JSON `structured_output`，至少检查：
- `outputs.discovered_issues`
- `outputs.queue_view`
- `outputs.state_anomalies`
- `decisions`
- `evidence_refs`
- `external_side_effects`

### Test 4: 异常状态检测

已知异常（来自 2026-05-11 报告）：
- WEB-share #1: `claimed_but_branch_missing` - 分支 `feat/issue-1-issue-f8c8d6` 不存在
- pm2-swift #2: `new` - 正常新issue

## Verification Checkpoints

- [x] stage1_discovery.py 语法检查通过
- [x] 阶段一输出生成成功
- [x] `structured_output` 可被 JSON 解析
- [x] 所有 open issues 被正确分类（processed/claimed/new/abnormal）
- [x] state_anomalies 正确填充（不只是 `[]`）
- [x] blockers 正确识别 stale claim
- [x] Regression test infrastructure operational
- [x] Stage 2 fixture + runner implementation
- [x] Stage 3 fixture + runner implementation
- [x] Stage 4 fixture + runner implementation
- [x] Stage 5 fixture + runner implementation
- [ ] Stage 6-9 fixture + runner implementation

## Regression Prevention

修复 bug 后，必须验证：
1. `processed` 状态的 issue 能被正确识别
2. 输出生成不抛出 NameError
3. `decisions` 和 `blockers` 部分正确填充
