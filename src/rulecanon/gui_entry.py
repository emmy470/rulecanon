"""Windowed executable entry point for the rulecanon desktop interface."""

from __future__ import annotations

import sys

from rulecanon.gui import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
