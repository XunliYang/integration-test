"""``make case-clean``: stop what a case left behind and delete its case directory - the steps the test runner runs itself.

Usage: python -m a2at.case_clean <case directory name> [<name> ...]   (``--list`` names them)
"""
from __future__ import annotations

import sys

from a2at.config import EVIDENCE_DIR, STACK_MODE
from a2at.samples import FAULT_MANAGEMENT_SERVICES, RAN_ENERGY_SAVING_SERVICE
from a2at.stack import Stack

SAMPLE_SERVICES = [service for service, _ in FAULT_MANAGEMENT_SERVICES.values()] + [RAN_ENERGY_SAVING_SERVICE]


def main(argv=None) -> int:
    names = list(sys.argv[1:] if argv is None else argv)
    if names == ["--list"]:
        for path in sorted(EVIDENCE_DIR.glob("*-*")) if EVIDENCE_DIR.is_dir() else []:
            print(path.name)
        return 0
    if not names:
        print(__doc__)
        return 2
    dirty = False
    for name in names:
        stack = "java" if name.endswith("-java") else "python"
        controller = Stack(stack, EVIDENCE_DIR / name)
        if STACK_MODE != "process":
            # make cannot know which samples the case ran; stopping the services that do not exist is a no-op.
            controller.sample_services = list(SAMPLE_SERVICES)
        leftovers = controller.clean()
        print(f"{name}: {'clean' if not leftovers else 'LEFT BEHIND: ' + '; '.join(leftovers)}")
        dirty = dirty or bool(leftovers)
    return 1 if dirty else 0


if __name__ == "__main__":
    sys.exit(main())
