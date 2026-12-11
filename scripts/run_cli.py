#!/usr/bin/env python3 -I
"""Isolated CLI entry point for scripts/verify.sh.

``python3 -I`` ignores PYTHONPATH, so this shim inserts the package source
directory explicitly. The flag still blocks the current working directory and
user site-packages, keeping fixture data unable to shadow stdlib modules.
"""

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC))

from filmrack.__main__ import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
