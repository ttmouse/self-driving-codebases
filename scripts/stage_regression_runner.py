#!/usr/bin/env python3
"""
scripts/stage_regression_runner.py

Regression test runner for Hermes stages.
Uses fixture data by default, does not access real Gitea/State.

Usage:
    python scripts/stage_regression_runner.py --stage 1
    python scripts/stage_regression_runner.py --stage all
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
FIXTURES_DIR = PROJECT_DIR / "tests" / "fixtures"
REPORTS_DIR = PROJECT_DIR / "tests" / "reports"

sys.path.insert(0, str(SCRIPT_DIR))
from validate_stage_output import validate, load_structured_output


STAGE_NAMES = {
    1: "工单发现验证",
    2: "队列规划验证",
    3: "任务类型判断",
    4: "范围确认",
    5: "任务合约生成",
    6: "执行派发",
    7: "执行交接",
    8: "阶段验收",
    9: "后续任务或关闭"
}


def load_fixture(stage: int) -> dict:
    """Load fixture JSON for given stage."""
    fixture_path = FIXTURES_DIR / f"stage{stage}_fixture.json"
    if not fixture_path.exists():
        raise FileNotFoundError(f"Fixture not found: {fixture_path}")
    return json.loads(fixture_path.read_text(encoding="utf-8"))


def run_stage1_with_fixture(fixture: dict) -> dict:
    """
    Simulate stage 1 discovery using fixture data.
    Returns structured_output based on fixture inputs.
    """
    inputs = fixture["inputs"]
    gitea_repos = inputs["gitea_repos"]
    gitea_issues = inputs["gitea_issues"]
    gitea_branches = inputs["gitea_branches"]
    state = inputs["state"]

    now = datetime.now(timezone.utc)
    time_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    run_ts = now.strftime("%Y%m%d%H%M%S")
    run_id = f"fixture-discovery-{run_ts}"
    stage_attempt_id = f"{run_id}-s1-a1"

    processed = state.get("processed", {})
    claimed = state.get("claimed", {})

    discovered_issues = []
    processed_count = 0
    claimed_count = 0
    new_count = 0
    abnormal_count = 0

    for repo_info in gitea_repos:
        owner = repo_info["owner"]
        repo_name = repo_info["name"]
        repo_key = f"{owner}/{repo_name}"

        issues = gitea_issues.get(repo_key, [])
        branches = gitea_branches.get(repo_key, [])

        for issue in issues:
            issue_num = issue["number"]
            title = issue["title"]

            if repo_name in processed and issue_num in processed[repo_name]:
                pipeline_state = "processed"
                reason = "in_state_processed"
                processed_count += 1
            elif str(issue_num) in claimed and claimed[str(issue_num)].get("repo") == repo_name:
                branch = claimed[str(issue_num)].get("branch", "")
                if branch and branch not in branches:
                    pipeline_state = "abnormal"
                    reason = f"claimed_but_branch_missing: branch={branch}"
                    abnormal_count += 1
                else:
                    pipeline_state = "claimed"
                    reason = "in_state_claimed"
                    claimed_count += 1
            else:
                pipeline_state = "new"
                reason = "not_in_processed_or_claimed"
                new_count += 1

            discovered_issues.append({
                "owner": owner,
                "repo": repo_name,
                "issue_number": issue_num,
                "title": title,
                "gitea_state": issue.get("state", "open"),
                "pipeline_state": pipeline_state,
                "reason": reason
            })

    repos_with_open = sum(1 for r in gitea_repos if r["open_issues_count"] > 0)
    open_issues_count = sum(len(issues) for issues in gitea_issues.values())

    queue_view = {}
    for d in discovered_issues:
        if d["pipeline_state"] == "new":
            queue_view.setdefault(d["repo"], []).append(d["issue_number"])

    queue_view_list = []
    for repo_name, nums in sorted(queue_view.items()):
        owner = next((d["owner"] for d in discovered_issues if d["repo"] == repo_name), "")
        queue_view_list.append({
            "owner": owner,
            "repo": repo_name,
            "issue_numbers": sorted(nums)
        })

    state_anomalies = []
    for d in discovered_issues:
        if d["pipeline_state"] == "abnormal":
            state_anomalies.append({
                "type": "claimed_branch_missing",
                "owner": d["owner"],
                "repo": d["repo"],
                "issue_number": d["issue_number"],
                "detail": d["reason"]
            })

    structured = {
        "structured_output": {
            "run_id": run_id,
            "stage_attempt_id": stage_attempt_id,
            "stage": 1,
            "stage_name": "工单发现验证",
            "status": "pass",
            "generated_at": time_str,
            "attempt": 1,
            "policy_versions": {
                "lifecycle_doc": "docs/任务生命周期.md",
                "stage_guide": "docs/阶段执行指南.md",
                "architecture_doc": "docs/架构设计.md",
                "skill": None
            },
            "inputs": [
                {"name": "gitea_repos", "source": "fixture", "readonly": True, "evidence_ref": "input-repos"},
                {"name": "gitea_issues", "source": "fixture", "readonly": True, "evidence_ref": "input-issues"},
                {"name": "poller_state", "source": "fixture", "readonly": True, "evidence_ref": "input-state"}
            ],
            "evidence_refs": [
                {"ref": "input-repos", "kind": "structured_output", "source": "fixture", "readonly": True, "summary": "Gitea repos from fixture"},
                {"ref": "input-issues", "kind": "structured_output", "source": "fixture", "readonly": True, "summary": "Gitea issues from fixture"},
                {"ref": "input-state", "kind": "structured_output", "source": "fixture", "readonly": True, "summary": "State from fixture"}
            ],
            "outputs": {
                "repo_count": len(gitea_repos),
                "repos_with_open_issues_count": repos_with_open,
                "open_issues_count": open_issues_count,
                "processed_issues_count": processed_count,
                "claimed_issues_count": claimed_count,
                "new_issues_count": new_count,
                "abnormal_issues_count": abnormal_count,
                "repos": [
                    {
                        "owner": r["owner"],
                        "repo": r["name"],
                        "gitea_open_issues_count": r["open_issues_count"],
                        "fetched_open_issues_count": len(gitea_issues.get(f"{r['owner']}/{r['name']}", [])),
                        "count_matches": r["open_issues_count"] == len(gitea_issues.get(f"{r['owner']}/{r['name']}", []))
                    }
                    for r in gitea_repos if r["open_issues_count"] > 0
                ],
                "discovered_issues": discovered_issues,
                "queue_view": queue_view_list,
                "state_anomalies": state_anomalies
            },
            "decisions": [
                {
                    "decision": "discovery_complete",
                    "reason": f"all_{open_issues_count}_open_issues_classified",
                    "evidence_refs": ["input-repos", "input-issues", "input-state"],
                    "evidence_summary": [f"Every open issue has exactly one pipeline_state."]
                }
            ],
            "failure": None,
            "metrics": {
                "duration_seconds": 0.01,
                "commands_run": 0,
                "files_read": 0
            },
            "blockers": [],
            "side_effects": [],
            "external_side_effects": [
                {"kind": "none", "ref": None, "summary": "No external side effects."}
            ],
            "next_stage": "队列规划验证"
        }
    }

    return structured


def run_stage_test(stage: int) -> dict:
    """Run regression test for a single stage using fixture."""
    stage_name = STAGE_NAMES.get(stage, f"Stage {stage}")

    print(f"\n{'='*60}")
    print(f"Stage {stage}: {stage_name} - Fixture Regression Test")
    print('='*60)

    fixture_path = FIXTURES_DIR / f"stage{stage}_fixture.json"
    if not fixture_path.exists():
        return {
            "test_result": {
                "stage": stage,
                "stage_name": stage_name,
                "fixture": str(fixture_path),
                "status": "blocked",
                "checks": [],
                "failures": [{"type": "fixture_missing", "detail": f"Fixture not found: {fixture_path}"}],
                "total_checks": 0,
                "passed_checks": 0,
                "duration_seconds": 0,
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            },
            "structured_output": None
        }

    fixture = load_fixture(stage)

    start_time = time.time()

    if stage == 1:
        result = run_stage1_with_fixture(fixture)
        structured_output = result["structured_output"]
    else:
        return {
            "test_result": {
                "stage": stage,
                "stage_name": stage_name,
                "fixture": str(fixture_path),
                "status": "blocked",
                "checks": [],
                "failures": [{"type": "not_implemented", "detail": f"Stage {stage} fixture runner not implemented"}],
                "total_checks": 0,
                "passed_checks": 0,
                "duration_seconds": time.time() - start_time,
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            },
            "structured_output": None
        }

    duration = time.time() - start_time

    validation = validate(structured_output, stage)

    failures = []
    for check in validation["checks"]:
        if not check["passed"]:
            failures.append({"check": check["name"], "detail": check["detail"]})

    test_result = {
        "stage": stage,
        "stage_name": stage_name,
        "fixture": str(fixture_path),
        "status": validation["status"],
        "checks": validation["checks"],
        "failures": failures,
        "total_checks": validation["total_checks"],
        "passed_checks": validation["passed_checks"],
        "duration_seconds": round(duration, 3),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    }

    return {
        "test_result": test_result,
        "structured_output": structured_output
    }


def save_result(result: dict, stage: int) -> Path:
    """Save test result to reports directory."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    filename = f"stage{stage}_result_{timestamp}.json"
    filepath = REPORTS_DIR / filename
    filepath.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return filepath


def main():
    args = sys.argv[1:]

    if "--stage" not in args:
        print("Usage: python scripts/stage_regression_runner.py --stage <num|all>")
        sys.exit(1)

    try:
        stage_idx = args.index("--stage")
        stage_arg = args[stage_idx + 1]
    except (IndexError, ValueError):
        print("Usage: python scripts/stage_regression_runner.py --stage <num|all>")
        sys.exit(1)

    if stage_arg == "all":
        stages = list(range(1, 10))
    else:
        try:
            stages = [int(stage_arg)]
        except ValueError:
            print(f"Invalid stage: {stage_arg}")
            sys.exit(1)

    results = {}
    all_passed = True

    for stage in stages:
        if stage not in STAGE_NAMES:
            print(f"Unknown stage: {stage}")
            continue

        result = run_stage_test(stage)
        results[stage] = result

        status = result["test_result"]["status"]
        if status != "pass":
            all_passed = False

        filepath = save_result(result, stage)
        print(f"Result saved to: {filepath}")

    print(f"\n{'='*60}")
    print("Regression Test Summary")
    print('='*60)

    for stage, result in results.items():
        tr = result["test_result"]
        icon = "PASS" if tr["status"] == "pass" else "FAIL"
        print(f"  Stage {stage}: {icon} ({tr['passed_checks']}/{tr['total_checks']} checks)")

    if all_passed:
        print(f"\n<promise>ALL_TESTS_PASSED</promise>")
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()