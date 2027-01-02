"""Module entrypoint for `python -m corkboard`."""

from __future__ import annotations

import sys

from corkboard.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
