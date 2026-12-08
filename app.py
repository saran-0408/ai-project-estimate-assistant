"""
AI Project Estimation Assistant - Flask application entry point.

Run:  python app.py      then open http://127.0.0.1:5000
Demo login:  demo / demo123
"""

from __future__ import annotations

import os
import secrets
from datetime import date
from functools import wraps

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from database import db_config as db
from database.sample_data import DEMO_USER, build_sample_inputs
from model import cocomo
from model.estimator import run_estimation
from model.options import (COCOMO_MODE_CHOICES, COMPLEXITY_LEVELS, CURRENCIES,
                           ESTIMATION_BASIS, EXPERIENCE_LEVELS, PROJECT_TYPES,
                           TECH_STACKS)
from model.prediction import predictor
from utils import report_generator as reports

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key-in-production")
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024


# ======================================================================
# Helpers
# ======================================================================
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.before_request
def load_user():
    uid = session.get("user_id")
    g.user = db.get_user_by_id(uid) if uid else None
    if uid and g.user is None:
        session.clear()


def _csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


@app.before_request
def csrf_protect():
    if request.method == "POST" and not request.path.startswith("/api/"):
        token = request.form.get("_csrf")
        if not token or token != session.get("_csrf"):
            abort(400, description="Invalid or missing form token. Please reload the page and try again.")


@app.context_processor
def inject_globals():
    code = g.user["currency"] if g.get("user") else "INR"
    return {
        "csrf_token": _csrf_token,
        "currency_code": code,
        "currency_symbol": CURRENCIES.get(code, ""),
        "current_year": date.today().year,
    }


@app.template_filter("money")
def money_filter(value):
    code = g.user["currency"] if g.get("user") else "INR"
    try:
        return f"{CURRENCIES.get(code, '')}{float(value):,.0f}"
    except (TypeError, ValueError):
        return "-"


@app.template_filter("num")
def num_filter(value, digits=1):
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "-"


@app.template_filter("datefmt")
def datefmt_filter(value):
    try:
        return date.fromisoformat(str(value)[:10]).strftime("%d %b %Y")
    except ValueError:
        return value


def form_options():
    return {
        "complexities": COMPLEXITY_LEVELS, "experiences": EXPERIENCE_LEVELS,
        "project_types": PROJECT_TYPES, "tech_stacks": TECH_STACKS,
        "cocomo_modes": COCOMO_MODE_CHOICES, "bases": ESTIMATION_BASIS,
    }


def validate_project(form) -> tuple[dict, dict]:
    """Validate and convert the project form. Returns (data, errors)."""
    data, errors = {}, {}

    name = (form.get("name") or "").strip()
    if not 2 <= len(name) <= 100:
        errors["name"] = "Project name must be 2-100 characters."
    data["name"] = name
    data["description"] = (form.get("description") or "").strip()[:500]

    def number(field, label, lo, hi, cast=float, required=True, default=None):
        raw = (form.get(field) or "").strip()
        if raw == "":
            if required:
                errors[field] = f"{label} is required."
            data[field] = default
            return
        try:
            val = cast(raw) if cast is float else int(float(raw))
            if cast is int and float(raw) != int(float(raw)):
                raise ValueError
        except ValueError:
            errors[field] = f"{label} must be a {'whole ' if cast is int else ''}number."
            data[field] = default
            return
        if not lo <= val <= hi:
            errors[field] = f"{label} must be between {lo:g} and {hi:g}."
        data[field] = val

    number("kloc", "Project size (KLOC)", 0.1, 5000)
    number("developer_count", "Developer count", 1, 500, cast=int)
    number("hourly_rate", "Hourly developer rate", 1, 1_000_000)
    number("hours_per_month", "Working hours per month", 40, 250, required=False, default=160.0)
    number("additional_expenses", "Additional expenses", 0, 1e12, required=False, default=0.0)
    number("contingency_percent", "Contingency", 0, 100, required=False, default=10.0)

    def choice(field, label, allowed):
        val = form.get(field, "")
        if val not in allowed:
            errors[field] = f"Please select a valid {label}."
        data[field] = val

    choice("complexity", "complexity", COMPLEXITY_LEVELS)
    choice("team_experience", "team experience", EXPERIENCE_LEVELS)
    choice("project_type", "project type", PROJECT_TYPES)
    choice("tech_stack", "technology stack", TECH_STACKS)
    choice("cocomo_mode", "COCOMO mode", [c[0] for c in COCOMO_MODE_CHOICES])
    choice("estimation_basis", "estimation basis", [c[0] for c in ESTIMATION_BASIS])

    raw_date = (form.get("start_date") or "").strip()
    try:
        data["start_date"] = date.fromisoformat(raw_date) if raw_date else date.today()
    except ValueError:
        errors["start_date"] = "Start date must be a valid date (YYYY-MM-DD)."
        data["start_date"] = raw_date
    return data, errors


def project_to_form(p: dict) -> dict:
    return {k: p[k] for k in db.PROJECT_FIELDS}


def seed_demo_account() -> None:
    """Create the demo user and sample projects on first run."""
    if db.get_user_by_username(DEMO_USER["username"]):
        return
    uid = db.create_user(DEMO_USER["username"], DEMO_USER["full_name"], DEMO_USER["email"],
                         generate_password_hash(DEMO_USER["password"]), DEMO_USER["currency"])
    for data in build_sample_inputs():
        db.create_project(uid, data, run_estimation(data), is_sample=True)


def bootstrap() -> None:
    os.makedirs(reports.EXPORT_DIR, exist_ok=True)
    db.init_db()
    predictor.metrics  # loads the model, training it first if needed
    seed_demo_account()


# ======================================================================
# Public pages & authentication
# ======================================================================
@app.route("/")
def index():
    return render_template("index.html", metrics=predictor.metrics)


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard"))
    form, errors = {}, {}
    if request.method == "POST":
        form = {k: (request.form.get(k) or "").strip() for k in
                ("full_name", "username", "email", "currency")}
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        if not 2 <= len(form["full_name"]) <= 80:
            errors["full_name"] = "Full name must be 2-80 characters."
        if not (3 <= len(form["username"]) <= 30 and form["username"].replace("_", "").isalnum()):
            errors["username"] = "Username: 3-30 letters, numbers or underscores."
        if "@" not in form["email"] or "." not in form["email"].split("@")[-1]:
            errors["email"] = "Enter a valid email address."
        if form["currency"] not in CURRENCIES:
            errors["currency"] = "Choose a currency."
        if len(password) < 6:
            errors["password"] = "Password must be at least 6 characters."
        elif password != confirm:
            errors["confirm_password"] = "Passwords do not match."
        if not errors:
            u_taken, e_taken = db.user_exists(form["username"], form["email"].lower())
            if u_taken:
                errors["username"] = "This username is already taken."
            if e_taken:
                errors["email"] = "An account with this email already exists."
        if not errors:
            uid = db.create_user(form["username"], form["full_name"], form["email"].lower(),
                                 generate_password_hash(password), form["currency"])
            session.clear()
            session["user_id"] = uid
            flash("Account created. Welcome aboard!", "success")
            return redirect(url_for("dashboard"))
    return render_template("register.html", form=form, errors=errors, currencies=CURRENCIES)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        user = db.get_user_by_username((request.form.get("username") or "").strip())
        if user and check_password_hash(user["password_hash"], request.form.get("password") or ""):
            session.clear()
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            nxt = request.args.get("next", "")
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("dashboard"))
        flash("Invalid username or password.", "danger")
    return render_template("login.html")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ======================================================================
# Dashboard
# ======================================================================
@app.route("/dashboard")
@login_required
def dashboard():
    uid = g.user["id"]
    stats = db.dashboard_stats(uid)
    recent = db.list_projects(uid, limit=6)
    chart = {
        "labels": [p["name"] for p in reversed(recent)],
        "cocomo": [p["cocomo_effort"] for p in reversed(recent)],
        "ml": [p["ml_effort"] for p in reversed(recent)],
        "risk": stats["risk_distribution"],
        "types": stats["type_distribution"],
    }
    return render_template("dashboard.html", stats=stats, recent=recent, chart=chart,
                           metrics=predictor.metrics)


# ======================================================================
# Project CRUD
# ======================================================================
@app.route("/project/new", methods=["GET", "POST"])
@login_required
def new_project():
    if request.method == "POST":
        data, errors = validate_project(request.form)
        if errors:
            flash("Please fix the highlighted fields.", "danger")
            return render_template("project_input.html", form=request.form, errors=errors,
                                   mode="create", **form_options()), 400
        try:
            result = run_estimation(data)
            pid = db.create_project(g.user["id"], data, result)
        except Exception as exc:  # pragma: no cover - surfaced to the user
            app.logger.exception("Estimation failed")
            flash(f"Estimation failed: {exc}", "danger")
            return render_template("project_input.html", form=request.form, errors={},
                                   mode="create", **form_options()), 500
        flash("Estimation complete and saved.", "success")
        return redirect(url_for("results", project_id=pid))

    defaults = {"hours_per_month": 160, "contingency_percent": 10, "additional_expenses": 0,
                "cocomo_mode": "auto", "estimation_basis": "combined",
                "start_date": date.today().isoformat()}
    return render_template("project_input.html", form=defaults, errors={}, mode="create",
                           **form_options())


@app.route("/project/<int:project_id>/edit", methods=["GET", "POST"])
@login_required
def edit_project(project_id):
    project = db.get_project(project_id, g.user["id"])
    if project is None:
        abort(404)
    if request.method == "POST":
        data, errors = validate_project(request.form)
        if errors:
            flash("Please fix the highlighted fields.", "danger")
            return render_template("project_input.html", form=request.form, errors=errors,
                                   mode="edit", project=project, **form_options()), 400
        result = run_estimation(data)
        db.update_project(project_id, g.user["id"], data, result)
        flash("Project updated and re-estimated.", "success")
        return redirect(url_for("results", project_id=project_id))
    return render_template("project_input.html", form=project_to_form(project), errors={},
                           mode="edit", project=project, **form_options())


@app.route("/project/<int:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    if db.delete_project(project_id, g.user["id"]):
        flash("Project deleted.", "info")
    else:
        flash("Project not found.", "warning")
    nxt = request.form.get("next", "")
    return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("history"))


@app.route("/project/<int:project_id>/results")
@login_required
def results(project_id):
    project = db.get_project(project_id, g.user["id"])
    if project is None:
        abort(404)
    similar = db.similar_projects(g.user["id"], project_id, project["project_type"], project["kloc"])
    log = db.get_project_history(project_id)
    return render_template("results.html", p=project, r=project["result"], similar=similar,
                           log=log, metrics=predictor.metrics)


@app.route("/history")
@login_required
def history():
    q = request.args.get("q", "").strip()
    ptype = request.args.get("type", "")
    risk = request.args.get("risk", "")
    projects = db.list_projects(g.user["id"], q, ptype if ptype in PROJECT_TYPES else "",
                                risk if risk in ("Low", "Medium", "High") else "")
    return render_template("history.html", projects=projects, q=q, ptype=ptype, risk=risk,
                           project_types=PROJECT_TYPES)


# ======================================================================
# Exports
# ======================================================================
@app.route("/project/<int:project_id>/export/<fmt>")
@login_required
def export_project(project_id, fmt):
    project = db.get_project(project_id, g.user["id"])
    if project is None:
        abort(404)
    similar = db.similar_projects(g.user["id"], project_id, project["project_type"], project["kloc"])
    currency = g.user["currency"]
    if fmt == "pdf":
        path, mime = reports.generate_pdf(project, currency, similar), "application/pdf"
    elif fmt == "excel":
        path = reports.generate_excel(project, currency, similar)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        abort(404)
    return send_file(path, mimetype=mime, as_attachment=True, download_name=os.path.basename(path))


@app.route("/history/export")
@login_required
def export_history():
    projects = db.list_projects(g.user["id"])
    if not projects:
        flash("There are no projects to export yet.", "warning")
        return redirect(url_for("history"))
    path = reports.generate_history_excel(projects, g.user["currency"])
    return send_file(path, as_attachment=True, download_name=os.path.basename(path),
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ======================================================================
# ML model page
# ======================================================================
@app.route("/model")
@login_required
def model_info():
    return render_template("model.html", metrics=predictor.metrics)


@app.route("/model/retrain", methods=["POST"])
@login_required
def retrain_model():
    try:
        predictor.retrain()
        flash("Model retrained successfully. Metrics below are from the new held-out test set.", "success")
    except Exception as exc:
        flash(f"Retraining failed: {exc}", "danger")
    return redirect(url_for("model_info"))


# ======================================================================
# JSON API (used by the live preview on the input form)
# ======================================================================
@app.route("/api/preview", methods=["POST"])
@login_required
def api_preview():
    payload = request.get_json(silent=True) or {}
    if payload.get("_csrf") != session.get("_csrf"):
        return jsonify({"ok": False, "errors": {"_csrf": "Invalid token"}}), 400
    data, errors = validate_project({**payload, "name": payload.get("name") or "Preview"})
    if errors:
        return jsonify({"ok": False, "errors": errors}), 422
    r = run_estimation(data)
    return jsonify({
        "ok": True,
        "cocomo_effort": r["cocomo"]["effort"], "ml_effort": r["ml"]["effort"],
        "final_effort": r["final_effort"], "mode": r["cocomo"]["mode_label"],
        "months": r["timeline"]["planned_months"], "team": r["timeline"]["recommended_team"],
        "total_cost": money_filter(r["cost"]["total_cost"]), "risk": r["risk"]["level"],
    })


@app.route("/api/cocomo")
def api_cocomo():
    """Stateless COCOMO calculator: /api/cocomo?kloc=20&complexity=Medium&experience=High"""
    try:
        res = cocomo.estimate(float(request.args.get("kloc", "")),
                              request.args.get("complexity", "Medium"),
                              request.args.get("experience", "Medium"),
                              request.args.get("mode", "auto"),
                              request.args.get("type", ""))
        return jsonify({"ok": True, **res})
    except (ValueError, TypeError) as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400


# ======================================================================
# Errors
# ======================================================================
@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(500)
def handle_error(err):
    code = getattr(err, "code", 500) or 500
    messages = {400: "Bad request", 404: "Page not found", 500: "Something went wrong"}
    detail = getattr(err, "description", "") if code != 500 else "An unexpected error occurred."
    return render_template("error.html", code=code, title=messages.get(code, "Error"),
                           detail=detail), code


bootstrap()

if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG", "1") == "1", host="127.0.0.1", port=5000)
