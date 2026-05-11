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

    # Check required output fields
    passed, missing = check_stage1_outputs(output)
    checks.append({
        "name": "stage1_required_outputs",
        "passed": passed,
        "detail": f"missing: {missing}" if missing else "OK"
    })

    # Check pipeline states
    passed, detail = check_stage1_pipeline_states(output)
    checks.append({
        "name": "stage1_pipeline_states",
        "passed": passed,
        "detail": detail
    })

    # Check no external side effects for stage 1 (readonly stage)
    passed, detail = check_no_external_side_effects(output)
    checks.append({
        "name": "no_external_side_effects",
        "passed": passed,
        "detail": detail
    })

    return checks


def validate(output: dict, stage: int = 1) -> dict:
    """
    Run all validations on a structured_output.

    Args:
        output: structured_output dict
        stage: stage number (default 1)

    Returns:
        validation result dict with "checks" and "all_passed"
    """
    checks = []

    # ── Common checks ──────────────────────────────────────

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

    # ── Stage specific checks ────────────────────────────────

    if stage == 1:
        stage_checks = validate_stage1(output)
        checks.extend(stage_checks)

    # ── Summary ─────────────────────────────────────────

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
