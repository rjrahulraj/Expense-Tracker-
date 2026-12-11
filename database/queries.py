from datetime import datetime

from database.db import get_db


def _expense_filter(user_id, start_date=None, end_date=None):
    # Returns a fixed SQL fragment plus its params — dates are never put into the SQL string.
    clause = "WHERE user_id = ?"
    params = [user_id]
    if start_date:
        clause += " AND date >= ?"
        params.append(start_date)
    if end_date:
        clause += " AND date <= ?"
        params.append(end_date)
    return clause, params


def get_user_by_id(user_id):
    """Return {"name", "email", "member_since"} for user_id, or None if no such user.

    member_since is formatted "Month YYYY" (e.g. "January 2026"), or None
    if created_at is missing/unparseable.
    """
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT name, email, created_at FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()

    if row is None:
        return None

    member_since = None
    if row["created_at"]:
        try:
            member_since = datetime.strptime(
                row["created_at"], "%Y-%m-%d %H:%M:%S"
            ).strftime("%B %Y")
        except (ValueError, TypeError):
            member_since = None

    return {"name": row["name"], "email": row["email"], "member_since": member_since}


def insert_expense(user_id, amount, category, date, description):
    """Insert one expense for user_id. Caller must validate and normalize inputs."""
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, category, date, description),
        )
        conn.commit()
    finally:
        conn.close()


def get_expense_by_id(user_id, expense_id):
    """Return the expense as a dict (raw YYYY-MM-DD date), or None if it
    doesn't exist or belongs to another user — the two cases are deliberately
    indistinguishable to callers."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id, amount, category, date, description FROM expenses "
            "WHERE id = ? AND user_id = ?",
            (expense_id, user_id),
        ).fetchone()
    finally:
        conn.close()

    return dict(row) if row is not None else None


def update_expense(user_id, expense_id, amount, category, date, description):
    """Update one of user_id's expenses. Returns the number of rows changed
    (0 if the expense doesn't exist or isn't theirs). Caller must validate."""
    conn = get_db()
    try:
        cursor = conn.execute(
            "UPDATE expenses SET amount = ?, category = ?, date = ?, description = ? "
            "WHERE id = ? AND user_id = ?",
            (amount, category, date, description, expense_id, user_id),
        )
        conn.commit()
        return cursor.rowcount
    finally:
        conn.close()


def get_recent_transactions(user_id, limit=10, start_date=None, end_date=None):
    """Return up to `limit` of user_id's expenses, newest first.

    Each item: {"id", "date", "description", "category", "amount"}.
    `date` is formatted "DD Mon YYYY" (e.g. "07 Dec 2026"). Empty list if
    the user has no expenses. Optional start_date/end_date (YYYY-MM-DD)
    are inclusive bounds.
    """
    where, params = _expense_filter(user_id, start_date, end_date)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT id, date, description, category, amount FROM expenses "
            + where
            + " ORDER BY date DESC, id DESC LIMIT ?",
            params + [limit],
        ).fetchall()
    finally:
        conn.close()

    transactions = []
    for row in rows:
        formatted_date = datetime.strptime(row["date"], "%Y-%m-%d").strftime(
            "%d %b %Y"
        )
        transactions.append(
            {
                "id": row["id"],
                "date": formatted_date,
                "description": row["description"],
                "category": row["category"],
                "amount": row["amount"],
            }
        )

    return transactions


def get_summary_stats(user_id, start_date=None, end_date=None):
    """Return {"total_spent", "transaction_count", "top_category"} for user_id.

    total_spent is a float, transaction_count an int, top_category a
    string (the category with the highest total amount, ties broken
    alphabetically) or "—" if the user has no expenses. With no expenses:
    {"total_spent": 0, "transaction_count": 0, "top_category": "—"}.
    Optional start_date/end_date (YYYY-MM-DD) are inclusive bounds.
    """
    where, params = _expense_filter(user_id, start_date, end_date)
    conn = get_db()
    try:
        total_row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses " + where,
            params,
        ).fetchone()
        count_row = conn.execute(
            "SELECT COUNT(*) AS count FROM expenses " + where,
            params,
        ).fetchone()
        top_category_row = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses "
            + where
            + " GROUP BY category ORDER BY total DESC, category ASC LIMIT 1",
            params,
        ).fetchone()
    finally:
        conn.close()

    total_spent = float(total_row["total"])
    transaction_count = int(count_row["count"])
    top_category = (
        top_category_row["category"] if top_category_row is not None else "—"
    )

    return {
        "total_spent": total_spent,
        "transaction_count": transaction_count,
        "top_category": top_category,
    }


def get_category_breakdown(user_id, start_date=None, end_date=None):
    """Return a list of {"name", "amount", "pct"} for user_id, ordered by amount DESC.

    pct values are integers that sum to exactly 100: round each
    category's raw percentage of total_spent, then adjust the largest
    category's pct by whatever remainder is needed to make the sum 100.
    Empty list if the user has no expenses. Optional start_date/end_date
    (YYYY-MM-DD) are inclusive bounds.
    """
    where, params = _expense_filter(user_id, start_date, end_date)
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses "
            + where
            + " GROUP BY category ORDER BY total DESC",
            params,
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return []

    total_spent = sum(row["total"] for row in rows)
    pcts = [round(row["total"] / total_spent * 100) for row in rows]

    remainder = 100 - sum(pcts)
    pcts[0] += remainder

    return [
        {"name": row["category"], "amount": row["total"], "pct": pct}
        for row, pct in zip(rows, pcts)
    ]
