# Scripts — Pipeline Execution Engine

> Meta project core: Python scripts that scan, classify, and dispatch Gitea issues.
> generated_by: init-deep
> generated_at: 2026-05-11

## Structure

```
scripts/
├── gitea_issue_poller.py     # Cron-triggered dispatcher (55KB)
├── stage1_discovery.py        # Stage 1 verification (37KB)
├── validate_stage_output.py    # Shared validator (8KB) — imported
└── stage_regression_runner.py # Regression runner (13KB)
```

## Scripts

| Script | Role | Entry | Lines |
|--------|------|-------|-------|
| `gitea_issue_poller.py` | Cron dispatcher, harness bootstrap | `python3 scripts/gitea_issue_poller.py` | 55KB |
| `stage1_discovery.py` | Read-only issue scanner | `python3 scripts/stage1_discovery.py` | 37KB |
| `validate_stage_output.py` | **Shared lib** (imported) | — | 8KB |
| `stage_regression_runner.py` | Regression tests | `python3 scripts/stage_regression_runner.py` | 13KB |

## Interdependencies

```
gitea_issue_poller.py  ← standalone (cron)
stage1_discovery.py     ← standalone
stage_regression_runner.py ← imports validate_stage_output.py
validate_stage_output.py    ← imported by stage_regression_runner
```

**Gap**: No shared Gitea client module. `gitea_get/post/patch` duplicated in `gitea_issue_poller.py` and `stage1_discovery.py`.

## Key Symbols

| Symbol | Type | Location | Refs | Note |
|--------|------|----------|------|------|
| `gitea_get` | function | poller.py, stage1 | 2 | Duplicated — should be shared |
| `classify_issue` | function | stage1_discovery.py | 1 | Core classification logic |
| `validate` | function | validate_stage_output.py | 1 | Main entry for validation |
| `dispatch_opencode` | function | poller.py | 1 | Dispatches to OpenCode agent |
| `check_harness_quality` | function | poller.py | 1 | Harness完整性检查 |

## Conventions

- **Python 3 only** — standard library, no external deps
- **4-space indent** — enforced in lint
- **snake_case** functions/variables, **PascalCase** classes
- **120 char** line length max
- **Shebang** `#!/usr/bin/env python3` on entry scripts
- **State file**: `~/.hermes/cron/gitea_issue_poller_state.json` — read by poller (write), stage1 (read)

## Anti-Patterns

- `gitea_issue_poller.py` — **do not modify** (stable execution engine)
- Do not add external dependencies to any script
- Do not call `gitea_issue_poller.py` from other scripts (standalone cron target)
- Do not commit tokens — `GITEA_TOKEN` hardcoded in both poller and stage1

## Notes

- `validate_stage_output.py` is the only shared library — imported by `stage_regression_runner.py`
- All scripts use `subprocess.run(["curl", ...])` for Gitea API — no `requests` library
- State file is JSON with keys: `processed`, `claimed`, `bootstrapped`, `last_run`
