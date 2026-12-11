"""Tests for Step 7: Add Expense (spec: .claude/specs/07-add-expense.md).

These tests run against the real expense_tracker.db with the seeded demo user,
so an autouse fixture removes every expense row created during a test.
"""
import re
from datetime import date, timedelta

import pytest

from database.db import CATEGORIES, get_db

TODAY = date.today()
TODAY_STR = TODAY.isoformat()
YESTERDAY_STR = (TODAY - timedelta(days=1)).isoformat()
TOMORROW_STR = (TODAY + timedelta(days=1)).isoformat()


# ------------------------------------------------------------------ #
# Helpers / fixtures                                                 #
# ------------------------------------------------------------------ #

def _query(sql, params=()):
    conn = get_db()
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _demo_user_id():
    return _query("SELECT id FROM users WHERE email = ?", ("demo@spendly.com",))[0]["id"]


def _max_id():
    return _query("SELECT COALESCE(MAX(id), 0) AS m FROM expenses")[0]["m"]


def _rows_after(baseline):
    return _query("SELECT * FROM expenses WHERE id > ?", (baseline,))


def _form(**overrides):
    data = {
        "amount": "250.50",
        "category": "Food",
        "date": TODAY_STR,
        "description": "Lunch",
    }
    data.update(overrides)
    return data


@pytest.fixture(autouse=True)
def _cleanup_inserted_expenses():
    """Delete every expense created during a test so seed totals stay intact."""
    baseline = _max_id()
    yield
    conn = get_db()
    try:
        conn.execute("DELETE FROM expenses WHERE id > ?", (baseline,))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture
def baseline():
    """Highest expense id before the test body runs."""
    return _max_id()


@pytest.fixture
def auth_client(client):
    """Client logged in as the seeded demo user."""
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    return client


def _assert_rejected(resp, baseline):
    assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
    assert b"alert" in resp.data, "Expected an error banner"
    assert _rows_after(baseline) == [], "Nothing may be inserted on error"


# ------------------------------------------------------------------ #
# insert_expense query helper                                        #
# ------------------------------------------------------------------ #

class TestInsertExpenseHelper:
    def test_insert_expense_valid_input_creates_one_row_with_exact_values(self, baseline):
        from database.queries import insert_expense

        uid = _demo_user_id()
        insert_expense(uid, 250.50, "Food", "2026-12-20", "Lunch")
        rows = _rows_after(baseline)
        assert len(rows) == 1
        row = rows[0]
        assert row["user_id"] == uid
        assert row["amount"] == 250.50
        assert row["category"] == "Food"
        assert row["date"] == "2026-12-20"
        assert row["description"] == "Lunch"

    def test_insert_expense_none_description_stored_as_null(self, baseline):
        from database.queries import insert_expense

        insert_expense(_demo_user_id(), 10, "Other", "2026-12-01", None)
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["description"] is None

    def test_insert_expense_sql_injection_description_stored_verbatim(self, baseline):
        from database.queries import insert_expense

        payload = "'); DROP TABLE expenses;--"
        insert_expense(_demo_user_id(), 5, "Other", "2026-12-01", payload)
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["description"] == payload
        assert _query("SELECT COUNT(*) AS c FROM expenses")[0]["c"] >= 1, "expenses table must survive"


# ------------------------------------------------------------------ #
# Auth guard                                                         #
# ------------------------------------------------------------------ #

class TestAuthGuard:
    def test_get_logged_out_redirects_to_login(self, client):
        resp = client.get("/expenses/add")
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    def test_post_logged_out_redirects_to_login_and_inserts_nothing(self, client, baseline):
        resp = client.post("/expenses/add", data=_form())
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]
        assert _rows_after(baseline) == []


# ------------------------------------------------------------------ #
# GET form                                                           #
# ------------------------------------------------------------------ #

class TestAddExpenseForm:
    def test_get_logged_in_returns_200_with_all_fields(self, auth_client):
        resp = auth_client.get("/expenses/add")
        assert resp.status_code == 200
        for field in (b'name="amount"', b'name="category"', b'name="date"', b'name="description"'):
            assert field in resp.data, f"Missing field {field!r}"

    def test_get_form_lists_exactly_the_categories(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        select = re.search(r"<select[^>]*>(.*?)</select>", html, re.S)
        assert select, "Expected a <select> for category"
        values = re.findall(r'<option[^>]*value="([^"]*)"', select.group(1))
        values = [v for v in values if v]  # tolerate an empty placeholder
        assert sorted(values) == sorted(CATEGORIES)

    def test_get_form_every_category_has_visible_label(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        select = re.search(r"<select[^>]*>(.*?)</select>", html, re.S).group(1)
        labels = re.findall(r"<option[^>]*>\s*(.*?)\s*</option>", select, re.S)
        for cat in CATEGORIES:
            assert cat in labels, f"Category {cat} missing from select labels"

    def test_get_form_date_defaults_to_today(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        match = re.search(r'<input[^>]*name="date"[^>]*>', html) or re.search(
            r'<input[^>]*type="date"[^>]*>', html
        )
        assert match, "Expected a date input"
        assert TODAY_STR in match.group(0), "Date input should default to today"

    def test_get_form_has_cancel_link_to_profile(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        assert "Cancel" in html
        assert 'href="/profile"' in html

    def test_get_form_description_has_maxlength_200(self, auth_client):
        assert b'maxlength="200"' in auth_client.get("/expenses/add").data

    def test_get_form_amount_input_attributes(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        amount = re.search(r'<input[^>]*name="amount"[^>]*>', html)
        assert amount, "Expected amount input"
        tag = amount.group(0)
        assert 'type="number"' in tag
        assert 'step="0.01"' in tag
        assert 'min="0.01"' in tag

    def test_get_form_shows_rupee_and_never_dollar_or_pound(self, auth_client):
        html = auth_client.get("/expenses/add").data.decode()
        assert "₹" in html, "Expected rupee symbol on the form"
        assert "$" not in html, "Dollar sign must not appear"
        assert "£" not in html, "Pound sign must not appear"


# ------------------------------------------------------------------ #
# POST happy paths                                                   #
# ------------------------------------------------------------------ #

class TestAddExpenseSuccess:
    def test_post_valid_redirects_to_profile(self, auth_client):
        resp = auth_client.post("/expenses/add", data=_form())
        assert resp.status_code == 302
        assert resp.headers["Location"].endswith("/profile")

    def test_post_valid_saves_row_for_session_user(self, auth_client, baseline):
        auth_client.post("/expenses/add", data=_form(description="Saved lunch"))
        rows = _rows_after(baseline)
        assert len(rows) == 1
        row = rows[0]
        assert row["user_id"] == _demo_user_id()
        assert row["amount"] == 250.50
        assert row["category"] == "Food"
        assert row["date"] == TODAY_STR
        assert row["description"] == "Saved lunch"

    def test_post_valid_shows_success_flash_on_profile(self, auth_client):
        resp = auth_client.post("/expenses/add", data=_form(), follow_redirects=True)
        assert resp.status_code == 200
        assert b"Expense added." in resp.data

    def test_post_valid_expense_visible_in_profile_table(self, auth_client):
        desc = "UniqueProfileVisible42"
        resp = auth_client.post("/expenses/add", data=_form(description=desc), follow_redirects=True)
        assert desc.encode() in resp.data

    def test_post_valid_profile_shows_rupee_amount(self, auth_client):
        resp = auth_client.post(
            "/expenses/add", data=_form(amount="777.25", description="RupeeCheck"), follow_redirects=True
        )
        assert "₹" in resp.data.decode()
        assert b"777.25" in resp.data

    def test_post_valid_profile_totals_change(self, auth_client):
        before = auth_client.get("/profile").data
        auth_client.post("/expenses/add", data=_form(amount="1000", description="TotalsCheck"))
        after = auth_client.get("/profile").data
        assert before != after
        assert b"TotalsCheck" in after

    def test_post_valid_expense_visible_with_covering_date_filter(self, auth_client):
        desc = "UniqueFilterVisible77"
        auth_client.post("/expenses/add", data=_form(description=desc))
        resp = auth_client.get("/profile", query_string={"start_date": TODAY_STR, "end_date": TODAY_STR})
        assert resp.status_code == 200
        assert desc.encode() in resp.data

    def test_post_valid_expense_hidden_by_non_covering_date_filter(self, auth_client):
        desc = "UniqueFilterHidden88"
        auth_client.post("/expenses/add", data=_form(description=desc))
        resp = auth_client.get(
            "/profile", query_string={"start_date": "2020-01-01", "end_date": "2020-01-31"}
        )
        assert desc.encode() not in resp.data

    @pytest.mark.parametrize("category", CATEGORIES)
    def test_post_each_valid_category_accepted(self, auth_client, baseline, category):
        resp = auth_client.post("/expenses/add", data=_form(category=category))
        assert resp.status_code == 302
        rows = _rows_after(baseline)
        assert len(rows) == 1 and rows[0]["category"] == category

    @pytest.mark.parametrize(
        "amount,expected", [("100", 100.0), ("0.01", 0.01), ("99.9", 99.9), ("12.34", 12.34), ("5.00", 5.0)]
    )
    def test_post_valid_amount_formats_accepted(self, auth_client, baseline, amount, expected):
        resp = auth_client.post("/expenses/add", data=_form(amount=amount))
        assert resp.status_code == 302
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["amount"] == pytest.approx(expected)

    def test_post_yesterday_date_accepted(self, auth_client, baseline):
        resp = auth_client.post("/expenses/add", data=_form(date=YESTERDAY_STR))
        assert resp.status_code == 302
        assert _rows_after(baseline)[0]["date"] == YESTERDAY_STR

    def test_post_today_date_accepted(self, auth_client, baseline):
        resp = auth_client.post("/expenses/add", data=_form(date=TODAY_STR))
        assert resp.status_code == 302
        assert _rows_after(baseline)[0]["date"] == TODAY_STR

    def test_post_non_padded_date_stored_zero_padded(self, auth_client, baseline):
        resp = auth_client.post("/expenses/add", data=_form(date="2026-1-5"))
        assert resp.status_code == 302
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["date"] == "2026-01-05"

    @pytest.mark.parametrize("blank", ["", "   ", "\t"])
    def test_post_blank_description_stored_as_null(self, auth_client, baseline, blank):
        resp = auth_client.post("/expenses/add", data=_form(description=blank))
        assert resp.status_code == 302
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["description"] is None

    def test_post_missing_description_field_accepted_as_null(self, auth_client, baseline):
        data = _form()
        del data["description"]
        resp = auth_client.post("/expenses/add", data=data)
        assert resp.status_code == 302
        assert _rows_after(baseline)[0]["description"] is None

    def test_post_blank_description_profile_does_not_render_none(self, auth_client):
        resp = auth_client.post("/expenses/add", data=_form(description=""), follow_redirects=True)
        assert resp.status_code == 200
        assert b"None" not in resp.data, "Literal 'None' must not be rendered for NULL descriptions"

    def test_post_description_whitespace_is_stripped(self, auth_client, baseline):
        auth_client.post("/expenses/add", data=_form(description="  padded  "))
        assert _rows_after(baseline)[0]["description"] == "padded"

    def test_post_description_exactly_200_chars_accepted(self, auth_client, baseline):
        resp = auth_client.post("/expenses/add", data=_form(description="a" * 200))
        assert resp.status_code == 302
        assert _rows_after(baseline)[0]["description"] == "a" * 200

    def test_post_sql_injection_description_stored_verbatim(self, auth_client, baseline):
        payload = "'); DROP TABLE expenses;--"
        resp = auth_client.post("/expenses/add", data=_form(description=payload))
        assert resp.status_code == 302
        assert _rows_after(baseline)[0]["description"] == payload
        assert _query("SELECT COUNT(*) AS c FROM expenses")[0]["c"] >= 1

    def test_post_posted_user_id_is_ignored(self, auth_client, baseline):
        bogus = _demo_user_id() + 12345
        resp = auth_client.post("/expenses/add", data=_form(user_id=str(bogus)))
        assert resp.status_code == 302
        rows = _rows_after(baseline)
        assert len(rows) == 1
        assert rows[0]["user_id"] == _demo_user_id()

    def test_post_html_description_is_escaped_on_profile(self, auth_client):
        payload = "<script>alert(1)</script>"
        resp = auth_client.post("/expenses/add", data=_form(description=payload), follow_redirects=True)
        assert payload.encode() not in resp.data, "Description must be HTML-escaped"


# ------------------------------------------------------------------ #
# POST validation errors                                             #
# ------------------------------------------------------------------ #

class TestAddExpenseValidation:
    @pytest.mark.parametrize(
        "amount",
        ["", "   ", "0", "0.00", "-5", "-0.01", "abc", "12abc", "nan", "NaN", "inf", "-inf", "Infinity", "1e999"],
    )
    def test_post_invalid_amount_returns_400_and_inserts_nothing(self, auth_client, baseline, amount):
        resp = auth_client.post("/expenses/add", data=_form(amount=amount, description="keepme"))
        _assert_rejected(resp, baseline)
        assert b"keepme" in resp.data, "Other submitted fields must be re-filled"

    def test_post_missing_amount_field_returns_400(self, auth_client, baseline):
        data = _form()
        del data["amount"]
        _assert_rejected(auth_client.post("/expenses/add", data=data), baseline)

    @pytest.mark.parametrize("amount", ["1.001", "10.123", "0.005", "5.999"])
    def test_post_amount_more_than_two_decimals_returns_400(self, auth_client, baseline, amount):
        _assert_rejected(auth_client.post("/expenses/add", data=_form(amount=amount)), baseline)

    @pytest.mark.parametrize(
        "category", ["", "Groceries", "food", "FOOD", "'; DROP TABLE expenses;--", "<b>x</b>"]
    )
    def test_post_category_not_in_categories_returns_400(self, auth_client, baseline, category):
        _assert_rejected(auth_client.post("/expenses/add", data=_form(category=category)), baseline)

    def test_post_missing_category_field_returns_400(self, auth_client, baseline):
        data = _form()
        del data["category"]
        _assert_rejected(auth_client.post("/expenses/add", data=data), baseline)

    @pytest.mark.parametrize(
        "bad_date",
        ["", "not-a-date", "2026-13-01", "2026-02-30", "2026/12/01", "01-12-2026", "2026-12", "2026-12-01 10:00"],
    )
    def test_post_malformed_date_returns_400(self, auth_client, baseline, bad_date):
        _assert_rejected(auth_client.post("/expenses/add", data=_form(date=bad_date)), baseline)

    def test_post_missing_date_field_returns_400(self, auth_client, baseline):
        data = _form()
        del data["date"]
        _assert_rejected(auth_client.post("/expenses/add", data=data), baseline)

    @pytest.mark.parametrize(
        "future", [TOMORROW_STR, (TODAY + timedelta(days=365)).isoformat(), "2999-01-01"]
    )
    def test_post_future_date_returns_400(self, auth_client, baseline, future):
        _assert_rejected(auth_client.post("/expenses/add", data=_form(date=future)), baseline)

    def test_post_description_over_200_chars_returns_400(self, auth_client, baseline):
        _assert_rejected(auth_client.post("/expenses/add", data=_form(description="b" * 201)), baseline)

    def test_post_error_rerender_keeps_all_submitted_values(self, auth_client, baseline):
        resp = auth_client.post(
            "/expenses/add",
            data=_form(amount="-3", category="Transport", date=YESTERDAY_STR, description="Kept description"),
        )
        _assert_rejected(resp, baseline)
        html = resp.data.decode()
        assert "-3" in html
        assert YESTERDAY_STR in html
        assert "Kept description" in html
        assert re.search(r'<option[^>]*value="Transport"[^>]*selected', html), (
            "Submitted category must remain selected"
        )

    def test_post_error_rerender_keeps_non_numeric_amount_text(self, auth_client, baseline):
        resp = auth_client.post("/expenses/add", data=_form(amount="abc"))
        _assert_rejected(resp, baseline)
        assert b"abc" in resp.data

    def test_post_error_rerender_escapes_submitted_description(self, auth_client):
        payload = "<script>alert(1)</script>"
        resp = auth_client.post("/expenses/add", data=_form(amount="0", description=payload))
        assert resp.status_code == 400
        assert payload.encode() not in resp.data, "Re-rendered values must be escaped"

    def test_post_error_rerender_shows_no_dollar_or_pound(self, auth_client):
        resp = auth_client.post("/expenses/add", data=_form(amount="0"))
        assert resp.status_code == 400
        assert b"$" not in resp.data
        assert "£".encode() not in resp.data

    def test_post_error_does_not_flash_success(self, auth_client):
        resp = auth_client.post("/expenses/add", data=_form(amount="0"))
        assert b"Expense added." not in resp.data


# ------------------------------------------------------------------ #
# Profile entry point and untouched stubs                            #
# ------------------------------------------------------------------ #

class TestProfileIntegration:
    def test_profile_has_add_expense_link(self, auth_client):
        resp = auth_client.get("/profile")
        assert resp.status_code == 200
        assert b"Add expense" in resp.data
        assert b'href="/expenses/add"' in resp.data

    def test_profile_add_expense_link_target_is_reachable(self, auth_client):
        assert auth_client.get("/expenses/add").status_code == 200

    @pytest.mark.parametrize("path", ["/expenses/1/edit", "/expenses/1/delete"])
    def test_edit_and_delete_stubs_unchanged_and_modify_nothing(self, auth_client, baseline, path):
        count_before = _query("SELECT COUNT(*) AS c FROM expenses")[0]["c"]
        resp = auth_client.get(path)
        assert resp.status_code < 400, "Stub routes must still respond"
        assert _query("SELECT COUNT(*) AS c FROM expenses")[0]["c"] == count_before
        assert _rows_after(baseline) == []
