"""SQLite database configuration and data-access functions."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("ESTIMATOR_DB_PATH", os.path.join(ROOT_DIR, "database.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    full_name     TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    currency      TEXT    NOT NULL DEFAULT 'INR',
    created_at    TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id             INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name                TEXT    NOT NULL,
    description         TEXT    DEFAULT '',
    kloc                REAL    NOT NULL,
    complexity          TEXT    NOT NULL,
    project_type        TEXT    NOT NULL,
    team_experience     TEXT    NOT NULL,
    developer_count     INTEGER NOT NULL,
    hourly_rate         REAL    NOT NULL,
    hours_per_month     REAL    NOT NULL DEFAULT 160,
    additional_expenses REAL    NOT NULL DEFAULT 0,
    contingency_percent REAL    NOT NULL DEFAULT 10,
    tech_stack          TEXT    NOT NULL,
    cocomo_mode         TEXT    NOT NULL DEFAULT 'auto',
    estimation_basis    TEXT    NOT NULL DEFAULT 'combined',
    start_date          TEXT    NOT NULL,
    is_sample           INTEGER NOT NULL DEFAULT 0,
    created_at          TEXT    NOT NULL,
    updated_at          TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS estimations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id        INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    cocomo_mode       TEXT    NOT NULL,
    cocomo_effort     REAL    NOT NULL,
    cocomo_duration   REAL    NOT NULL,
    ml_effort         REAL    NOT NULL,
    ml_low            REAL,
    ml_high           REAL,
    final_effort      REAL    NOT NULL,
    team_size         INTEGER NOT NULL,
    risk_score        INTEGER NOT NULL,
    risk_level        TEXT    NOT NULL,
    details_json      TEXT    NOT NULL,
    created_at        TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS cost_details (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id          INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    monthly_cost        REAL NOT NULL,
    labor_cost          REAL NOT NULL,
    additional_expenses REAL NOT NULL,
    contingency         REAL NOT NULL,
    total_cost          REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS timeline_details (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id       INTEGER NOT NULL UNIQUE REFERENCES projects(id) ON DELETE CASCADE,
    planned_months   REAL NOT NULL,
    nominal_months   REAL NOT NULL,
    start_date       TEXT NOT NULL,
    end_date         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS milestones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    phase       TEXT NOT NULL,
    start_date  TEXT NOT NULL,
    end_date    TEXT NOT NULL,
    effort      REAL NOT NULL,
    deliverable TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    action      TEXT NOT NULL,
    summary     TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);
CREATE INDEX IF NOT EXISTS idx_history_project ON project_history(project_id);
"""

PROJECT_FIELDS = [
    "name", "description", "kloc", "complexity", "project_type", "team_experience",
    "developer_count", "hourly_rate", "hours_per_month", "additional_expenses",
    "contingency_percent", "tech_stack", "cocomo_mode", "estimation_basis", "start_date",
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(SCHEMA)


# ------------------------------------------------------------------ users
def create_user(username, full_name, email, password_hash, currency="INR") -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO users (username, full_name, email, password_hash, currency, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (username, full_name, email, password_hash, currency, _now()))
        return cur.lastrowid


def get_user_by_id(user_id):
    with get_connection() as conn:
        return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def get_user_by_username(username):
    with get_connection() as conn:
        return conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()


def user_exists(username, email) -> tuple[bool, bool]:
    with get_connection() as conn:
        u = conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone()
        e = conn.execute("SELECT 1 FROM users WHERE email = ?", (email,)).fetchone()
        return bool(u), bool(e)


# --------------------------------------------------------------- projects
def _store_results(conn, project_id: int, result: dict) -> None:
    """(Re)write all result tables for a project."""
    for table in ("estimations", "cost_details", "timeline_details", "milestones"):
        conn.execute(f"DELETE FROM {table} WHERE project_id = ?", (project_id,))

    co, ml, tl, cost = result["cocomo"], result["ml"], result["timeline"], result["cost"]
    conn.execute(
        "INSERT INTO estimations (project_id, cocomo_mode, cocomo_effort, cocomo_duration, "
        "ml_effort, ml_low, ml_high, final_effort, team_size, risk_score, risk_level, "
        "details_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (project_id, co["mode"], co["effort"], co["duration"], ml["effort"], ml["low"],
         ml["high"], result["final_effort"], tl["recommended_team"], result["risk"]["score"],
         result["risk"]["level"], json.dumps(result), _now()))
    conn.execute(
        "INSERT INTO cost_details (project_id, monthly_cost, labor_cost, additional_expenses, "
        "contingency, total_cost) VALUES (?,?,?,?,?,?)",
        (project_id, cost["monthly_cost_per_developer"], cost["labor_cost"],
         cost["additional_expenses"], cost["contingency"], cost["total_cost"]))
    conn.execute(
        "INSERT INTO timeline_details (project_id, planned_months, nominal_months, start_date, end_date) "
        "VALUES (?,?,?,?,?)",
        (project_id, tl["planned_months"], tl["nominal_months"], tl["start_date"], tl["end_date"]))
    conn.executemany(
        "INSERT INTO milestones (project_id, phase, start_date, end_date, effort, deliverable) "
        "VALUES (?,?,?,?,?,?)",
        [(project_id, m["phase"], m["start"], m["end"], m["effort"], m["deliverable"])
         for m in tl["milestones"]])


def _history(conn, project_id, action, result):
    summary = (f"Effort {result['final_effort']:.1f} PM, "
               f"{result['timeline']['planned_months']:.1f} months, "
               f"cost {result['cost']['total_cost']:,.0f}, risk {result['risk']['level']}")
    conn.execute("INSERT INTO project_history (project_id, action, summary, created_at) "
                 "VALUES (?,?,?,?)", (project_id, action, summary, _now()))


def create_project(user_id: int, data: dict, result: dict, is_sample: bool = False) -> int:
    now = _now()
    values = [str(data[f]) if f == "start_date" else data[f] for f in PROJECT_FIELDS]
    with get_connection() as conn:
        cur = conn.execute(
            f"INSERT INTO projects (user_id, {', '.join(PROJECT_FIELDS)}, is_sample, created_at, updated_at) "
            f"VALUES (?, {', '.join('?' * len(PROJECT_FIELDS))}, ?, ?, ?)",
            [user_id, *values, int(is_sample), now, now])
        pid = cur.lastrowid
        _store_results(conn, pid, result)
        _history(conn, pid, "Created", result)
        return pid


def update_project(project_id: int, user_id: int, data: dict, result: dict) -> bool:
    values = [str(data[f]) if f == "start_date" else data[f] for f in PROJECT_FIELDS]
    with get_connection() as conn:
        cur = conn.execute(
            f"UPDATE projects SET {', '.join(f + ' = ?' for f in PROJECT_FIELDS)}, updated_at = ? "
            "WHERE id = ? AND user_id = ?",
            [*values, _now(), project_id, user_id])
        if cur.rowcount == 0:
            return False
        _store_results(conn, project_id, result)
        _history(conn, project_id, "Updated", result)
        return True


def delete_project(project_id: int, user_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ? AND user_id = ?", (project_id, user_id))
        return cur.rowcount > 0


def get_project(project_id: int, user_id: int):
    """Project joined with its estimation summary, or None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT p.*, e.details_json, e.final_effort, e.risk_level, e.risk_score, "
            "c.total_cost, t.planned_months, t.end_date "
            "FROM projects p "
            "JOIN estimations e ON e.project_id = p.id "
            "JOIN cost_details c ON c.project_id = p.id "
            "JOIN timeline_details t ON t.project_id = p.id "
            "WHERE p.id = ? AND p.user_id = ?", (project_id, user_id)).fetchone()
        if row is None:
            return None
        project = dict(row)
        project["result"] = json.loads(project.pop("details_json"))
        return project


def get_project_history(project_id: int):
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM project_history WHERE project_id = ? ORDER BY id DESC", (project_id,))]


_LIST_SQL = (
    "SELECT p.id, p.name, p.kloc, p.complexity, p.project_type, p.team_experience, "
    "p.developer_count, p.tech_stack, p.is_sample, p.created_at, p.updated_at, "
    "e.cocomo_effort, e.ml_effort, e.final_effort, e.team_size, e.risk_level, e.risk_score, "
    "c.total_cost, t.planned_months, t.start_date, t.end_date "
    "FROM projects p "
    "JOIN estimations e ON e.project_id = p.id "
    "JOIN cost_details c ON c.project_id = p.id "
    "JOIN timeline_details t ON t.project_id = p.id "
)


def list_projects(user_id: int, search: str = "", project_type: str = "",
                  risk_level: str = "", limit: int | None = None):
    sql = _LIST_SQL + "WHERE p.user_id = ?"
    params: list = [user_id]
    if search:
        sql += " AND (p.name LIKE ? OR p.tech_stack LIKE ?)"
        params += [f"%{search}%", f"%{search}%"]
    if project_type:
        sql += " AND p.project_type = ?"
        params.append(project_type)
    if risk_level:
        sql += " AND e.risk_level = ?"
        params.append(risk_level)
    sql += " ORDER BY p.updated_at DESC, p.id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(int(limit))
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def dashboard_stats(user_id: int) -> dict:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS total, AVG(c.total_cost) AS avg_cost, "
            "AVG(t.planned_months) AS avg_duration, SUM(e.final_effort) AS total_effort, "
            "SUM(c.total_cost) AS total_cost "
            "FROM projects p JOIN estimations e ON e.project_id = p.id "
            "JOIN cost_details c ON c.project_id = p.id "
            "JOIN timeline_details t ON t.project_id = p.id WHERE p.user_id = ?",
            (user_id,)).fetchone()
        risk = {r["risk_level"]: r["n"] for r in conn.execute(
            "SELECT e.risk_level, COUNT(*) AS n FROM projects p JOIN estimations e "
            "ON e.project_id = p.id WHERE p.user_id = ? GROUP BY e.risk_level", (user_id,))}
        types = {r["project_type"]: r["n"] for r in conn.execute(
            "SELECT project_type, COUNT(*) AS n FROM projects WHERE user_id = ? "
            "GROUP BY project_type", (user_id,))}
    return {
        "total_projects": row["total"] or 0,
        "avg_cost": row["avg_cost"] or 0,
        "avg_duration": row["avg_duration"] or 0,
        "total_effort": row["total_effort"] or 0,
        "total_cost": row["total_cost"] or 0,
        "risk_distribution": {lvl: risk.get(lvl, 0) for lvl in ("Low", "Medium", "High")},
        "type_distribution": types,
    }


def similar_projects(user_id: int, project_id: int | None, project_type: str,
                     kloc: float, limit: int = 5):
    """Past projects of the same type or of similar size (0.5x - 2x KLOC)."""
    sql = (_LIST_SQL + "WHERE p.user_id = ? AND p.id != ? AND "
           "(p.project_type = ? OR p.kloc BETWEEN ? AND ?) "
           "ORDER BY (p.project_type = ?) DESC, ABS(p.kloc - ?) ASC LIMIT ?")
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(
            sql, (user_id, project_id or -1, project_type, kloc * 0.5, kloc * 2,
                  project_type, kloc, limit))]


def count_projects(user_id: int) -> int:
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM projects WHERE user_id = ?", (user_id,)).fetchone()[0]
