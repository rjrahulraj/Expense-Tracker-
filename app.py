import math
import os
import sqlite3
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import CATEGORIES, get_db, init_db, seed_db
from database.queries import (
    get_category_breakdown,
    get_expense_by_id,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
    insert_expense,
    update_expense,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-insecure-secret-key")

with app.app_context():
    init_db()
    seed_db()


@app.template_filter("inr")
def inr(value):
    return f"{value:,.2f}"


def _normalize_date(value):
    # "2026-1-5" -> "2026-01-05" so string comparison in SQL stays correct; raises ValueError
    return datetime.strptime(value, "%Y-%m-%d").date().isoformat()


def _submitted_values(form):
    # What the user typed, used to re-fill the form after a validation error
    return {
        "amount": form.get("amount", "").strip(),
        "category": form.get("category", ""),
        "date": form.get("date", "").strip(),
        "description": form.get("description", ""),
    }


def _validate_expense_form(form, today):
    # Shared by add and edit so both forms enforce identical rules.
    # Returns (cleaned_values, None) on success or (None, error_message) on the first failure.
    raw = _submitted_values(form)

    # Decimal (not float) so "1.005" is rejected for having >2 decimals instead of silently rounding
    try:
        amount = Decimal(raw["amount"])
    except InvalidOperation:
        return None, "Please enter a valid amount."
    if not amount.is_finite() or amount <= 0:
        return None, "Amount must be greater than zero."
    if amount.as_tuple().exponent < -2:
        return None, "Amount can have at most 2 decimal places."
    # "1e999" is a finite Decimal but overflows to inf as a float, which would corrupt profile totals
    if not math.isfinite(float(amount)):
        return None, "Amount is too large."

    if raw["category"] not in CATEGORIES:
        return None, "Please choose a valid category."

    try:
        expense_date = _normalize_date(raw["date"])
    except ValueError:
        return None, "Enter the date as YYYY-MM-DD."
    if expense_date > today:
        return None, "Date cannot be in the future."

    description = raw["description"].strip()
    if len(description) > 200:
        return None, "Description must be 200 characters or fewer."

    return {
        "amount": float(amount),
        "category": raw["category"],
        "date": expense_date,
        "description": description or None,
    }, None


# ------------------------------------------------------------------ #
# Routes                                                             #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:
        return render_template(
            "register.html", error="Please fill in all fields.", name=name, email=email
        ), 400

    if "@" not in email:
        return render_template(
            "register.html", error="Please enter a valid email address.", name=name, email=email
        ), 400

    if len(password) < 8:
        return render_template(
            "register.html",
            error="Password must be at least 8 characters.",
            name=name,
            email=email,
        ), 400

    password_hash = generate_password_hash(password)
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, password_hash),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return render_template(
            "register.html",
            error="That email is already registered.",
            name=name,
            email=email,
        ), 409
    finally:
        conn.close()

    flash("Account created. Please log in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "login.html", error="Invalid email or password.", email=email
        ), 401

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, password_hash FROM users WHERE email = ?", (email,)
        ).fetchone()
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html", error="Invalid email or password.", email=email
        ), 401

    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    flash(f"Welcome back, {user['name']}.", "success")
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/analytics")
def analytics():
    if not session.get("user_id"):
        return redirect(url_for("login"))
    return render_template("analytics.html")


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("landing"))


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    user_id = session["user_id"]
    user = get_user_by_id(user_id)

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    parts = (user["name"] or "").split()
    initials = "".join(p[0] for p in parts[:2]).upper() or "?"

    raw_start = request.args.get("start_date", "").strip() or None
    raw_end = request.args.get("end_date", "").strip() or None

    filter_error = None
    start_date = end_date = None
    try:
        start_date = _normalize_date(raw_start) if raw_start else None
        end_date = _normalize_date(raw_end) if raw_end else None
    except ValueError:
        filter_error = "Enter dates as YYYY-MM-DD."

    if not filter_error and start_date and end_date and start_date > end_date:
        filter_error = "Start date must be on or before end date."

    # On a bad filter, show all-time data but keep what the user typed so they can fix it.
    if filter_error:
        start_date, end_date = None, None

    stats = get_summary_stats(user_id, start_date=start_date, end_date=end_date)
    recent_expenses = get_recent_transactions(
        user_id, start_date=start_date, end_date=end_date
    )
    category_breakdown = get_category_breakdown(
        user_id, start_date=start_date, end_date=end_date
    )

    if filter_error:
        start_date, end_date = raw_start, raw_end

    return render_template(
        "profile.html",
        user=user,
        member_since=user["member_since"],
        initials=initials,
        total_spent=stats["total_spent"],
        transaction_count=stats["transaction_count"],
        top_category=stats["top_category"],
        recent_expenses=recent_expenses,
        category_breakdown=category_breakdown,
        start_date=start_date,
        end_date=end_date,
        filter_error=filter_error,
    )


@app.route("/expenses/add", methods=["GET", "POST"])
def add_expense():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    today = date.today().isoformat()

    def render_form(error=None, status=200, **values):
        form = {"amount": "", "category": "", "date": today, "description": ""}
        form.update(values)
        return render_template(
            "add_expense.html", categories=CATEGORIES, today=today, form=form, error=error
        ), status

    if request.method == "GET":
        return render_form()

    cleaned, error = _validate_expense_form(request.form, today)
    if error:
        return render_form(error, 400, **_submitted_values(request.form))

    insert_expense(
        session["user_id"],
        cleaned["amount"],
        cleaned["category"],
        cleaned["date"],
        cleaned["description"],
    )
    flash("Expense added.", "success")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
def edit_expense(id):
    if not session.get("user_id"):
        return redirect(url_for("login"))

    # Missing and someone-else's expenses both give 404 so ids can't be probed
    expense = get_expense_by_id(session["user_id"], id)
    if expense is None:
        abort(404)

    today = date.today().isoformat()

    def render_form(error=None, status=200, **values):
        form = {
            "amount": f"{expense['amount']:.2f}",
            "category": expense["category"],
            "date": expense["date"],
            "description": expense["description"] or "",
        }
        form.update(values)
        return render_template(
            "edit_expense.html",
            categories=CATEGORIES,
            today=today,
            expense_id=id,
            form=form,
            error=error,
        ), status

    if request.method == "GET":
        return render_form()

    cleaned, error = _validate_expense_form(request.form, today)
    if error:
        return render_form(error, 400, **_submitted_values(request.form))

    changed = update_expense(
        session["user_id"],
        id,
        cleaned["amount"],
        cleaned["category"],
        cleaned["date"],
        cleaned["description"],
    )
    if changed == 0:
        abort(404)

    flash("Expense updated.", "success")
    return redirect(url_for("profile"))


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
