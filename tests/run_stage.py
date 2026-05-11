#!/usr/bin/env python3
"""
tests/run_stage.py

Unified entry point for Hermes stage regression testing.

Usage:
    # Regression test (fixture mode, default)
    python tests/run_stage.py <stage>

    # Regression test all stages
    python tests/run_stage.py all

    # Live environment verification (connects to real Gitea/State)
    python tests/run_stage.py <stage> --live

    # Live mode for all stages
    python tests/run_stage.py all --live

Examples:
    python tests/run_stage.py 1
    python tests/run_stage.py all
    python tests/run_stage.py 1 --live
    python tests/run_stage.py all --live

Exit codes:
    0 - All tests passed
    1 - One or more tests failed

Output:
    Test results are saved to tests/reports/stage{N}_result_{timestamp}.json
"""

import sys
import subprocess
from pathlib import Path

# Resolve paths
SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
REGRESSION_RUNNER = PROJECT_DIR / "scripts" / "stage_regression_runner.py"


def run_regression(stage: str, live: bool = False) -> int:
    """
    Run regression test via scripts/stage_regression_runner.py.

    Args:
        stage: Stage number or 'all'
        live: If True, run in live mode (not implemented yet)

    Returns:
        Exit code from regression runner
    """
    cmd = [
        sys.executable,
        str(REGRESSION_RUNNER),
        "--stage",
        stage
    ]

    # Note: --live flag would be passed here when live mode is implemented
    # For now, live mode is a no-op that still runs fixture mode

    print(f"Running: {' '.join(cmd)}")
    result = subprocess.run(cmd)
    return result.returncode


def main():
    args = sys.argv[1:]

    if not args or "--help" in args or "-h" in args:
        print(__doc__)
        sys.exit(0)

    # Parse --live flag
    live = "--live" in args
    if live:
        args.remove("--live")

    if len(args) < 1:
        print("Error: <stage> is required")
        print(__doc__)
        sys.exit(1)

    stage = args[0]

    # Validate stage argument
    if stage != "all":
        try:
            stage_num = int(stage)
            if stage_num < 1 or stage_num > 9:
                print(f"Error: stage must be 1-9 or 'all', got {stage_num}")
                sys.exit(1)
        except ValueError:
            print(f"Error: invalid stage '{stage}' - must be 1-9 or 'all'")
            sys.exit(1)

    if live:
        print("WARNING: --live mode not fully implemented yet.")
        print("Running in fixture mode instead.")

    exit_code = run_regression(stage, live=live)

    if exit_code == 0:
        print("\n<promise>ALL_TESTS_PASSED</promise>")
    else:
        print(f"\nTests failed with exit code {exit_code}")

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
