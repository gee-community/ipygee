"""Fail documentation builds when Sphinx reports an unapproved warning."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    """Compare Sphinx warnings against the approved regular expressions."""
    warning_file = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("warnings.txt")
    allowlist_file = Path("tests/data/warning_list.txt")
    allowed = [
        re.compile(pattern) for pattern in allowlist_file.read_text().splitlines() if pattern.strip()
    ]
    warnings = [line for line in warning_file.read_text().splitlines() if line.strip()]
    unexpected = [line for line in warnings if not any(pattern.search(line) for pattern in allowed)]
    if unexpected:
        print("Unexpected Sphinx warnings:")
        print("\n".join(unexpected))
        return 1
    print(f"Accepted {len(warnings)} Sphinx warning(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
