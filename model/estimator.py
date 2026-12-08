"""
Estimation engine: combines COCOMO and the ML model, then derives cost,
timeline, resource plan and risk assessment for one project.
"""

from __future__ import annotations

import math
from datetime import date, timedelta

from model import cocomo
from model.prediction import predictor

DAYS_PER_MONTH = 30.44

# Share of total effort/schedule per phase (typical waterfall-style split
# used for milestone planning; COCOMO's own phase tables are similar).
PHASES = [
    ("Requirements & Planning", 0.10, "Scope signed off, project plan approved"),
    ("System Design", 0.20, "Architecture and UI designs approved"),
    ("Development", 0.40, "Feature-complete build"),
    ("Testing & QA", 0.20, "All critical defects closed, UAT passed"),
    ("Deployment & Handover", 0.10, "Go-live and documentation delivered"),
]


def _add_months(start: date, months: float) -> date:
    return start + timedelta(days=round(months * DAYS_PER_MONTH))


# --------------------------------------------------------------------------
def estimate_cost(effort: float, hourly_rate: float, hours_per_month: float,
                  additional_expenses: float, contingency_percent: float) -> dict:
    """Total Cost = Effort x Monthly Development Cost (+ expenses + contingency)."""
    monthly_cost = hourly_rate * hours_per_month
    labor = effort * monthly_cost
    subtotal = labor + additional_expenses
    contingency = subtotal * contingency_percent / 100.0
    return {
        "monthly_cost_per_developer": round(monthly_cost, 2),
        "labor_cost": round(labor, 2),
        "additional_expenses": round(additional_expenses, 2),
        "contingency_percent": contingency_percent,
        "contingency": round(contingency, 2),
        "total_cost": round(subtotal + contingency, 2),
    }


def plan_timeline(effort: float, mode: str, developer_count: int, start: date) -> dict:
    nominal = cocomo.schedule_months(effort, mode)
    recommended_team = max(1, math.ceil(effort / nominal))
    with_team = effort / developer_count
    # COCOMO: compressing below ~75 % of the nominal schedule is not feasible.
    minimum = 0.75 * nominal
    planned = max(with_team, minimum)
    end = _add_months(start, planned)

    milestones, cursor = [], start
    for name, share, deliverable in PHASES:
        phase_end = _add_months(cursor, planned * share)
        milestones.append({
            "phase": name,
            "share": share,
            "effort": round(effort * share, 2),
            "months": round(planned * share, 2),
            "start": cursor.isoformat(),
            "end": phase_end.isoformat(),
            "deliverable": deliverable,
        })
        cursor = phase_end
    milestones[-1]["end"] = end.isoformat()

    return {
        "nominal_months": round(nominal, 2),
        "with_team_months": round(with_team, 2),
        "minimum_months": round(minimum, 2),
        "planned_months": round(planned, 2),
        "schedule_limited": with_team < minimum,
        "recommended_team": recommended_team,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "milestones": milestones,
        "suggestion": (f"{recommended_team} developer(s) for about "
                       f"{nominal:.1f} months gives the COCOMO-optimal schedule."),
    }


def plan_resources(effort: float, team: int, project_type: str, tech_stack: str) -> dict:
    roles = [{"role": "Software Developers", "count": team, "allocation": "Full-time"}]

    if team >= 8 or effort >= 60:
        pm = {"role": "Project Manager", "count": 1, "allocation": "Full-time"}
    elif team >= 3:
        pm = {"role": "Project Manager / Scrum Master", "count": 1, "allocation": "Part-time (50%)"}
    else:
        pm = None
    if pm:
        roles.append(pm)

    if team >= 4:
        roles.append({"role": "Technical Lead", "count": 1 + (team >= 15), "allocation": "Full-time"})

    qa = max(1, round(team / 4))
    roles.append({"role": "QA / Test Engineers", "count": qa,
                  "allocation": "Full-time" if team >= 3 else "Part-time"})

    if project_type in ("Web Application", "Mobile App", "Desktop Application"):
        roles.append({"role": "UI/UX Designer", "count": 1,
                      "allocation": "Full-time" if team >= 6 else "Part-time"})
    if project_type in ("Enterprise System", "Data / AI Platform") or team >= 6:
        roles.append({"role": "DevOps Engineer", "count": 1,
                      "allocation": "Full-time" if team >= 10 else "Part-time"})
    if project_type == "Data / AI Platform":
        roles.append({"role": "Data Engineer / ML Engineer", "count": max(1, team // 4),
                      "allocation": "Full-time"})
    if project_type == "Embedded System":
        roles.append({"role": "Hardware Integration Engineer", "count": 1, "allocation": "Full-time"})

    technical = ["Git repository and code review workflow",
                 "CI/CD pipeline with automated tests",
                 "Issue tracker / project board",
                 "Separate development, staging and production environments"]
    by_type = {
        "Web Application": ["Cloud hosting (VM or PaaS)", "Managed database", "CDN and SSL certificates"],
        "Mobile App": ["Apple / Google developer accounts", "Physical device test lab", "Backend API hosting"],
        "Enterprise System": ["Enterprise-grade database cluster", "SSO / identity provider", "Monitoring and log aggregation"],
        "Embedded System": ["Target hardware dev kits", "Hardware-in-the-loop test rig", "Cross-compilation toolchain"],
        "Data / AI Platform": ["GPU or high-memory compute", "Data warehouse / lake storage", "Experiment tracking"],
        "Desktop Application": ["Code-signing certificates", "Installer build tooling", "Multi-OS test machines"],
    }
    technical += by_type.get(project_type, [])
    technical.append(f"Development tooling for {tech_stack}")

    return {
        "developers": team,
        "project_manager": pm["allocation"] if pm else "Not required (tech lead coordinates)",
        "testers": qa,
        "roles": roles,
        "total_headcount": sum(r["count"] for r in roles),
        "technical_resources": technical,
    }


def assess_risk(data: dict, cocomo_res: dict, ml_res: dict, timeline: dict) -> dict:
    risks = []

    def add(category, severity, points, description, mitigation):
        risks.append({"category": category, "severity": severity, "points": points,
                      "description": description, "mitigation": mitigation})

    kloc = data["kloc"]
    if kloc > 200:
        add("Size", "High", 25, f"Very large codebase ({kloc:g} KLOC).",
            "Split into independently deliverable modules and release incrementally.")
    elif kloc > 50:
        add("Size", "Medium", 15, f"Large codebase ({kloc:g} KLOC).",
            "Use modular architecture and track progress per module.")

    if data["complexity"] == "High":
        add("Complexity", "High", 20, "High technical complexity.",
            "Prototype the hardest parts early and schedule design reviews.")
    elif data["complexity"] == "Medium":
        add("Complexity", "Low", 8, "Moderate technical complexity.",
            "Keep a technical-debt backlog and review architecture each sprint.")

    if data["team_experience"] == "Low":
        add("Team", "High", 20, "Team has low experience with this kind of project.",
            "Pair junior developers with a senior mentor and budget for training.")
    elif data["team_experience"] == "Medium":
        add("Team", "Low", 6, "Mixed team experience.",
            "Run code reviews and knowledge-sharing sessions.")

    rec = timeline["recommended_team"]
    devs = data["developer_count"]
    if devs < 0.75 * rec:
        add("Schedule", "High", 20,
            f"Team of {devs} is well below the recommended {rec}; delivery will take "
            f"{timeline['with_team_months']:.1f} months.",
            "Add developers early or reduce scope for the first release.")
    elif devs > 1.5 * rec:
        add("Coordination", "Medium", 10,
            f"Team of {devs} exceeds the recommended {rec}; extra people add communication overhead "
            "and cannot compress the schedule below the COCOMO minimum.",
            "Split into smaller sub-teams with clear ownership.")

    ml_eff, co_eff = ml_res["effort"], cocomo_res["effort"]
    gap = abs(ml_eff - co_eff) / ((ml_eff + co_eff) / 2)
    if gap > 0.30:
        add("Estimation", "Medium", 10,
            f"COCOMO and ML estimates differ by {gap:.0%}.",
            "Re-check inputs and refine the estimate after the design phase.")
    if ml_res["extrapolating"]:
        add("Estimation", "Medium", 10,
            "Inputs are outside the range of the ML training data; the ML estimate is an extrapolation.",
            "Rely more on COCOMO and calibrate with comparable past projects.")

    if data["project_type"] == "Embedded System":
        add("Integration", "Medium", 10, "Hardware/software integration risk.",
            "Secure target hardware early and test continuously on it.")
    elif data["project_type"] == "Data / AI Platform":
        add("Data", "Medium", 10, "Model and data-quality uncertainty.",
            "Validate data sources in the first sprint and define acceptance metrics.")

    if data["contingency_percent"] < 10:
        add("Budget", "Low", 5, "Contingency reserve below 10%.",
            "Keep at least 10-15% contingency for unforeseen work.")

    score = min(100, sum(r["points"] for r in risks))
    level = "High" if score >= 50 else "Medium" if score >= 25 else "Low"
    if not risks:
        add("General", "Low", 0, "No major risk factors detected.",
            "Continue regular progress tracking.")
    order = {"High": 0, "Medium": 1, "Low": 2}
    risks.sort(key=lambda r: order[r["severity"]])
    return {"score": score, "level": level, "items": risks}


# --------------------------------------------------------------------------
def run_estimation(data: dict) -> dict:
    """Full estimation for a validated project dict (see app.validate_project)."""
    co = cocomo.estimate(data["kloc"], data["complexity"], data["team_experience"],
                         data["cocomo_mode"], data["project_type"])
    ml = predictor.predict(data["kloc"], data["developer_count"], data["complexity"],
                           data["project_type"], data["team_experience"], data["tech_stack"])

    basis = data["estimation_basis"]
    if basis == "cocomo":
        final_effort = co["effort"]
    elif basis == "ml":
        final_effort = ml["effort"]
    else:
        final_effort = (co["effort"] + ml["effort"]) / 2
    final_effort = round(final_effort, 2)

    start = data["start_date"]
    if isinstance(start, str):
        start = date.fromisoformat(start)

    timeline = plan_timeline(final_effort, co["mode"], data["developer_count"], start)
    cost = estimate_cost(final_effort, data["hourly_rate"], data["hours_per_month"],
                         data["additional_expenses"], data["contingency_percent"])
    cost_by_method = {
        "cocomo": estimate_cost(co["effort"], data["hourly_rate"], data["hours_per_month"],
                                data["additional_expenses"], data["contingency_percent"])["total_cost"],
        "ml": estimate_cost(ml["effort"], data["hourly_rate"], data["hours_per_month"],
                            data["additional_expenses"], data["contingency_percent"])["total_cost"],
    }
    if ml["low"] is not None:
        cost_by_method["ml_low"] = estimate_cost(ml["low"], data["hourly_rate"], data["hours_per_month"],
                                                 data["additional_expenses"], data["contingency_percent"])["total_cost"]
        cost_by_method["ml_high"] = estimate_cost(ml["high"], data["hourly_rate"], data["hours_per_month"],
                                                  data["additional_expenses"], data["contingency_percent"])["total_cost"]

    resources = plan_resources(final_effort, timeline["recommended_team"],
                               data["project_type"], data["tech_stack"])
    risk = assess_risk(data, co, ml, timeline)

    return {
        "basis": basis,
        "final_effort": final_effort,
        "cocomo": co,
        "ml": ml,
        "difference_percent": round((ml["effort"] - co["effort"]) / co["effort"] * 100, 1),
        "timeline": timeline,
        "cost": cost,
        "cost_by_method": cost_by_method,
        "resources": resources,
        "risk": risk,
    }
