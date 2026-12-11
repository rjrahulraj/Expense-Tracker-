from datetime import date, timedelta

import pytest

from database.db import CATEGORIES, get_db
from database.queries import insert_expense

TODAY = date.today().isoformat()
TOMORROW = (date.today() + timedelta(days=1)).isoformat()


def _demo_user_id():
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", ("demo@spendly.com",)
        ).fetchone()
    finally:
        conn.close()
    return row["id"]


def _max_expense_id():
    conn = get_db()
    try:
        return conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM expenses").fetchone()["m"]
    finally:
        conn.close()


def _expenses_after(baseline_id):
    conn = get_db()
    try:
        return conn.execute(
            "SELECT * FROM expenses WHERE id > ? ORDER BY id", (baseline_id,)
        ).fetchall()
    finally:
        conn.close()


@pytest.fixture(autouse=True)
def baseline_id():
    # Other suites assert exact demo-user seed totals, so remove anything these tests add.
    baseline = _max_expense_id()
    yield baseline
    conn = get_db()
    try:
        conn.execute("DELETE FROM expenses WHERE id > ?", (baseline,))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def login(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    return client


def _form(**overrides):
    data = {
        "amount": "250.50",
        "category": "Food",
        "date": TODAY,
        "description": "Lunch",
    }
    data.update(overrides)
    return data


# ------------------------------------------------------------------ #
# Query helper                                                       #
# ------------------------------------------------------------------ #

def test_insert_expense_saves_row(baseline_id):
    insert_expense(_demo_user_id(), 250.50, "Food", "2026-12-09", "Lunch")
    rows = _expenses_after(baseline_id)
    assert len(rows) == 1
    row = rows[0]
    assert row["user_id"] == _demo_user_id()
    assert row["amount"] == 250.50
    assert row["category"] == "Food"
    assert row["date"] == "2026-12-09"
    assert row["description"] == "Lunch"


def test_insert_expense_null_description(baseline_id):
    insert_expense(_demo_user_id(), 10.0, "Other", "2026-12-09", None)
    assert _expenses_after(baseline_id)[0]["description"] is None


def test_insert_expense_sql_injection_text_stored_verbatim(baseline_id):
    payload = "'); DROP TABLE expenses;--"
    insert_expense(_demo_user_id(), 10.0, "Other", "2026-12-09", payload)
    assert _expenses_after(baseline_id)[0]["description"] == payload


# ------------------------------------------------------------------ #
# GET /expenses/add                                                  #
# ------------------------------------------------------------------ #

def test_get_form_renders_fields(login):
    response = login.get("/expenses/add")
    html = response.get_data(as_text=True)
    assert response.status_code == 200
    for field in ('name="amount"', 'name="category"', 'name="date"', 'name="description"'):
        assert field in html
    for category in CATEGORIES:
        assert f">{category}</option>" in html
    assert f'value="{TODAY}"' in html


def test_get_form_logged_out_redirects_to_login(client):
    response = client.get("/expenses/add")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_post_logged_out_redirects_and_inserts_nothing(client, baseline_id):
    response = client.post("/expenses/add", data=_form())
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")
    assert _expenses_after(baseline_id) == []


# ------------------------------------------------------------------ #
# POST /expenses/add — success                                       #
# ------------------------------------------------------------------ #

def test_valid_post_saves_and_redirects_to_profile(login, baseline_id):
    response = login.post("/expenses/add", data=_form(description="Zomato dinner"))
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/profile")

    rows = _expenses_after(baseline_id)
    assert len(rows) == 1
    assert rows[0]["user_id"] == _demo_user_id()
    assert rows[0]["amount"] == 250.50
    assert rows[0]["category"] == "Food"
    assert rows[0]["date"] == TODAY

    profile = login.get("/profile").get_data(as_text=True)
    assert "Expense added." in profile
    assert "Zomato dinner" in profile


def test_non_padded_date_is_stored_zero_padded(login, baseline_id):
    login.post("/expenses/add", data=_form(date="2026-1-5"))
    assert _expenses_after(baseline_id)[0]["date"] == "2026-01-05"


def test_blank_description_stored_as_null_and_profile_shows_dash(login, baseline_id):
    response = login.post("/expenses/add", data=_form(description="   "))
    assert response.status_code == 302
    assert _expenses_after(baseline_id)[0]["description"] is None
    profile = login.get("/profile").get_data(as_text=True)
    assert "<td>None</td>" not in profile


def test_posted_user_id_is_ignored(login, baseline_id):
    login.post("/expenses/add", data=_form(user_id="999999"))
    rows = _expenses_after(baseline_id)
    assert len(rows) == 1
    assert rows[0]["user_id"] == _demo_user_id()


def test_new_expense_visible_in_date_filter(login):
    login.post("/expenses/add", data=_form(description="Filter visible"))
    html = login.get(f"/profile?start_date={TODAY}&end_date={TODAY}").get_data(as_text=True)
    assert "Filter visible" in html


def test_add_button_on_profile(login):
    html = login.get("/profile").get_data(as_text=True)
    assert 'href="/expenses/add"' in html


# ------------------------------------------------------------------ #
# POST /expenses/add — validation failures                           #
# ------------------------------------------------------------------ #

@pytest.mark.parametrize(
    "amount",
    ["", "0", "-5", "abc", "nan", "inf", "-inf", "12.345"],
)
def test_invalid_amount_rejected(login, baseline_id, amount):
    response = login.post("/expenses/add", data=_form(amount=amount, description="keep me"))
    html = response.get_data(as_text=True)
    assert response.status_code == 400
    assert "alert-danger" in html
    assert "keep me" in html
    assert _expenses_after(baseline_id) == []


def test_invalid_category_rejected(login, baseline_id):
    response = login.post("/expenses/add", data=_form(category="Hacking"))
    assert response.status_code == 400
    assert _expenses_after(baseline_id) == []


@pytest.mark.parametrize("bad_date", ["", "not-a-date", "2026-13-45", TOMORROW])
def test_invalid_or_future_date_rejected(login, baseline_id, bad_date):
    response = login.post("/expenses/add", data=_form(date=bad_date))
    assert response.status_code == 400
    assert "alert-danger" in response.get_data(as_text=True)
    assert _expenses_after(baseline_id) == []


def test_description_over_200_chars_rejected(login, baseline_id):
    response = login.post("/expenses/add", data=_form(description="x" * 201))
    assert response.status_code == 400
    assert _expenses_after(baseline_id) == []


def test_description_of_200_chars_accepted(login, baseline_id):
    response = login.post("/expenses/add", data=_form(description="x" * 200))
    assert response.status_code == 302
    assert len(_expenses_after(baseline_id)) == 1


def test_error_refills_submitted_values(login):
    response = login.post(
        "/expenses/add",
        data=_form(amount="-1", category="Health", date="2026-12-01", description="Pharmacy"),
    )
    html = response.get_data(as_text=True)
    assert 'value="-1"' in html
    assert "Pharmacy" in html
    assert 'value="2026-12-01"' in html
    assert '<option value="Health" selected>' in html


def test_form_uses_rupee_not_dollar(login):
    html = login.get("/expenses/add").get_data(as_text=True)
    assert "₹" in html
    assert "$" not in html
    assert "£" not in html
