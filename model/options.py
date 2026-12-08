"""Shared option lists used by the form, the validator, the ML model and the
synthetic data generator, so every layer agrees on the allowed values."""

COMPLEXITY_LEVELS = ["Low", "Medium", "High"]
EXPERIENCE_LEVELS = ["Low", "Medium", "High"]

PROJECT_TYPES = [
    "Web Application",
    "Mobile App",
    "Enterprise System",
    "Embedded System",
    "Data / AI Platform",
    "Desktop Application",
]

TECH_STACKS = [
    "Python (Django / Flask)",
    "JavaScript (Node.js / React)",
    "Java (Spring)",
    ".NET (C#)",
    "PHP (Laravel)",
    "Mobile (Flutter / Kotlin / Swift)",
    "C / C++",
]

COCOMO_MODE_CHOICES = [
    ("auto", "Auto-detect (recommended)"),
    ("organic", "Organic"),
    ("semi-detached", "Semi-detached"),
    ("embedded", "Embedded"),
]

ESTIMATION_BASIS = [
    ("combined", "Combined (average of COCOMO and ML)"),
    ("cocomo", "COCOMO only"),
    ("ml", "Machine Learning only"),
]

CURRENCIES = {
    "INR": "₹",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
}
