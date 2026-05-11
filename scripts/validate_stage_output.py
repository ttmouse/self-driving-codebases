#!/usr/bin/env python3
"""
scripts/validate_stage_output.py

CLI compatibility wrapper for structured stage output validation.
Implementation lives in scripts/stage_runtime/validator_impl.py.
"""

from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from stage_runtime.validator_impl import *  # noqa: F401,F403,E402
from stage_runtime.validator_impl import main  # noqa: E402


if __name__ == "__main__":
    main()
