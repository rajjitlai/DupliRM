"""Module entry point for ``python -m duplirm`` (launches UI by default)."""

from __future__ import annotations

import sys

from duplirm.cli import main as cli_main
from duplirm.gui import launch_gui

if __name__ == "__main__":
    if len(sys.argv) == 1 or sys.argv[1] == "--gui":
        raise SystemExit(launch_gui())
    args = [arg for arg in sys.argv[1:] if arg != "--cli"]
    raise SystemExit(cli_main(args))
