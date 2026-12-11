from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
    get_user_by_id,
)


def _demo_user_id():
    from database.db import get_db

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", ("demo@spendly.com",)
        ).fetchone()
    finally:
        conn.close()
    return row["id"]


def test_get_user_by_id_valid():
    user = get_user_by_id(_demo_user_id())
    assert user["name"] == "Demo User"
    assert user["email"] == "demo@spendly.com"
    assert user["member_since"] is not None


def test_get_user_by_id_missing():
    assert get_user_by_id(999999) is None


def test_get_summary_stats_with_expenses():
    stats = get_summary_stats(_demo_user_id())
    assert stats["total_spent"] == 6220.50
    assert stats["transaction_count"] == 8
    assert stats["top_category"] == "Shopping"


def test_get_summary_stats_no_expenses(client):
    client.post(
        "/register",
        data={"name": "No Expenses", "email": "no-expenses@spendly.com", "password": "password123"},
    )
    from database.db import get_db

    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", ("no-expenses@spendly.com",)
        ).fetchone()
    finally:
        conn.close()

    stats = get_summary_stats(row["id"])
    assert stats == {"total_spent": 0, "transaction_count": 0, "top_category": "—"}


def test_get_recent_transactions_newest_first():
    transactions = get_recent_transactions(_demo_user_id())
    assert len(transactions) == 8
    dates = [t["date"] for t in transactions]
    assert dates == sorted(dates, reverse=True)
    for t in transactions:
        assert set(t.keys()) == {"id", "date", "description", "category", "amount"}


def test_get_recent_transactions_no_expenses():
    assert get_recent_transactions(999999) == []


def test_get_category_breakdown_sums_to_100():
    breakdown = get_category_breakdown(_demo_user_id())
    assert len(breakdown) == 7
    assert sum(category["pct"] for category in breakdown) == 100
    amounts = [category["amount"] for category in breakdown]
    assert amounts == sorted(amounts, reverse=True)


def test_get_category_breakdown_no_expenses():
    assert get_category_breakdown(999999) == []


def test_profile_redirects_when_logged_out(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_profile_shows_real_stats_for_demo_user(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    response = client.get("/profile")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Demo User" in body
    assert "demo@spendly.com" in body
    assert "6,220.50" in body
    assert "₹" in body
    assert "Shopping" in body
    assert "PLACEHOLDER" not in body


def test_profile_empty_state_for_new_user(client):
    client.post(
        "/register",
        data={"name": "Fresh User", "email": "fresh-user@spendly.com", "password": "password123"},
    )
    client.post("/login", data={"email": "fresh-user@spendly.com", "password": "password123"})
    response = client.get("/profile")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "₹0.00" in body
    assert "No expenses yet." in body
