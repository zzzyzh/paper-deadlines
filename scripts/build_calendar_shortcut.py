#!/usr/bin/env python3
"""Build the signed macOS shortcut 'Paper Deadlines - Add Event' for one-click Calendar import."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from paper_deadlines.shortcut_builder import write_signed_shortcut  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="destination .shortcut file")
    parser.add_argument("--unsigned", action="store_true", help="write inspectable XML without signing")
    args = parser.parse_args()
    write_signed_shortcut(args.output, unsigned=args.unsigned)


if __name__ == "__main__":
    main()
