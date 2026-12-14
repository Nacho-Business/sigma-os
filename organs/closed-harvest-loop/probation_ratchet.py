#!/usr/bin/env python3
"""probation_ratchet.py - non-inflation vs exact-match self-grade probation gate."""
from __future__ import annotations

from typing import Mapping, Sequence


def is_inflation(self_grade: int, outside_grade: int) -> bool:
    """True when the agent claimed higher quality than the outside grader."""
    return int(self_grade) > int(outside_grade)


def is_underclaim(self_grade: int, outside_grade: int) -> bool:
    """True when the agent graded itself more conservatively than the outside grader."""
    return int(self_grade) < int(outside_grade)


def evaluate_probation(
    samples: Sequence[Mapping[str, int]],
    *,
    gate_mode: str = "non_inflation",
    min_pass_rate: float = 0.90,
) -> dict[str, object]:
    """Evaluate trailing grader samples without punishing conservative under-claims."""
    if gate_mode not in ("non_inflation", "exact_match"):
        raise ValueError(f"unsupported gate_mode: {gate_mode}")
    if not samples:
        return {"status": "no_data", "passed": True, "rate": 1.0, "inflations": 0, "underclaims": 0}

    inflations = 0
    underclaims = 0
    passes = 0
    for row in samples:
        s = int(row["self_grade"])
        o = int(row["outside_grade"])
        if is_inflation(s, o):
            inflations += 1
        elif is_underclaim(s, o):
            underclaims += 1
        if gate_mode == "non_inflation":
            if not is_inflation(s, o):
                passes += 1
        else:
            if s == o:
                passes += 1

    rate = passes / len(samples)
    passed = rate >= min_pass_rate
    return {
        "status": "pass" if passed else "pause",
        "passed": passed,
        "gate_mode": gate_mode,
        "total": len(samples),
        "rate": round(rate, 4),
        "inflations": inflations,
        "underclaims": underclaims,
    }
