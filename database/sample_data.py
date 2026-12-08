"""Sample (fictional) projects used to populate the demo account so the
dashboard, history and comparison features have data to show.

These are illustrative inputs, not real client projects."""

from datetime import date, timedelta

DEMO_USER = {
    "username": "demo",
    "password": "demo123",
    "full_name": "Demo User",
    "email": "demo@example.com",
    "currency": "INR",
}

_today = date.today()

SAMPLE_PROJECTS = [
    {"name": "E-Commerce Web Portal", "description": "Online store with cart, payments and admin panel.",
     "kloc": 42, "complexity": "Medium", "project_type": "Web Application", "team_experience": "High",
     "developer_count": 6, "hourly_rate": 900, "tech_stack": "Python (Django / Flask)",
     "additional_expenses": 250000, "start_offset": -120},
    {"name": "Hospital Management System", "description": "Patients, appointments, billing and pharmacy.",
     "kloc": 120, "complexity": "High", "project_type": "Enterprise System", "team_experience": "Medium",
     "developer_count": 12, "hourly_rate": 1100, "tech_stack": "Java (Spring)",
     "additional_expenses": 600000, "start_offset": -90},
    {"name": "Food Delivery Mobile App", "description": "Customer, restaurant and rider apps.",
     "kloc": 35, "complexity": "Medium", "project_type": "Mobile App", "team_experience": "Medium",
     "developer_count": 5, "hourly_rate": 850, "tech_stack": "Mobile (Flutter / Kotlin / Swift)",
     "additional_expenses": 180000, "start_offset": -60},
    {"name": "Smart Thermostat Firmware", "description": "Firmware for an IoT thermostat.",
     "kloc": 18, "complexity": "High", "project_type": "Embedded System", "team_experience": "Low",
     "developer_count": 3, "hourly_rate": 1000, "tech_stack": "C / C++",
     "additional_expenses": 300000, "start_offset": -45},
    {"name": "Student Attendance Tracker", "description": "College attendance with QR check-in.",
     "kloc": 8, "complexity": "Low", "project_type": "Web Application", "team_experience": "Medium",
     "developer_count": 2, "hourly_rate": 600, "tech_stack": "PHP (Laravel)",
     "additional_expenses": 40000, "start_offset": -30},
    {"name": "Sales Forecasting Platform", "description": "Demand forecasting with ML pipelines.",
     "kloc": 65, "complexity": "High", "project_type": "Data / AI Platform", "team_experience": "High",
     "developer_count": 8, "hourly_rate": 1300, "tech_stack": "Python (Django / Flask)",
     "additional_expenses": 450000, "start_offset": -20},
    {"name": "Inventory Desktop Suite", "description": "Offline-first inventory for retail stores.",
     "kloc": 25, "complexity": "Low", "project_type": "Desktop Application", "team_experience": "High",
     "developer_count": 3, "hourly_rate": 750, "tech_stack": ".NET (C#)",
     "additional_expenses": 60000, "start_offset": -10},
    {"name": "Banking Customer Portal", "description": "Accounts, transfers and statements.",
     "kloc": 210, "complexity": "High", "project_type": "Enterprise System", "team_experience": "Medium",
     "developer_count": 14, "hourly_rate": 1400, "tech_stack": "Java (Spring)",
     "additional_expenses": 1200000, "start_offset": 0},
]


def build_sample_inputs():
    """Return sample projects as validated-style input dicts."""
    out = []
    for p in SAMPLE_PROJECTS:
        d = {k: v for k, v in p.items() if k != "start_offset"}
        d.update({
            "kloc": float(d["kloc"]),
            "hourly_rate": float(d["hourly_rate"]),
            "additional_expenses": float(d["additional_expenses"]),
            "hours_per_month": 160.0,
            "contingency_percent": 10.0,
            "cocomo_mode": "auto",
            "estimation_basis": "combined",
            "start_date": _today + timedelta(days=p["start_offset"]),
        })
        out.append(d)
    return out
