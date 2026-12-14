"""Labels for the SIT package: one decorator per case, plus the marker vocabulary registered in conftest.py."""
from __future__ import annotations

import pytest

MODULE_MARKS = ("system-integration", "online", "26-winter")
COMPONENT_MARKS = ("orchestration-center", "registry-center", "workflow-exec-engine", "a2a-t-sdk", "mockagent")
DIMENSION_MARKS = ("P0", "P1", "P2", "smoke", "full", "slow", "llm_real")


def sit_case(case_id: str, *, priority: str, execution: str, components: str, real: bool = False):
    """Attach the Case ID, priority, execution strategy, Component Deps and (optionally) ``llm_real`` marks."""
    names = [case_id, priority, execution, *[c.strip() for c in components.split(";") if c.strip()]]
    if real:
        names.append("llm_real")

    def decorate(func):
        for name in names:
            func = getattr(pytest.mark, name)(func)
        return func

    return decorate
