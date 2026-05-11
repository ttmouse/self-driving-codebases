#!/usr/bin/env python3
"""
scripts/stage_regression_runner.py

CLI compatibility wrapper for Hermes stage regression tests.
Implementation lives in scripts/stage_runtime/regression_runner_impl.py.
"""

from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from stage_runtime.regression_runner_impl import *  # noqa: F401,F403,E402
from stage_runtime.regression_runner_impl import main  # noqa: E402


if __name__ == "__main__":
    main()
