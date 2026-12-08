"""
COCOMO (Constructive Cost Model) implementation.

Implements Boehm's COCOMO 81 in two flavours:

* Basic COCOMO        Effort = a * KLOC^b
* Intermediate COCOMO Effort = a * KLOC^b * EAF

and the schedule equation shared by both:

    Development Time (months) = c * Effort^d

Coefficients come from Boehm, "Software Engineering Economics" (1981).
The Effort Adjustment Factor (EAF) used here is the product of two of the
15 published cost drivers that map directly onto the input form:

* CPLX  - product complexity
* AEXP  - application experience of the team
"""

from __future__ import annotations

import math

# Published COCOMO 81 coefficients per development mode.
COCOMO_MODES = {
    "organic": {
        "label": "Organic",
        "description": "Small team, familiar environment, flexible requirements.",
        "basic": (2.4, 1.05),
        "intermediate": (3.2, 1.05),
        "schedule": (2.5, 0.38),
    },
    "semi-detached": {
        "label": "Semi-detached",
        "description": "Medium size, mixed experience, some rigid requirements.",
        "basic": (3.0, 1.12),
        "intermediate": (3.0, 1.12),
        "schedule": (2.5, 0.35),
    },
    "embedded": {
        "label": "Embedded",
        "description": "Tight hardware, software and operational constraints.",
        "basic": (3.6, 1.20),
        "intermediate": (2.8, 1.20),
        "schedule": (2.5, 0.32),
    },
}

# COCOMO 81 cost-driver multipliers (Low / Nominal / High).
COMPLEXITY_MULTIPLIER = {"Low": 0.85, "Medium": 1.00, "High": 1.15}   # CPLX
EXPERIENCE_MULTIPLIER = {"Low": 1.13, "Medium": 1.00, "High": 0.91}   # AEXP

VALID_MODES = ("auto",) + tuple(COCOMO_MODES.keys())


def resolve_mode(mode: str, kloc: float, complexity: str,
                 team_experience: str, project_type: str = "") -> str:
    """Return a concrete COCOMO mode.

    When ``mode`` is ``"auto"`` the mode is chosen from Boehm's descriptions:
    embedded systems or large, highly complex projects are *embedded*;
    small projects (<= 50 KLOC) of low/medium complexity built by a team that
    is not inexperienced are *organic*; everything else is *semi-detached*.
    """
    if mode and mode != "auto":
        if mode not in COCOMO_MODES:
            raise ValueError(f"Unknown COCOMO mode: {mode}")
        return mode
    if project_type == "Embedded System" or (complexity == "High" and kloc > 50):
        return "embedded"
    if kloc <= 50 and complexity != "High" and team_experience != "Low":
        return "organic"
    return "semi-detached"


def schedule_months(effort: float, mode: str) -> float:
    """COCOMO schedule equation: TDEV = c * Effort^d."""
    c, d = COCOMO_MODES[mode]["schedule"]
    return c * (max(effort, 0.01) ** d)


def estimate(kloc: float, complexity: str, team_experience: str,
             mode: str = "auto", project_type: str = "") -> dict:
    """Run Basic and Intermediate COCOMO and return every intermediate value."""
    if kloc <= 0:
        raise ValueError("KLOC must be greater than zero")
    if complexity not in COMPLEXITY_MULTIPLIER:
        raise ValueError(f"Unknown complexity: {complexity}")
    if team_experience not in EXPERIENCE_MULTIPLIER:
        raise ValueError(f"Unknown team experience: {team_experience}")

    resolved = resolve_mode(mode, kloc, complexity, team_experience, project_type)
    cfg = COCOMO_MODES[resolved]

    a_basic, b = cfg["basic"]
    a_int, b_int = cfg["intermediate"]
    c, d = cfg["schedule"]

    cplx = COMPLEXITY_MULTIPLIER[complexity]
    aexp = EXPERIENCE_MULTIPLIER[team_experience]
    eaf = cplx * aexp

    basic_effort = a_basic * kloc ** b
    effort = a_int * kloc ** b_int * eaf
    duration = c * effort ** d
    avg_staff = effort / duration

    return {
        "mode": resolved,
        "mode_label": cfg["label"],
        "mode_description": cfg["description"],
        "mode_was_auto": (mode in (None, "", "auto")),
        "coefficients": {"a_basic": a_basic, "a_intermediate": a_int,
                         "b": b_int, "c": c, "d": d},
        "cost_drivers": {"CPLX": cplx, "AEXP": aexp},
        "eaf": round(eaf, 4),
        "basic_effort": round(basic_effort, 2),
        "effort": round(effort, 2),
        "duration": round(duration, 2),
        "average_staff": round(avg_staff, 2),
        "recommended_team": max(1, math.ceil(avg_staff)),
        "productivity_loc_per_pm": round(kloc * 1000 / effort, 1),
    }
