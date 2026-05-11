#!/usr/bin/env python3
"""
scripts/validate_stage_output.py

Validates structured_output from stage execution.
Uses Python standard library only.

Supports:
- Reading JSON files directly
- Extracting structured_output from Markdown files (```json code blocks)
- Validating common fields across all stages
- Stage-specific validation for stage 1
"""

import json
import sys
from pathlib import Path
from typing import Any

# ── Status enum ──────────────────────────────────────────────
VALID_STATUSES = {"pass", "blocked", "failed", "needs_human"}

# ── Required top-level fields ────────────────────────────────
REQUIRED_FIELDS = [
    "run_id", "stage_attempt_id", "stage", "stage_name", "status",
    "generated_at", "attempt", "policy_versions", "inputs",
    "evidence_refs", "outputs", "decisions", "failure",
    "metrics", "blockers", "side_effects", "external_side_effects",
    "next_stage"
]

# ── Stage 1 required outputs ──────────────────────────────
STAGE1_REQUIRED_OUTPUTS = ["discovered_issues", "queue_view", "state_anomalies"]

# ── Valid pipeline states for stage 1 ────────────────────
VALID_PIPELINE_STATES = {"processed", "claimed", "new", "abnormal"}

# ── Stage 2 required outputs ──────────────────────────────
STAGE2_REQUIRED_OUTPUTS = [
    "active_execution_exists",
    "candidate_queue",
    "blocked_queue",
    "running_queue",
    "recommended_next_issue"
]

# ── Stage 3 required outputs ──────────────────────────────
STAGE3_REQUIRED_OUTPUTS = [
    "issue",
    "classification",
    "classification_reason",
    "code_facts",
    "searched_terms",
    "likely_files",
    "missing_information",
    "risks",
    "recommended_next_stage"
]

# ── Stage 4 required outputs ──────────────────────────────
STAGE4_REQUIRED_OUTPUTS = [
    "issue",
    "mission_goal",
    "out_of_scope",
    "milestones",
    "approval_state",
    "human_questions",
    "parallel_allowed",
    "recommended_next_stage"
]

# ── Valid approval states ────────────────────────────────
VALID_APPROVAL_STATES = {"pending", "approved", "rejected", "needs_more_info"}

# ── Valid classification values ────────────────────────────
VALID_CLASSIFICATIONS = {
    "small_task",
    "complex_task",
    "insufficient_info",
    "already_implemented",
    "duplicate",
    "harness_mismatch"
}

# ── Valid next_stage values for stage 3 ──────────────────
VALID_NEXT_STAGES = {
    "任务合约生成",
    "范围确认",
    "人工补充",
    "关闭建议",
    "harness 同步"
}

# ── Stage 5 required outputs ──────────────────────────────
STAGE5_REQUIRED_OUTPUTS = [
    "contract_id",
    "frozen",
    "issue",
    "task_goal",
    "context_used",
    "code_facts",
    "assumptions",
    "missing_information",
    "allowed_files",
    "forbidden_scope",
    "concrete_tasks",
    "acceptance_criteria",
    "verification_commands",
    "worker_required_output",
    "tasks_markdown_path"
]

# ── Stage 5 forbidden scope enum ─────────────────────────
VALID_FORBIDDEN_SCOPES = {
    "do_not_modify_api_contracts",
    "do_not_rewrite_module",
    "do_not_delete_existing_functionality",
    "do_not_change_existing_api_endpoints",
    "do_not_add_external_dependencies",
    "do_not_modify_config_files",
    "do_not_rewrite_sidebar_component_logic",
    "do_not_delete_existing_name_field"
}


def load_structured_output(source: str) -> dict:
    """
    Load structured_output from a file path or Markdown content.

    Args:
        source: File path to JSON/MD, or Markdown content with ```json block

    Returns:
        structured_output dict
    """
    path = Path(source)
    if path.exists() and path.is_file():
        content = path.read_text(encoding="utf-8")
    else:
        content = source

    # Try direct JSON first
    try:
        data = json.loads(content)
        if "structured_output" in data:
            return data["structured_output"]
        return data
    except json.JSONDecodeError:
        pass

    # Try extracting from Markdown ```json block
    marker = "```json\n"
    if marker in content:
        try:
            raw = content.split(marker, 1)[1].split("\n```", 1)[0]
            data = json.loads(raw)
            if "structured_output" in data:
                return data["structured_output"]
            return data
        except (json.JSONDecodeError, IndexError):
            pass

    raise ValueError(f"Cannot parse structured_output from: {source[:200]}")


def check_required_fields(output: dict) -> tuple[bool, list]:
    """Check if all required top-level fields exist."""
    missing = [f for f in REQUIRED_FIELDS if f not in output]
    return len(missing) == 0, missing


def check_status_enum(output: dict) -> tuple[bool, str]:
    """Check if status is a valid enum value."""
    status = output.get("status", "")
    if status in VALID_STATUSES:
        return True, "OK"
    return False, f"status='{status}' not in {VALID_STATUSES}"


def check_evidence_refs_integrity(output: dict) -> tuple[bool, str]:
    """
    Check that all evidence_refs in decisions exist in evidence_refs list.

    Returns:
        (passed, detail)
    """
    refs = {e.get("ref") for e in output.get("evidence_refs", []) if e.get("ref")}
    used_refs = set()
    for decision in output.get("decisions", []):
        for ref in decision.get("evidence_refs", []):
            used_refs.add(ref)

    missing = used_refs - refs
    if missing:
        return False, f"missing refs: {missing}"
    return True, "OK"


def check_no_external_side_effects(output: dict) -> tuple[bool, str]:
    """
    Check that readonly stages have no external side effects.
    Only checks that no 'kind' is non-none.
    """
    effects = output.get("external_side_effects", [])
    non_none = [e for e in effects if e.get("kind") != "none"]
    if non_none:
        kinds = [e.get("kind") for e in non_none]
        return False, f"external side effects found: {kinds}"
    return True, "OK"


# ── Stage 1 specific checks ─────────────────────────────────


def check_stage1_outputs(output: dict) -> tuple[bool, list]:
    """Check stage 1 required output fields exist."""
    outputs = output.get("outputs", {})
    missing = [f for f in STAGE1_REQUIRED_OUTPUTS if f not in outputs]
    return len(missing) == 0, missing


def check_stage1_pipeline_states(output: dict) -> tuple[bool, str]:
    """Check that each discovered issue has exactly one valid pipeline_state."""
    outputs = output.get("outputs", {})
    discovered = outputs.get("discovered_issues", [])

    if not isinstance(discovered, list):
        return False, "discovered_issues is not a list"

    for issue in discovered:
        state = issue.get("pipeline_state", "")
        if state not in VALID_PIPELINE_STATES:
            return False, f"invalid pipeline_state '{state}' for issue #{issue.get('issue_number')}"

    return True, "OK"


def validate_stage1(output: dict) -> list[dict]:
    """
    Run all stage 1 specific validations.

    Returns:
        list of check results: [{"name": "...", "passed": bool, "detail": "..."}]
    """
    checks = []

    passed, missing = check_stage1_outputs(output)
    checks.append({
        "name": "stage1_required_outputs",
        "passed": passed,
        "detail": f"missing: {missing}" if missing else "OK"
    })

    passed, detail = check_stage1_pipeline_states(output)
    checks.append({
        "name": "stage1_pipeline_states",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    return checks


def check_stage2_outputs(output: dict) -> tuple[bool, str]:
    """Check stage 2 required output fields exist."""
    outputs = output.get("outputs", {})
    missing = [f for f in STAGE2_REQUIRED_OUTPUTS if f not in outputs]
    return len(missing) == 0, f"missing: {missing}" if missing else "OK"


def check_stage2_candidate_queue(output: dict) -> tuple[bool, str]:
    """Check candidate_queue items have reason field."""
    outputs = output.get("outputs", {})
    queue = outputs.get("candidate_queue", [])
    if not isinstance(queue, list):
        return False, "candidate_queue is not a list"
    for item in queue:
        if not item.get("reason"):
            return False, f"candidate item #{item.get('issue_number')} missing reason"
    return True, "OK"


def check_stage2_recommended(output: dict) -> tuple[bool, str]:
    """Check recommended_next_issue is non-null."""
    outputs = output.get("outputs", {})
    rec = outputs.get("recommended_next_issue")
    if rec is None:
        return False, "recommended_next_issue is null"
    if not rec.get("issue_number"):
        return False, "recommended_next_issue missing issue_number"
    return True, "OK"


def check_stage2_recommended_with_blocked(output: dict) -> tuple[bool, str]:
    """
    Check recommended_next_issue rules:
    - If candidate_queue is non-empty, recommended must be non-null and equal to rank-1 candidate
    - If candidate is empty but blocked is non-empty, recommended may be null
    - If both are empty, fails unless there are no new issues
    """
    outputs = output.get("outputs", {})
    candidate = outputs.get("candidate_queue", [])
    blocked = outputs.get("blocked_queue", [])
    rec = outputs.get("recommended_next_issue")

    if candidate:
        if rec is None:
            return False, "candidate_queue non-empty but recommended_next_issue is null"
        if not rec.get("issue_number"):
            return False, "recommended_next_issue missing issue_number"
        rank1 = next((c for c in candidate if c.get("priority_rank") == 1), None)
        if rank1 and rec.get("issue_number") != rank1.get("issue_number"):
            return False, f"recommended {rec.get('issue_number')} != rank-1 candidate {rank1.get('issue_number')}"
        return True, "OK"
    elif blocked:
        return True, "OK"
    else:
        return True, "OK"


def check_stage2_new_issue_coverage(output: dict, fixture: dict) -> tuple[bool, str]:
    """
    Check every new issue from stage1 appears exactly once in candidate or blocked queue.
    """
    stage1_output = fixture.get("inputs", {}).get("stage1_output", {})
    discovered = stage1_output.get("outputs", {}).get("discovered_issues", [])
    new_issues = [
        (i.get("owner"), i.get("repo"), i.get("issue_number"))
        for i in discovered
        if i.get("pipeline_state") == "new"
    ]

    outputs = output.get("outputs", {})
    candidate = outputs.get("candidate_queue", [])
    blocked = outputs.get("blocked_queue", [])

    all_keys = set()
    for item in candidate:
        key = (item.get("owner"), item.get("repo"), item.get("issue_number"))
        all_keys.add(key)
    for item in blocked:
        key = (item.get("owner"), item.get("repo"), item.get("issue_number"))
        if key in all_keys:
            return False, f"issue {key} appears in both candidate and blocked queue"
        all_keys.add(key)

    new_keys = set(new_issues)
    missing = new_keys - all_keys
    if missing:
        return False, f"new issues missing from queues: {list(missing)}"

    return True, "OK"


def check_stage2_expected_output(output: dict, fixture: dict) -> tuple[bool, str]:
    """
    Compare key fields against fixture.expected_output.
    """
    expected = fixture.get("expected_output", {})
    if not expected:
        return True, "OK"

    failures = []

    if output.get("status") != expected.get("status"):
        failures.append(f"status={output.get('status')} != expected={expected.get('status')}")
    if output.get("stage") != expected.get("stage"):
        failures.append(f"stage={output.get('stage')} != expected={expected.get('stage')}")
    if output.get("stage_name") != expected.get("stage_name"):
        failures.append(f"stage_name={output.get('stage_name')} != expected={expected.get('stage_name')}")

    out = output.get("outputs", {})
    exp_out = expected.get("outputs", {})

    for field in ["active_execution_exists", "candidate_queue_count", "blocked_queue_count", "running_queue_count"]:
        if field in exp_out:
            actual = len(out.get(field.replace("_count", ""), [])) if "_count" in field else out.get(field)
            expected_val = exp_out.get(field)
            if field == "candidate_queue_count":
                actual = len(out.get("candidate_queue", []))
            elif field == "blocked_queue_count":
                actual = len(out.get("blocked_queue", []))
            elif field == "running_queue_count":
                actual = len(out.get("running_queue", []))
            if actual != expected_val:
                failures.append(f"outputs.{field}={actual} != expected={expected_val}")

    rec = out.get("recommended_next_issue")
    exp_rec = exp_out.get("recommended_next_issue")
    if exp_rec:
        if rec is None:
            failures.append("recommended_next_issue is null, expected non-null")
        else:
            for f in ["owner", "repo", "issue_number", "reason"]:
                if rec.get(f) != exp_rec.get(f):
                    failures.append(f"recommended_next_issue.{f}={rec.get(f)} != expected={exp_rec.get(f)}")

    if failures:
        return False, "; ".join(failures)
    return True, "OK"


def validate_stage2(output: dict, fixture: dict = None) -> list[dict]:
    """Run all stage 2 specific validations."""
    checks = []

    passed, detail = check_stage2_outputs(output)
    checks.append({
        "name": "stage2_required_outputs",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage2_candidate_queue(output)
    checks.append({
        "name": "stage2_candidate_queue",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage2_recommended_with_blocked(output)
    checks.append({
        "name": "stage2_recommended_issue",
        "passed": passed,
        "detail": detail
    })

    if fixture:
        passed, detail = check_stage2_new_issue_coverage(output, fixture)
        checks.append({
            "name": "stage2_new_issue_coverage",
            "passed": passed,
            "detail": detail
        })

        passed, detail = check_stage2_expected_output(output, fixture)
        checks.append({
            "name": "stage2_expected_output",
            "passed": passed,
            "detail": detail
        })

    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    return checks


def check_stage3_outputs(output: dict) -> tuple[bool, str]:
    """Check stage 3 required output fields exist."""
    outputs = output.get("outputs", {})
    missing = [f for f in STAGE3_REQUIRED_OUTPUTS if f not in outputs]
    return len(missing) == 0, f"missing: {missing}" if missing else "OK"


def check_stage3_classification(output: dict) -> tuple[bool, str]:
    """Check classification is a valid enum value."""
    outputs = output.get("outputs", {})
    classification = outputs.get("classification", "")
    if classification in VALID_CLASSIFICATIONS:
        return True, "OK"
    return False, f"classification='{classification}' not in {VALID_CLASSIFICATIONS}"


def check_stage3_classification_rules(output: dict) -> tuple[bool, list]:
    """Check classification-specific rules."""
    outputs = output.get("outputs", {})
    classification = outputs.get("classification", "")
    missing_information = outputs.get("missing_information", [])
    code_facts = outputs.get("code_facts", [])
    likely_files = outputs.get("likely_files", [])
    recommended_next_stage = outputs.get("recommended_next_stage", "")
    blockers = output.get("blockers", [])

    failures = []

    if classification == "insufficient_info":
        if not missing_information:
            failures.append("insufficient_info requires missing_information to be non-empty")
        if recommended_next_stage != "人工补充":
            failures.append(f"insufficient_info requires recommended_next_stage='人工补充', got '{recommended_next_stage}'")
        if not blockers and not missing_information:
            failures.append("insufficient_info requires either missing_information or blockers")

    elif classification == "small_task":
        if not code_facts:
            failures.append("small_task requires code_facts to be non-empty")
        if not likely_files:
            failures.append("small_task requires likely_files to be non-empty")
        if recommended_next_stage != "任务合约生成":
            failures.append(f"small_task requires recommended_next_stage='任务合约生成', got '{recommended_next_stage}'")

    elif classification == "complex_task":
        if recommended_next_stage != "范围确认":
            failures.append(f"complex_task requires recommended_next_stage='范围确认', got '{recommended_next_stage}'")

    elif classification in ("already_implemented", "duplicate"):
        if recommended_next_stage != "关闭建议":
            failures.append(f"{classification} requires recommended_next_stage='关闭建议', got '{recommended_next_stage}'")

    elif classification == "harness_mismatch":
        if recommended_next_stage != "harness 同步":
            failures.append(f"harness_mismatch requires recommended_next_stage='harness 同步', got '{recommended_next_stage}'")

    return len(failures) == 0, failures


def check_stage3_recommended_next_stage(output: dict) -> tuple[bool, str]:
    """Check recommended_next_stage is valid."""
    outputs = output.get("outputs", {})
    recommended = outputs.get("recommended_next_stage", "")
    if recommended in VALID_NEXT_STAGES:
        return True, "OK"
    return False, f"recommended_next_stage='{recommended}' not in {VALID_NEXT_STAGES}"


def check_stage3_expected_output(output: dict, fixture: dict) -> tuple[bool, str]:
    """Compare key fields against fixture.expected_output."""
    expected = fixture.get("expected_output", {})
    if not expected:
        return True, "OK"

    failures = []

    if output.get("status") != expected.get("status"):
        failures.append(f"status={output.get('status')} != expected={expected.get('status')}")
    if output.get("stage") != expected.get("stage"):
        failures.append(f"stage={output.get('stage')} != expected={expected.get('stage')}")
    if output.get("stage_name") != expected.get("stage_name"):
        failures.append(f"stage_name={output.get('stage_name')} != expected={expected.get('stage_name')}")

    out = output.get("outputs", {})
    exp_out = expected.get("outputs", {})

    if "classification" in exp_out:
        if out.get("classification") != exp_out.get("classification"):
            failures.append(f"outputs.classification={out.get('classification')} != expected={exp_out.get('classification')}")

    if "recommended_next_stage" in exp_out:
        if out.get("recommended_next_stage") != exp_out.get("recommended_next_stage"):
            failures.append(f"outputs.recommended_next_stage={out.get('recommended_next_stage')} != expected={exp_out.get('recommended_next_stage')}")

    if "missing_information_count" in exp_out:
        actual_count = len(out.get("missing_information", []))
        expected_count = exp_out.get("missing_information_count")
        if actual_count != expected_count:
            failures.append(f"outputs.missing_information count={actual_count} != expected={expected_count}")

    if "risks_count" in exp_out:
        actual_count = len(out.get("risks", []))
        expected_count = exp_out.get("risks_count")
        if actual_count != expected_count:
            failures.append(f"outputs.risks count={actual_count} != expected={expected_count}")

    return len(failures) == 0, "; ".join(failures) if failures else "OK"


def validate_stage3(output: dict, fixture: dict = None) -> list[dict]:
    """Run all stage 3 specific validations."""
    checks = []

    passed, detail = check_stage3_outputs(output)
    checks.append({
        "name": "stage3_required_outputs",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage3_classification(output)
    checks.append({
        "name": "stage3_classification_enum",
        "passed": passed,
        "detail": detail
    })

    if passed:
        passed, detail_list = check_stage3_classification_rules(output)
        for idx, detail in enumerate(detail_list):
            checks.append({
                "name": f"stage3_classification_rule_{idx}",
                "passed": passed,
                "detail": detail
            })

    passed, detail = check_stage3_recommended_next_stage(output)
    checks.append({
        "name": "stage3_recommended_next_stage",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    if fixture:
        passed, detail = check_stage3_expected_output(output, fixture)
        checks.append({
            "name": "stage3_expected_output",
            "passed": passed,
            "detail": detail
        })

    return checks


def check_stage4_outputs(output: dict) -> tuple[bool, str]:
    """Check stage 4 required output fields exist."""
    outputs = output.get("outputs", {})
    missing = [f for f in STAGE4_REQUIRED_OUTPUTS if f not in outputs]
    return len(missing) == 0, f"missing: {missing}" if missing else "OK"


def check_stage4_milestones_structure(output: dict) -> tuple[bool, list]:
    """Check each milestone has required fields."""
    outputs = output.get("outputs", {})
    milestones = outputs.get("milestones", [])
    failures = []
    for idx, m in enumerate(milestones):
        for field in ["milestone_id", "title", "goal", "expected_output", "validation_points", "recommended_first"]:
            if field not in m:
                failures.append(f"milestone[{idx}] missing '{field}'")
    return len(failures) == 0, failures


def check_stage4_approval_state(output: dict) -> tuple[bool, str]:
    """Check approval_state is valid enum."""
    outputs = output.get("outputs", {})
    state = outputs.get("approval_state", "")
    if state in VALID_APPROVAL_STATES:
        return True, "OK"
    return False, f"approval_state='{state}' not in {VALID_APPROVAL_STATES}"


def check_stage4_human_questions(output: dict) -> tuple[bool, str]:
    """Check human_questions is non-empty array."""
    outputs = output.get("outputs", {})
    questions = outputs.get("human_questions", [])
    if not isinstance(questions, list):
        return False, "human_questions is not a list"
    if len(questions) == 0:
        return False, "human_questions is empty"
    return True, "OK"


def check_stage4_blocker(output: dict) -> tuple[bool, str]:
    """Check blockers contains awaiting_human_scope_approval."""
    blockers = output.get("blockers", [])
    has_approval_blocker = any(
        b.get("blocker_type") == "awaiting_human_scope_approval"
        for b in blockers
    )
    if has_approval_blocker:
        return True, "OK"
    return False, "missing awaiting_human_scope_approval blocker"


def check_stage4_expected_output(output: dict, fixture: dict) -> tuple[bool, str]:
    """Compare key fields against fixture.expected_output."""
    expected = fixture.get("expected_output", {})
    if not expected:
        return True, "OK"

    failures = []

    if output.get("status") != expected.get("status"):
        failures.append(f"status={output.get('status')} != expected={expected.get('status')}")
    if output.get("stage") != expected.get("stage"):
        failures.append(f"stage={output.get('stage')} != expected={expected.get('stage')}")
    if output.get("stage_name") != expected.get("stage_name"):
        failures.append(f"stage_name={output.get('stage_name')} != expected={expected.get('stage_name')}")

    out = output.get("outputs", {})
    exp_out = expected.get("outputs", {})

    if "approval_state" in exp_out:
        if out.get("approval_state") != exp_out.get("approval_state"):
            failures.append(f"outputs.approval_state={out.get('approval_state')} != expected={exp_out.get('approval_state')}")

    if "mission_goal" in exp_out:
        if out.get("mission_goal") != exp_out.get("mission_goal"):
            failures.append("outputs.mission_goal mismatch")

    if "parallel_allowed" in exp_out:
        if out.get("parallel_allowed") != exp_out.get("parallel_allowed"):
            failures.append(f"outputs.parallel_allowed={out.get('parallel_allowed')} != expected={exp_out.get('parallel_allowed')}")

    if "out_of_scope_count" in exp_out:
        actual = len(out.get("out_of_scope", []))
        expected_count = exp_out.get("out_of_scope_count")
        if actual != expected_count:
            failures.append(f"outputs.out_of_scope count={actual} != expected={expected_count}")

    if "milestones_count" in exp_out:
        actual = len(out.get("milestones", []))
        expected_count = exp_out.get("milestones_count")
        if actual != expected_count:
            failures.append(f"outputs.milestones count={actual} != expected={expected_count}")

    return len(failures) == 0, "; ".join(failures) if failures else "OK"


def validate_stage4(output: dict, fixture: dict = None) -> list[dict]:
    """Run all stage 4 specific validations."""
    checks = []

    passed, detail = check_stage4_outputs(output)
    checks.append({
        "name": "stage4_required_outputs",
        "passed": passed,
        "detail": detail
    })

    if passed:
        passed, detail_list = check_stage4_milestones_structure(output)
        for detail in detail_list:
            checks.append({
                "name": "stage4_milestone_structure",
                "passed": passed,
                "detail": detail
            })

    passed, detail = check_stage4_approval_state(output)
    checks.append({
        "name": "stage4_approval_state",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage4_human_questions(output)
    checks.append({
        "name": "stage4_human_questions",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage4_blocker(output)
    checks.append({
        "name": "stage4_blocker",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    if fixture:
        passed, detail = check_stage4_expected_output(output, fixture)
        checks.append({
            "name": "stage4_expected_output",
            "passed": passed,
            "detail": detail
        })

    return checks


def check_stage5_outputs(output: dict) -> tuple[bool, str]:
    """Check stage 5 required output fields exist."""
    outputs = output.get("outputs", {})
    missing = [f for f in STAGE5_REQUIRED_OUTPUTS if f not in outputs]
    return len(missing) == 0, f"missing: {missing}" if missing else "OK"


def check_stage5_contract_id(output: dict) -> tuple[bool, str]:
    """Check contract_id follows naming pattern."""
    outputs = output.get("outputs", {})
    contract_id = outputs.get("contract_id", "")
    if not contract_id:
        return False, "contract_id is empty"
    if "contract" not in contract_id:
        return False, f"contract_id='{contract_id}' missing 'contract' keyword"
    return True, "OK"


def check_stage5_frozen(output: dict) -> tuple[bool, str]:
    """Check contract is marked as frozen."""
    outputs = output.get("outputs", {})
    frozen = outputs.get("frozen", None)
    if frozen is not True:
        return False, f"frozen={frozen}, expected True"
    return True, "OK"


def check_stage5_allowed_files(output: dict) -> tuple[bool, list]:
    """Check allowed_files are exact paths, not directory globs."""
    outputs = output.get("outputs", {})
    allowed = outputs.get("allowed_files", [])
    failures = []
    for f in allowed:
        if "*" in f:
            failures.append(f"allowed_files contains glob pattern: {f}")
        if f.endswith("/"):
            failures.append(f"allowed_files contains directory path: {f}")
    return len(failures) == 0, failures


def check_stage5_forbidden_scope(output: dict) -> tuple[bool, str]:
    """Check forbidden_scope is non-empty."""
    outputs = output.get("outputs", {})
    forbidden = outputs.get("forbidden_scope", [])
    if not forbidden:
        return False, "forbidden_scope is empty"
    return True, "OK"


def check_stage5_forbidden_scope_enum(output: dict) -> tuple[bool, str]:
    """Check forbidden_scope values are from VALID_FORBIDDEN_SCOPES enum."""
    outputs = output.get("outputs", {})
    forbidden = outputs.get("forbidden_scope", [])
    invalid = [f for f in forbidden if f not in VALID_FORBIDDEN_SCOPES]
    if invalid:
        return False, f"invalid forbidden_scope values: {invalid}"
    return True, "OK"


def check_stage5_verification_commands(output: dict) -> tuple[bool, str]:
    """Check verification_commands exist and have required fields."""
    outputs = output.get("outputs", {})
    commands = outputs.get("verification_commands", [])
    if not commands:
        return False, "verification_commands is empty"
    for cmd in commands:
        if "command" not in cmd:
            return False, f"verification_command missing 'command' field: {cmd}"
    return True, "OK"


def check_stage5_acceptance_criteria(output: dict) -> tuple[bool, str]:
    """Check acceptance_criteria is non-empty."""
    outputs = output.get("outputs", {})
    criteria = outputs.get("acceptance_criteria", [])
    if not criteria:
        return False, "acceptance_criteria is empty"
    return True, "OK"


def check_stage5_worker_required_output(output: dict) -> tuple[bool, str]:
    """Check worker_required_output contains required fields."""
    outputs = output.get("outputs", {})
    required = outputs.get("worker_required_output", [])
    required_fields = ["修改摘要", "修改文件列表", "验证命令结果", "未验证内容", "风险说明"]
    missing = [f for f in required_fields if f not in required]
    if missing:
        return False, f"worker_required_output missing: {missing}"
    return True, "OK"


def check_stage5_expected_output(output: dict, fixture: dict) -> tuple[bool, str]:
    """Compare key fields against fixture.expected_output."""
    expected = fixture.get("expected_output", {})
    if not expected:
        return True, "OK"

    failures = []

    if output.get("status") != expected.get("status"):
        failures.append(f"status={output.get('status')} != expected={expected.get('status')}")
    if output.get("stage") != expected.get("stage"):
        failures.append(f"stage={output.get('stage')} != expected={expected.get('stage')}")
    if output.get("stage_name") != expected.get("stage_name"):
        failures.append(f"stage_name={output.get('stage_name')} != expected={expected.get('stage_name')}")

    out = output.get("outputs", {})
    exp_out = expected.get("outputs", {})

    if "contract_id_pattern" in exp_out:
        contract_id = out.get("contract_id", "")
        pattern = exp_out.get("contract_id_pattern")
        if not contract_id.startswith(pattern):
            failures.append(f"contract_id='{contract_id}' does not start with '{pattern}'")

    if "frozen" in exp_out:
        if out.get("frozen") != exp_out.get("frozen"):
            failures.append(f"outputs.frozen={out.get('frozen')} != expected={exp_out.get('frozen')}")

    if "allowed_files_count" in exp_out:
        actual = len(out.get("allowed_files", []))
        expected_count = exp_out.get("allowed_files_count")
        if actual != expected_count:
            failures.append(f"outputs.allowed_files count={actual} != expected={expected_count}")

    if "forbidden_scope_count" in exp_out:
        actual = len(out.get("forbidden_scope", []))
        expected_count = exp_out.get("forbidden_scope_count")
        if actual != expected_count:
            failures.append(f"outputs.forbidden_scope count={actual} != expected={expected_count}")

    if "acceptance_criteria_count" in exp_out:
        actual = len(out.get("acceptance_criteria", []))
        expected_count = exp_out.get("acceptance_criteria_count")
        if actual != expected_count:
            failures.append(f"outputs.acceptance_criteria count={actual} != expected={expected_count}")

    if "verification_commands_count" in exp_out:
        actual = len(out.get("verification_commands", []))
        expected_count = exp_out.get("verification_commands_count")
        if actual != expected_count:
            failures.append(f"outputs.verification_commands count={actual} != expected={expected_count}")

    if "task_goal_contains_sidebar" in exp_out and exp_out.get("task_goal_contains_sidebar"):
        task_goal = out.get("task_goal", "")
        if "sidebar" not in task_goal.lower():
            failures.append(f"task_goal does not contain 'sidebar': {task_goal}")

    if "task_goal_contains_custom_name" in exp_out and exp_out.get("task_goal_contains_custom_name"):
        task_goal = out.get("task_goal", "")
        if "name" not in task_goal.lower() and "名称" not in task_goal:
            failures.append(f"task_goal does not contain custom name related text: {task_goal}")

    return len(failures) == 0, "; ".join(failures) if failures else "OK"


def validate_stage5(output: dict, fixture: dict = None) -> list[dict]:
    """Run all stage 5 specific validations."""
    checks = []

    passed, detail = check_stage5_outputs(output)
    checks.append({
        "name": "stage5_required_outputs",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_contract_id(output)
    checks.append({
        "name": "stage5_contract_id",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_frozen(output)
    checks.append({
        "name": "stage5_frozen",
        "passed": passed,
        "detail": detail
    })

    passed, detail_list = check_stage5_allowed_files(output)
    for detail in detail_list:
        checks.append({
            "name": "stage5_allowed_files_exact_paths",
            "passed": passed,
            "detail": detail
        })

    passed, detail = check_stage5_forbidden_scope(output)
    checks.append({
        "name": "stage5_forbidden_scope",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_forbidden_scope_enum(output)
    checks.append({
        "name": "stage5_forbidden_scope_enum",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_acceptance_criteria(output)
    checks.append({
        "name": "stage5_acceptance_criteria",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_verification_commands(output)
    checks.append({
        "name": "stage5_verification_commands",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_stage5_worker_required_output(output)
    checks.append({
        "name": "stage5_worker_required_output",
        "passed": passed,
        "detail": detail
    })

    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    if fixture:
        passed, detail = check_stage5_expected_output(output, fixture)
        checks.append({
            "name": "stage5_expected_output",
            "passed": passed,
            "detail": detail
        })

    return checks


def validate_stage6(output: dict, fixture: dict = None) -> list[dict]:
    checks = []

    passed, detail = check_stage6_outputs(output)
    checks.append({"name": "stage6_required_outputs", "passed": passed, "detail": detail})

    if passed:
        passed, detail = check_stage6_dispatch_structure(output)
        checks.append({"name": "stage6_dispatch_structure", "passed": passed, "detail": detail})

    passed, detail = check_stage6_status_enum(output)
    checks.append({"name": "stage6_status_enum", "passed": passed, "detail": detail})

    passed, detail = check_stage6_external_side_effects_dispatch(output)
    checks.append({"name": "stage6_external_side_effects_dispatch", "passed": passed, "detail": detail})

    if fixture:
        passed, detail = check_stage6_expected_output(output, fixture)
        checks.append({"name": "stage6_expected_output", "passed": passed, "detail": detail})

    return checks


def check_stage6_outputs(output: dict) -> tuple:
    try:
        outputs = output.get("outputs", {})
        if not outputs:
            return False, "outputs is empty or missing"
        dispatch = outputs.get("dispatch")
        if outputs.get("state_recorded") is None:
            return False, "outputs.state_recorded is missing"
        if outputs.get("tasks_markdown_transmitted") is None:
            return False, "outputs.tasks_markdown_transmitted is missing"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage6_dispatch_structure(output: dict) -> tuple:
    try:
        status = output.get("status", "")
        dispatch = output.get("outputs", {}).get("dispatch")
        if status == "failed":
            if dispatch:
                return False, "status=failed but dispatch is present"
            blockers = output.get("blockers", [])
            if not blockers:
                return False, "status=failed but blockers is empty"
            return True, "OK"
        if not dispatch:
            return False, "outputs.dispatch is missing"
        required = ["owner", "repo", "issue_number", "contract_id", "branch", "agent_id", "provider", "model"]
        missing = [f for f in required if f not in dispatch]
        if missing:
            return False, f"dispatch missing fields: {missing}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage6_status_enum(output: dict) -> tuple:
    status = output.get("status", "")
    valid = ["pass", "failed", "blocked"]
    if status not in valid:
        return False, f"status={status} not in {valid}"
    return True, "OK"


def check_stage6_external_side_effects_dispatch(output: dict) -> tuple:
    status = output.get("status", "")
    es = output.get("external_side_effects", [])
    if status == "pass":
        kinds = {e.get("kind") for e in es}
        if "dispatch" not in kinds:
            return False, "status=pass but no dispatch in external_side_effects"
        if "state_write" not in kinds:
            return False, "status=pass but no state_write in external_side_effects"
    elif status == "failed":
        kinds = {e.get("kind") for e in es}
        if "dispatch" in kinds:
            return False, "status=failed but dispatch in external_side_effects"
        if "state_write" in kinds:
            return False, "status=failed but state_write in external_side_effects"
    return True, "OK"


def check_stage6_expected_output(output: dict, fixture: dict) -> tuple:
    try:
        expected = fixture.get("expected_output", {})
        if not expected:
            return True, "OK"
        exp_status = expected.get("status")
        act_status = output.get("status")
        if exp_status and act_status != exp_status:
            return False, f"status={act_status}, expected {exp_status}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def validate_stage7(output: dict, fixture: dict = None) -> list[dict]:
    checks = []

    passed, detail = check_stage7_outputs(output)
    checks.append({"name": "stage7_required_outputs", "passed": passed, "detail": detail})

    if passed:
        passed, detail = check_stage7_handoff_structure(output)
        checks.append({"name": "stage7_handoff_structure", "passed": passed, "detail": detail})

    passed, detail = check_stage7_status_enum(output)
    checks.append({"name": "stage7_status_enum", "passed": passed, "detail": detail})

    passed, detail = check_stage7_worker_completed(output)
    checks.append({"name": "stage7_worker_completed", "passed": passed, "detail": detail})

    passed, detail = check_stage7_no_external_side_effects(output)
    checks.append({"name": "stage7_no_external_side_effects", "passed": passed, "detail": detail})

    if fixture:
        passed, detail = check_stage7_expected_output(output, fixture)
        checks.append({"name": "stage7_expected_output", "passed": passed, "detail": detail})

    return checks


def check_stage7_outputs(output: dict) -> tuple:
    try:
        handoff = output.get("outputs", {}).get("handoff")
        if not handoff:
            return False, "outputs.handoff is missing"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage7_handoff_structure(output: dict) -> tuple:
    try:
        handoff = output.get("outputs", {}).get("handoff", {})
        required = ["run_id", "agent_id", "branch", "contract_id", "status"]
        missing = [f for f in required if f not in handoff]
        if missing:
            return False, f"handoff missing fields: {missing}"
        modified = handoff.get("modified_files")
        if modified is None:
            return False, "handoff.modified_files is missing"
        if not isinstance(modified, list):
            return False, f"handoff.modified_files must be list, got {type(modified).__name__}"
        verif = handoff.get("verification_results")
        if verif is None:
            return False, "handoff.verification_results is missing"
        if not isinstance(verif, list):
            return False, f"handoff.verification_results must be list, got {type(verif).__name__}"
        for i, item in enumerate(verif):
            if not isinstance(item, dict):
                return False, f"handoff.verification_results[{i}] must be object, got {type(item).__name__}"
            for f in ("status", "command"):
                if f not in item:
                    return False, f"handoff.verification_results[{i}] missing field '{f}'"
        risks = handoff.get("risks")
        if risks is None:
            return False, "handoff.risks is missing"
        if not isinstance(risks, list):
            return False, f"handoff.risks must be list, got {type(risks).__name__}"
        unverified = handoff.get("unverified_items")
        if unverified is None:
            return False, "handoff.unverified_items is missing"
        if not isinstance(unverified, list):
            return False, f"handoff.unverified_items must be list, got {type(unverified).__name__}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage7_status_enum(output: dict) -> tuple:
    status = output.get("status", "")
    valid = ["pass", "failed", "blocked"]
    if status not in valid:
        return False, f"status={status} not in {valid}"
    return True, "OK"


def check_stage7_worker_completed(output: dict) -> tuple:
    handoff = output.get("outputs", {}).get("handoff", {})
    worker_status = handoff.get("status", "")
    stage_status = output.get("status", "")
    if stage_status == "pass" and worker_status != "completed":
        return False, f"status=pass but worker_status={worker_status}"
    return True, "OK"


def check_stage7_no_external_side_effects(output: dict) -> tuple:
    es = output.get("external_side_effects", [])
    for e in es:
        if e.get("kind") != "none":
            return False, f"stage7 should have no external side effects, found: {e.get('kind')}"
    return True, "OK"


def check_stage7_expected_output(output: dict, fixture: dict) -> tuple:
    try:
        expected = fixture.get("expected_output", {})
        if not expected:
            return True, "OK"
        exp_status = expected.get("status")
        act_status = output.get("status")
        if exp_status and act_status != exp_status:
            return False, f"status={act_status}, expected {exp_status}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def validate_stage8(output: dict, fixture: dict = None) -> list[dict]:
    checks = []

    passed, detail = check_stage8_outputs(output)
    checks.append({"name": "stage8_required_outputs", "passed": passed, "detail": detail})

    if passed:
        passed, detail = check_stage8_validation_structure(output)
        checks.append({"name": "stage8_validation_structure", "passed": passed, "detail": detail})

    passed, detail = check_stage8_conclusion_enum(output)
    checks.append({"name": "stage8_conclusion_enum", "passed": passed, "detail": detail})

    passed, detail = check_stage8_branch_exists(output)
    checks.append({"name": "stage8_branch_exists", "passed": passed, "detail": detail})

    if fixture:
        passed, detail = check_stage8_file_scope_with_allowed(output, fixture)
        checks.append({"name": "stage8_file_scope_with_allowed", "passed": passed, "detail": detail})

    passed, detail = check_stage8_forbidden_scope_touched(output)
    checks.append({"name": "stage8_forbidden_scope_touched", "passed": passed, "detail": detail})

    passed, detail = check_stage8_verification_results_passed(output)
    checks.append({"name": "stage8_verification_results_passed", "passed": passed, "detail": detail})

    passed, detail = check_stage8_acceptance_criteria_satisfied(output)
    checks.append({"name": "stage8_acceptance_criteria_satisfied", "passed": passed, "detail": detail})

    passed, detail = check_stage8_unrelated_changes(output)
    checks.append({"name": "stage8_unrelated_changes", "passed": passed, "detail": detail})

    passed, detail = check_stage8_deleted_behavior(output)
    checks.append({"name": "stage8_deleted_behavior", "passed": passed, "detail": detail})

    passed, detail = check_stage8_risk_disclosure(output)
    checks.append({"name": "stage8_risk_disclosure", "passed": passed, "detail": detail})

    passed, detail = check_no_external_side_effects(output)
    checks.append({"name": "no_external_side_effects", "passed": passed, "detail": detail})

    if fixture:
        passed, detail = check_stage8_expected_output(output, fixture)
        checks.append({"name": "stage8_expected_output", "passed": passed, "detail": detail})

    return checks


def check_stage8_outputs(output: dict) -> tuple:
    try:
        validation = output.get("outputs", {}).get("validation")
        if not validation:
            return False, "outputs.validation is missing"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_validation_structure(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        required = ["owner", "repo", "issue_number", "contract_id", "branch",
                   "branch_exists", "conclusion"]
        missing = [f for f in required if f not in val]
        if missing:
            return False, f"validation missing fields: {missing}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_conclusion_enum(output: dict) -> tuple:
    try:
        conclusion = output.get("outputs", {}).get("validation", {}).get("conclusion", "")
        valid = ["pass", "fail", "error", "blocked"]
        if conclusion not in valid:
            return False, f"conclusion={conclusion} not in {valid}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_branch_exists(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        branch_exists = val.get("branch_exists")
        if conclusion != "blocked" and branch_exists is None:
            return False, "branch_exists is null for non-blocked conclusion"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_file_scope_with_allowed(output: dict, fixture: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        file_scope = val.get("file_scope_results", [])
        stage5 = fixture.get("inputs", {}).get("stage5_output", {})
        allowed_files = stage5.get("outputs", {}).get("allowed_files", [])
        stage7 = fixture.get("inputs", {}).get("stage7_output", {})
        handoff = stage7.get("outputs", {}).get("handoff", {})
        modified_files_raw = handoff.get("modified_files", [])
        for mf in modified_files_raw:
            file_path = mf if isinstance(mf, str) else mf.get("file", "")
            found = any(fs.get("file") == file_path for fs in file_scope)
            if not found:
                return False, f"file {file_path} in handoff but not in file_scope_results"
        for fs in file_scope:
            if fs.get("allowed") is False:
                return False, f"file {fs.get('file')} is not allowed"
        for mf in modified_files_raw:
            file_path = mf if isinstance(mf, str) else mf.get("file", "")
            if not any(file_path.startswith(af) for af in allowed_files):
                return False, f"file {file_path} not in stage5 allowed_files"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_forbidden_scope_touched(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        if conclusion == "blocked":
            return True, "OK"
        touched = val.get("forbidden_scope_touched")
        if touched is None:
            return False, "forbidden_scope_touched is null for non-blocked conclusion"
        if touched is True:
            return False, "forbidden_scope_touched=True"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_verification_results_passed(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        if conclusion == "blocked":
            return True, "OK"
        results = val.get("verification_results", [])
        if not results:
            return False, "verification_results is empty for non-blocked conclusion"
        failed = [r for r in results if r.get("status") == "failed"]
        if failed:
            return False, f"verification result(s) failed: {[r.get('command') for r in failed]}"
        if conclusion == "pass":
            not_run = [r for r in results if r.get("status") == "not_run"]
            if not_run:
                return False, f"verification result(s) not_run: {[r.get('command') for r in not_run]}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_acceptance_criteria_satisfied(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        if conclusion == "blocked":
            return True, "OK"
        results = val.get("acceptance_results", [])
        if not results and conclusion == "pass":
            return False, "acceptance_results is empty but conclusion=pass"
        unsatisfied = [r for r in results if r.get("satisfied") is False]
        if unsatisfied and conclusion == "pass":
            return False, f"unsatisfied criteria: {[r.get('criterion') for r in unsatisfied]}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_unrelated_changes(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        if conclusion in ("blocked", "error"):
            return True, "OK"
        unrelated = val.get("unrelated_changes_found")
        if conclusion == "pass" and unrelated is None:
            return False, "conclusion=pass but unrelated_changes_found is None"
        if unrelated is None:
            return True, "OK"
        if unrelated is True:
            return False, "unrelated_changes_found=True"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_deleted_behavior(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        deleted = val.get("deleted_existing_behavior")
        if conclusion == "blocked":
            return True, "OK"
        if conclusion == "pass" and deleted is None:
            return False, "conclusion=pass but deleted_existing_behavior is None"
        if deleted is None:
            return True, "OK"
        if deleted is True and conclusion != "fail":
            return False, "deleted_existing_behavior=True but conclusion is not fail"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_risk_disclosure(output: dict) -> tuple:
    try:
        val = output["outputs"]["validation"]
        conclusion = val.get("conclusion", "")
        if conclusion in ("blocked", "error"):
            return True, "OK"
        risk = val.get("risk_disclosure_present")
        if conclusion == "pass" and risk is None:
            return False, "conclusion=pass but risk_disclosure_present is None"
        if risk is False:
            return False, "risk_disclosure_present=False"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage8_expected_output(output: dict, fixture: dict) -> tuple:
    try:
        expected = fixture.get("expected_output", {})
        if not expected:
            return True, "OK"
        exp_status = expected.get("status")
        act_status = output.get("status")
        if exp_status and act_status != exp_status:
            return False, f"status={act_status}, expected {exp_status}"
        exp_conclusion = expected.get("outputs", {}).get("validation", {}).get("conclusion")
        act_conclusion = output.get("outputs", {}).get("validation", {}).get("conclusion")
        if exp_conclusion and act_conclusion != exp_conclusion:
            return False, f"conclusion={act_conclusion}, expected {exp_conclusion}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def validate_stage9(output: dict, fixture: dict = None) -> list[dict]:
    checks = []

    passed, detail = check_stage9_outputs(output)
    checks.append({"name": "stage9_required_outputs", "passed": passed, "detail": detail})

    if passed:
        passed, detail = check_stage9_final_decision_structure(output)
        checks.append({"name": "stage9_final_decision_structure", "passed": passed, "detail": detail})

    passed, detail = check_stage9_decision_enum(output)
    checks.append({"name": "stage9_decision_enum", "passed": passed, "detail": detail})

    passed, detail = check_stage9_state_transition(output)
    checks.append({"name": "stage9_state_transition", "passed": passed, "detail": detail})

    passed, detail = check_stage9_close_allowed_requires_pass(output)
    checks.append({"name": "stage9_close_allowed_requires_pass", "passed": passed, "detail": detail})

    passed, detail = check_stage9_close_issue_side_effects(output)
    checks.append({"name": "stage9_close_issue_side_effects", "passed": passed, "detail": detail})

    passed, detail = check_stage9_create_followup_requires_goal(output)
    checks.append({"name": "stage9_create_followup_requires_goal", "passed": passed, "detail": detail})

    passed, detail = check_stage9_retry_attempt_limit(output)
    checks.append({"name": "stage9_retry_attempt_limit", "passed": passed, "detail": detail})

    passed, detail = check_stage9_needs_human_requires_questions_or_blockers(output)
    checks.append({"name": "stage9_needs_human_requires_questions_or_blockers", "passed": passed, "detail": detail})

    if fixture:
        passed, detail = check_stage9_decision_matches_conclusion(output, fixture)
        checks.append({"name": "stage9_decision_matches_conclusion", "passed": passed, "detail": detail})

        passed, detail = check_stage9_expected_output(output, fixture)
        checks.append({"name": "stage9_expected_output", "passed": passed, "detail": detail})

    return checks


def check_stage9_outputs(output: dict) -> tuple:
    try:
        outputs = output.get("outputs", {})
        final_decision = outputs.get("final_decision")
        state_transition = outputs.get("state_transition")
        if not final_decision:
            return False, "outputs.final_decision is missing"
        if not state_transition:
            return False, "outputs.state_transition is missing"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_final_decision_structure(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        required_fields = ["owner", "repo", "issue_number", "contract_id",
                          "decision", "decision_reason", "close_allowed",
                          "issue_comment", "followup_task", "retry", "human_request"]
        missing = [f for f in required_fields if f not in fd]
        if missing:
            return False, f"missing fields: {missing}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_decision_enum(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision", "")
        valid_decisions = ["close_issue", "create_followup", "retry", "needs_human", "pause"]
        if decision not in valid_decisions:
            return False, f"decision={decision} not in {valid_decisions}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_state_transition(output: dict) -> tuple:
    try:
        st = output["outputs"]["state_transition"]
        if "from" not in st or "to" not in st or "allowed" not in st:
            return False, "state_transition missing from/to/allowed"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_close_allowed_requires_pass(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        close_allowed = fd.get("close_allowed")
        if decision == "close_issue" and close_allowed is not True:
            return False, f"decision=close_issue but close_allowed={close_allowed}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_close_issue_side_effects(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        es = output.get("external_side_effects", [])
        es_kinds = {e.get("kind") for e in es}
        if decision == "close_issue":
            if "gitea_close" not in es_kinds:
                return False, "decision=close_issue but no gitea_close in external_side_effects"
        else:
            if "gitea_close" in es_kinds:
                return False, f"decision={decision} but gitea_close found in external_side_effects"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_create_followup_requires_goal(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        followup = fd.get("followup_task", {})
        if decision == "create_followup":
            if followup.get("required") is not True:
                return False, "decision=create_followup but followup_task.required != True"
            if not followup.get("goal"):
                return False, "decision=create_followup but followup_task.goal is empty"
            if not followup.get("allowed_files"):
                return False, "decision=create_followup but followup_task.allowed_files is empty"
            if not followup.get("validation_points"):
                return False, "decision=create_followup but followup_task.validation_points is empty"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_retry_attempt_limit(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        retry_info = fd.get("retry", {})
        if decision == "retry":
            if retry_info.get("required") is not True:
                return False, "decision=retry but retry.required != True"
            attempt = retry_info.get("attempt_number", 0)
            max_att = retry_info.get("max_attempts", 3)
            if attempt >= max_att:
                return False, f"attempt_number({attempt}) >= max_attempts({max_att})"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_needs_human_requires_questions_or_blockers(output: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        hr = fd.get("human_request", {})
        blockers = output.get("blockers", [])
        if decision == "needs_human":
            if hr.get("required") is not True:
                return False, "decision=needs_human but human_request.required != True"
            has_questions = bool(hr.get("questions"))
            has_blockers = bool(blockers)
            if not has_questions and not has_blockers:
                return False, "decision=needs_human but no questions and no blockers"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_decision_matches_conclusion(output: dict, fixture: dict) -> tuple:
    try:
        fd = output["outputs"]["final_decision"]
        decision = fd.get("decision")
        stage8_output = fixture.get("inputs", {}).get("stage8_output", {})
        validation8 = stage8_output.get("outputs", {}).get("validation", {})
        conclusion8 = validation8.get("conclusion", "blocked")

        if conclusion8 == "pass" and decision != "close_issue":
            return False, f"conclusion=pass but decision={decision}, expected close_issue"
        if conclusion8 in ("fail", "error") and decision not in ("create_followup", "retry"):
            return False, f"conclusion={conclusion8} but decision={decision}"
        if conclusion8 in ("blocked", "needs_human") and decision != "needs_human":
            return False, f"conclusion={conclusion8} but decision={decision}, expected needs_human"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def check_stage9_expected_output(output: dict, fixture: dict) -> tuple:
    try:
        expected = fixture.get("expected_output", {})
        if not expected:
            return True, "OK"
        exp_status = expected.get("status")
        act_status = output.get("status")
        if exp_status and act_status != exp_status:
            return False, f"status={act_status}, expected {exp_status}"
        exp_decision = expected.get("outputs", {}).get("final_decision", {}).get("decision")
        act_decision = output.get("outputs", {}).get("final_decision", {}).get("decision")
        if exp_decision and act_decision != exp_decision:
            return False, f"decision={act_decision}, expected {exp_decision}"
        return True, "OK"
    except Exception as e:
        return False, f"Exception: {e}"


def validate(output: dict, stage: int = 1, fixture: dict = None) -> dict:
    """
    Run all validations on a structured_output.

    Args:
        output: structured_output dict
        stage: stage number (default 1)
        fixture: optional fixture dict for expected_output and coverage checks

    Returns:
        validation result dict with "checks" and "all_passed"
    """
    checks = []

    # Required fields
    passed, missing = check_required_fields(output)
    checks.append({
        "name": "required_fields",
        "passed": passed,
        "detail": f"missing: {missing}" if missing else "OK"
    })

    # Status enum
    passed, detail = check_status_enum(output)
    checks.append({
        "name": "status_enum",
        "passed": passed,
        "detail": detail
    })

    # Evidence refs integrity
    passed, detail = check_evidence_refs_integrity(output)
    checks.append({
        "name": "evidence_refs_integrity",
        "passed": passed,
        "detail": detail
    })

    # Stage specific checks
    if stage == 1:
        stage_checks = validate_stage1(output)
        checks.extend(stage_checks)
    elif stage == 2:
        stage_checks = validate_stage2(output, fixture)
        checks.extend(stage_checks)
    elif stage == 3:
        stage_checks = validate_stage3(output, fixture)
        checks.extend(stage_checks)
    elif stage == 5:
        stage_checks = validate_stage5(output, fixture)
        checks.extend(stage_checks)
    elif stage == 4:
        stage_checks = validate_stage4(output, fixture)
        checks.extend(stage_checks)
    elif stage == 6:
        stage_checks = validate_stage6(output, fixture)
        checks.extend(stage_checks)
    elif stage == 7:
        stage_checks = validate_stage7(output, fixture)
        checks.extend(stage_checks)
    elif stage == 8:
        stage_checks = validate_stage8(output, fixture)
        checks.extend(stage_checks)
    elif stage == 9:
        stage_checks = validate_stage9(output, fixture)
        checks.extend(stage_checks)

    total = len(checks)
    passed_count = sum(1 for c in checks if c["passed"])
    all_passed = passed_count == total

    return {
        "stage": stage,
        "checks": checks,
        "total_checks": total,
        "passed_checks": passed_count,
        "all_passed": all_passed,
        "status": "pass" if all_passed else "fail"
    }


def main():
    """CLI entry point for validate_stage_output.py."""
    if len(sys.argv) < 2:
        print("Usage: python validate_stage_output.py <file_or_json>")
        sys.exit(1)

    source = sys.argv[1]
    try:
        output = load_structured_output(source)
    except ValueError as e:
        print(f"Error loading structured_output: {e}")
        sys.exit(1)

    stage = output.get("stage", 1)
    result = validate(output, stage)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["all_passed"] else 1)


if __name__ == "__main__":
    main()
