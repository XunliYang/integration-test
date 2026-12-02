"""Markers and small assertion helpers shared by the test modules of the package."""
from __future__ import annotations

import pytest

FEATURE = "a2a-t-sdk"
MILESTONE = "26-winter"
PARAMETRIZATIONS = {"python": [pytest.param("python", id="python", marks=pytest.mark.python)],
                    "both": [pytest.param("python", id="python", marks=pytest.mark.python), pytest.param("java", id="java", marks=pytest.mark.java)],
                    "java": [pytest.param("java", id="java", marks=pytest.mark.java)]}
PYTHON_ONLY = PARAMETRIZATIONS["python"]
BOTH_STACKS = PARAMETRIZATIONS["both"]
JAVA_ONLY = PARAMETRIZATIONS["java"]


def case(case_id: str, priority: str, execution: str):
    """The markers every case carries: feature, milestone, case id, priority and execution strategy."""
    marks = [getattr(pytest.mark, FEATURE), getattr(pytest.mark, MILESTONE), getattr(pytest.mark, case_id),
             getattr(pytest.mark, priority), getattr(pytest.mark, execution)]

    def decorate(function):
        for mark in marks:
            function = mark(function)
        return function

    return decorate


def ok(command, tail: int = 3000):
    """The harness command succeeded; its transcript is the failure message otherwise."""
    assert command.code == 0, str(command)[-tail:]
    return command
