from database.db import get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

# Seed expenses dated 2026-12-03..2026-12-10: Transport 120.50, Bills 1500,
# Health 800, Entertainment 350.
SUBSET = {"start_date": "2026-12-03", "end_date": "2026-12-10"}
EMPTY = {"start_date": "2027-01-01", "end_date": "2027-01-31"}


def _demo_user_id():
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", ("demo@spendly.com",)
        ).fetchone()
    finally:
        conn.close()
    return row["id"]


def _login(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})


# ------------------------------------------------------------------ #
# Query helpers                                                      #
# ------------------------------------------------------------------ #

def test_summary_stats_subset():
    stats = get_summary_stats(_demo_user_id(), **SUBSET)
    assert stats["total_spent"] == 2770.50
    assert stats["transaction_count"] == 4
    assert stats["top_category"] == "Bills"


def test_summary_stats_empty_range():
    stats = get_summary_stats(_demo_user_id(), **EMPTY)
    assert stats == {"total_spent": 0, "transaction_count": 0, "top_category": "—"}


def test_summary_stats_tie_breaks_alphabetically(client):
    email = "tie-break@spendly.com"
    client.post(
        "/register",
        data={"name": "Tie Break", "email": email, "password": "password123"},
    )
    conn = get_db()
    try:
        user_id = conn.execute(
            "SELECT id FROM users WHERE email = ?", (email,)
        ).fetchone()["id"]
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (user_id, 100.0, "Health", "2026-12-01", "Tie A"),
                (user_id, 100.0, "Bills", "2026-12-01", "Tie B"),
            ],
        )
        conn.commit()

        assert get_summary_stats(user_id)["top_category"] == "Bills"
    finally:
        conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()


def test_recent_transactions_subset_newest_first():
    transactions = get_recent_transactions(_demo_user_id(), **SUBSET)
    assert [t["date"] for t in transactions] == [
        "10 Dec 2026",
        "08 Dec 2026",
        "05 Dec 2026",
        "03 Dec 2026",
    ]


def test_category_breakdown_subset():
    breakdown = get_category_breakdown(_demo_user_id(), **SUBSET)
    assert {c["name"] for c in breakdown} == {"Transport", "Bills", "Health", "Entertainment"}
    assert sum(c["pct"] for c in breakdown) == 100
    assert all(isinstance(c["pct"], int) for c in breakdown)


def test_boundary_days_included():
    user_id = _demo_user_id()
    stats = get_summary_stats(user_id, **SUBSET)
    dates = [t["date"] for t in get_recent_transactions(user_id, **SUBSET)]
    assert "03 Dec 2026" in dates and "10 Dec 2026" in dates
    assert stats["transaction_count"] == 4


def test_single_day_range():
    user_id = _demo_user_id()
    day = {"start_date": "2026-12-03", "end_date": "2026-12-03"}
    assert get_summary_stats(user_id, **day)["total_spent"] == 120.50
    assert len(get_recent_transactions(user_id, **day)) == 1
    assert [c["name"] for c in get_category_breakdown(user_id, **day)] == ["Transport"]


def test_start_date_only():
    stats = get_summary_stats(_demo_user_id(), start_date="2026-12-15")
    # Other 200 + Food 600
    assert stats["total_spent"] == 800.0
    assert stats["transaction_count"] == 2


def test_end_date_only():
    stats = get_summary_stats(_demo_user_id(), end_date="2026-12-03")
    # Food 450 + Transport 120.50
    assert stats["total_spent"] == 570.50
    assert stats["transaction_count"] == 2


def test_no_filter_matches_unfiltered():
    user_id = _demo_user_id()
    assert get_summary_stats(user_id, start_date=None, end_date=None) == get_summary_stats(user_id)
    assert get_recent_transactions(user_id, start_date=None, end_date=None) == get_recent_transactions(user_id)
    assert get_category_breakdown(user_id, start_date=None, end_date=None) == get_category_breakdown(user_id)


# ------------------------------------------------------------------ #
# GET /profile with filters                                          #
# ------------------------------------------------------------------ #

def test_route_unauthenticated_redirects(client):
    response = client.get("/profile", query_string=SUBSET)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_route_no_params_full_history(client):
    _login(client)
    html = client.get("/profile").get_data(as_text=True)
    assert "₹6,220.50" in html


def test_route_full_range_matches_unfiltered(client):
    _login(client)
    html = client.get(
        "/profile", query_string={"start_date": "2026-12-01", "end_date": "2026-12-31"}
    ).get_data(as_text=True)
    assert "₹6,220.50" in html


def test_route_subset(client):
    _login(client)
    response = client.get("/profile", query_string=SUBSET)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "₹2,770.50" in html
    assert 'value="2026-12-03"' in html
    assert 'value="2026-12-10"' in html
    assert "$" not in html and "£" not in html


def test_route_empty_range(client):
    _login(client)
    response = client.get("/profile", query_string=EMPTY)
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "₹0.00" in html
    assert "No expenses yet." in html


def test_route_start_only_and_end_only(client):
    _login(client)
    html = client.get("/profile", query_string={"start_date": "2026-12-15"}).get_data(as_text=True)
    assert "₹800.00" in html
    html = client.get("/profile", query_string={"end_date": "2026-12-03"}).get_data(as_text=True)
    assert "₹570.50" in html


def test_route_non_padded_date_normalized(client):
    _login(client)
    html = client.get(
        "/profile", query_string={"start_date": "2026-12-3", "end_date": "2026-12-10"}
    ).get_data(as_text=True)
    assert 'value="2026-12-03"' in html
    assert "₹2,770.50" in html


def test_route_malformed_date(client):
    _login(client)
    response = client.get("/profile", query_string={"start_date": "not-a-date"})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Enter dates as YYYY-MM-DD." in html
    assert "₹6,220.50" in html
    assert 'value="not-a-date"' in html


def test_route_injection_style_input(client):
    _login(client)
    response = client.get("/profile", query_string={"start_date": "' OR 1=1 --"})
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Enter dates as YYYY-MM-DD." in html
    assert "₹6,220.50" in html


def test_route_start_after_end(client):
    _login(client)
    response = client.get(
        "/profile", query_string={"start_date": "2026-12-20", "end_date": "2026-12-01"}
    )
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Start date must be on or before end date." in html
    assert "₹6,220.50" in html
    assert 'value="2026-12-20"' in html
    assert 'value="2026-12-01"' in html
