"""
Tests for Spendly Step 06 — Date Filter on /profile.

Based on: .claude/specs/06-date-filter.md ("Tests to write" and
"Definition of done" sections are the source of truth).

These tests describe the CONTRACT the feature must satisfy:
- GET /profile accepts optional start_date / end_date (YYYY-MM-DD, inclusive).
- A logged-out request is redirected to /login, same as the unfiltered route.
- Filtering is read-only: it changes the three query results/rendered sections,
  never the underlying expense rows.
- Malformed dates or start_date > end_date produce exactly one validation
  error, fall back to unfiltered data for all three sections, re-render with
  200 (never 500), and echo the raw submitted values back into the inputs.
- Currency is always rendered with the Rupee sign (never $ or £).

Seed data (database/db.py, user demo@spendly.com / demo123):
    2026-12-01 Food          450.00
    2026-12-03 Transport     120.50
    2026-12-05 Bills       1500.00
    2026-12-08 Health        800.00
    2026-12-10 Entertainment 350.00
    2026-12-12 Shopping    2200.00
    2026-12-15 Other         200.00
    2026-12-18 Food           600.00
Full total: 6220.50 across 8 rows.
"""

import pytest

from database.db import get_db
from database.queries import (
    get_category_breakdown,
    get_recent_transactions,
    get_summary_stats,
)

DEMO_EMAIL = "demo@spendly.com"
DEMO_PASSWORD = "demo123"

# A date window that covers a known subset of the seed expenses:
# Transport (12-03), Bills (12-05), Health (12-08), Entertainment (12-10).
SUBSET_RANGE = {"start_date": "2026-12-03", "end_date": "2026-12-10"}
SUBSET_TOTAL = 2770.50
SUBSET_COUNT = 4

# A valid window with no matching seed expenses at all.
EMPTY_RANGE = {"start_date": "2027-06-01", "end_date": "2027-06-30"}

# A window that fully encloses every seed expense.
FULL_RANGE = {"start_date": "2026-12-01", "end_date": "2026-12-18"}


# --------------------------------------------------------------------- #
# Helpers                                                                #
# --------------------------------------------------------------------- #

def _demo_user_id():
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT id FROM users WHERE email = ?", (DEMO_EMAIL,)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None, "Seed demo user must exist for these tests"
    return row["id"]


def _count_expenses_for_user(user_id):
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM expenses WHERE user_id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()
    return row["n"]


def _login_as_demo(client):
    return client.post(
        "/login", data={"email": DEMO_EMAIL, "password": DEMO_PASSWORD}
    )


@pytest.fixture
def auth_client(client):
    """Test client logged in as the seeded demo user."""
    _login_as_demo(client)
    return client


@pytest.fixture
def tie_break_user():
    """A throwaway user with two categories tied on the same day, plus a
    higher-total expense for one of those categories *outside* the range
    under test, so a test can prove the tie-break AND the filter-scoping
    both work together. Cleans up its own rows afterwards.
    """
    email = "date-filter-tie-break@spendly.com"
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Tie Break", email, "not-a-real-hash"),
        )
        user_id = cursor.lastrowid
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                # Tied on the in-range day: Bills 500 vs Health 500.
                (user_id, 500.0, "Bills", "2030-01-01", "Tie A"),
                (user_id, 500.0, "Health", "2030-01-01", "Tie B"),
                # Outside the range under test — would make Health the
                # outright winner (1500) if the filter leaked this row in.
                (user_id, 1000.0, "Health", "2030-02-01", "Not in range"),
            ],
        )
        conn.commit()
        yield user_id
    finally:
        conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()


# --------------------------------------------------------------------- #
# Unit tests: get_summary_stats / get_recent_transactions /             #
# get_category_breakdown with start_date / end_date                     #
# --------------------------------------------------------------------- #

class TestSummaryStatsDateFilter:
    def test_subset_range_computes_only_within_bounds(self):
        stats = get_summary_stats(_demo_user_id(), **SUBSET_RANGE)
        assert stats["total_spent"] == SUBSET_TOTAL
        assert stats["transaction_count"] == SUBSET_COUNT
        assert stats["top_category"] == "Bills", (
            "Bills (1500.00) has the highest total within the subset window"
        )

    def test_range_with_no_matches_returns_zeroed_defaults(self):
        stats = get_summary_stats(_demo_user_id(), **EMPTY_RANGE)
        assert stats == {
            "total_spent": 0,
            "transaction_count": 0,
            "top_category": "—",  # em dash, per spec's no-expenses default
        }

    def test_tied_categories_break_alphabetically_within_range(self, tie_break_user):
        # Within the range, Bills and Health are tied at 500 each -> "Bills"
        # wins alphabetically. The out-of-range Health expense must NOT be
        # counted, otherwise Health would win outright (1500).
        stats = get_summary_stats(
            tie_break_user, start_date="2030-01-01", end_date="2030-01-01"
        )
        assert stats["top_category"] == "Bills"
        assert stats["total_spent"] == 1000.0
        assert stats["transaction_count"] == 2

    def test_start_date_only_filters_lower_bound(self):
        # Other (12-15, 200.00) + Food (12-18, 600.00) = 800.00
        stats = get_summary_stats(_demo_user_id(), start_date="2026-12-15")
        assert stats["total_spent"] == 800.0
        assert stats["transaction_count"] == 2

    def test_end_date_only_filters_upper_bound(self):
        # Food (12-01, 450.00) + Transport (12-03, 120.50) = 570.50
        stats = get_summary_stats(_demo_user_id(), end_date="2026-12-03")
        assert stats["total_spent"] == 570.50
        assert stats["transaction_count"] == 2

    def test_single_day_range_returns_only_that_days_expense(self):
        stats = get_summary_stats(
            _demo_user_id(), start_date="2026-12-03", end_date="2026-12-03"
        )
        assert stats["total_spent"] == 120.50
        assert stats["transaction_count"] == 1
        assert stats["top_category"] == "Transport"

    def test_boundary_expenses_on_start_and_end_day_are_included(self):
        # SUBSET_RANGE starts and ends exactly on expense dates (12-03, 12-10).
        stats = get_summary_stats(_demo_user_id(), **SUBSET_RANGE)
        assert stats["transaction_count"] == SUBSET_COUNT

    def test_no_dates_passed_matches_unfiltered_call(self):
        user_id = _demo_user_id()
        assert get_summary_stats(user_id, start_date=None, end_date=None) == (
            get_summary_stats(user_id)
        )

    def test_full_range_matches_unfiltered_totals(self):
        user_id = _demo_user_id()
        assert get_summary_stats(user_id, **FULL_RANGE) == get_summary_stats(user_id)


class TestRecentTransactionsDateFilter:
    def test_subset_range_returns_only_in_range_rows_newest_first(self):
        transactions = get_recent_transactions(_demo_user_id(), **SUBSET_RANGE)
        assert [t["date"] for t in transactions] == [
            "10 Dec 2026",
            "08 Dec 2026",
            "05 Dec 2026",
            "03 Dec 2026",
        ]

    def test_range_with_no_matches_returns_empty_list(self):
        assert get_recent_transactions(_demo_user_id(), **EMPTY_RANGE) == []

    def test_boundary_expenses_on_start_and_end_day_are_included(self):
        dates = [t["date"] for t in get_recent_transactions(_demo_user_id(), **SUBSET_RANGE)]
        assert "03 Dec 2026" in dates
        assert "10 Dec 2026" in dates

    def test_start_date_only_filters_lower_bound(self):
        transactions = get_recent_transactions(_demo_user_id(), start_date="2026-12-15")
        assert [t["date"] for t in transactions] == ["18 Dec 2026", "15 Dec 2026"]

    def test_end_date_only_filters_upper_bound(self):
        transactions = get_recent_transactions(_demo_user_id(), end_date="2026-12-03")
        assert [t["date"] for t in transactions] == ["03 Dec 2026", "01 Dec 2026"]

    def test_single_day_range_returns_one_row(self):
        transactions = get_recent_transactions(
            _demo_user_id(), start_date="2026-12-03", end_date="2026-12-03"
        )
        assert len(transactions) == 1
        assert transactions[0]["category"] == "Transport"

    def test_row_limit_still_applies_under_filter_but_count_covers_full_range(self):
        # SUBSET_RANGE has 4 matching rows; cap the limit at 2 and confirm
        # only the newest 2 are returned, while the overall stats count for
        # the same range still reflects all 4 (count may exceed rows shown).
        user_id = _demo_user_id()
        limited = get_recent_transactions(user_id, limit=2, **SUBSET_RANGE)
        assert len(limited) == 2
        assert [t["category"] for t in limited] == ["Entertainment", "Health"]

        full_count = get_summary_stats(user_id, **SUBSET_RANGE)["transaction_count"]
        assert full_count == SUBSET_COUNT
        assert full_count > len(limited)

    def test_no_dates_passed_matches_unfiltered_call(self):
        user_id = _demo_user_id()
        assert get_recent_transactions(user_id, start_date=None, end_date=None) == (
            get_recent_transactions(user_id)
        )


class TestCategoryBreakdownDateFilter:
    def test_subset_range_returns_only_categories_present_in_range(self):
        breakdown = get_category_breakdown(_demo_user_id(), **SUBSET_RANGE)
        names = {row["name"] for row in breakdown}
        assert names == {"Transport", "Bills", "Health", "Entertainment"}

    def test_pct_values_are_ints_summing_to_100(self):
        breakdown = get_category_breakdown(_demo_user_id(), **SUBSET_RANGE)
        assert all(isinstance(row["pct"], int) for row in breakdown)
        assert sum(row["pct"] for row in breakdown) == 100

    def test_range_with_no_matches_returns_empty_list(self):
        assert get_category_breakdown(_demo_user_id(), **EMPTY_RANGE) == []

    def test_single_day_range_returns_one_category_at_100_percent(self):
        breakdown = get_category_breakdown(
            _demo_user_id(), start_date="2026-12-03", end_date="2026-12-03"
        )
        assert [row["name"] for row in breakdown] == ["Transport"]
        assert breakdown[0]["pct"] == 100

    def test_start_date_only_filters_lower_bound(self):
        breakdown = get_category_breakdown(_demo_user_id(), start_date="2026-12-15")
        assert {row["name"] for row in breakdown} == {"Other", "Food"}

    def test_end_date_only_filters_upper_bound(self):
        breakdown = get_category_breakdown(_demo_user_id(), end_date="2026-12-03")
        assert {row["name"] for row in breakdown} == {"Food", "Transport"}

    def test_no_dates_passed_matches_unfiltered_call(self):
        user_id = _demo_user_id()
        assert get_category_breakdown(user_id, start_date=None, end_date=None) == (
            get_category_breakdown(user_id)
        )


# --------------------------------------------------------------------- #
# Route tests: GET /profile?start_date=...&end_date=...                 #
# --------------------------------------------------------------------- #

class TestProfileDateFilterAuthGuard:
    def test_unauthenticated_request_with_filter_params_redirects_to_login(self, client):
        response = client.get("/profile", query_string=SUBSET_RANGE)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/login"), (
            "Filtered /profile must guard access exactly like the unfiltered route"
        )

    def test_unauthenticated_request_body_not_rendered(self, client):
        response = client.get("/profile", query_string=SUBSET_RANGE)
        html = response.get_data(as_text=True)
        assert "₹" not in html, "No profile content should leak to a logged-out request"


class TestProfileDateFilterHappyPath:
    def test_no_query_params_shows_full_unfiltered_history(self, auth_client):
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "₹6,220.50" in html

    def test_valid_range_covering_all_expenses_matches_unfiltered_total(self, auth_client):
        html = auth_client.get(
            "/profile", query_string=FULL_RANGE
        ).get_data(as_text=True)
        assert "₹6,220.50" in html

    def test_valid_range_covering_known_subset_shows_subset_total_only(self, auth_client):
        response = auth_client.get("/profile", query_string=SUBSET_RANGE)
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "₹2,770.50" in html
        assert "₹6,220.50" not in html, "Full-history total must not leak through a filter"

    def test_valid_range_covering_no_expenses_shows_zero_and_empty_state(self, auth_client):
        response = auth_client.get("/profile", query_string=EMPTY_RANGE)
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "₹0.00" in html
        assert "No expenses yet." in html
        assert "Start date must be" not in html
        assert "YYYY-MM-DD" not in html, "An empty-but-valid range must not show a validation error"

    def test_start_date_only_filters_one_side(self, auth_client):
        html = auth_client.get(
            "/profile", query_string={"start_date": "2026-12-15"}
        ).get_data(as_text=True)
        assert "₹800.00" in html

    def test_end_date_only_filters_one_side(self, auth_client):
        html = auth_client.get(
            "/profile", query_string={"end_date": "2026-12-03"}
        ).get_data(as_text=True)
        assert "₹570.50" in html

    def test_single_day_range_shows_only_that_days_total(self, auth_client):
        html = auth_client.get(
            "/profile",
            query_string={"start_date": "2026-12-03", "end_date": "2026-12-03"},
        ).get_data(as_text=True)
        assert "₹120.50" in html

    def test_non_padded_date_is_normalized_and_accepted(self, auth_client):
        response = auth_client.get(
            "/profile",
            query_string={"start_date": "2026-12-3", "end_date": "2026-12-10"},
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "₹2,770.50" in html
        assert 'value="2026-12-03"' in html, "2026-12-3 must be normalized to 2026-12-03"

    def test_applied_filter_values_are_redisplayed_in_inputs(self, auth_client):
        html = auth_client.get("/profile", query_string=SUBSET_RANGE).get_data(as_text=True)
        assert 'value="2026-12-03"' in html
        assert 'value="2026-12-10"' in html

    def test_filtered_response_only_ever_shows_rupee_symbol(self, auth_client):
        html = auth_client.get("/profile", query_string=SUBSET_RANGE).get_data(as_text=True)
        assert "₹" in html
        assert "$" not in html
        assert "£" not in html

    def test_empty_string_params_behave_like_missing_params(self, auth_client):
        html = auth_client.get(
            "/profile", query_string={"start_date": "", "end_date": ""}
        ).get_data(as_text=True)
        assert "₹6,220.50" in html


class TestProfileDateFilterValidation:
    def test_malformed_start_date_shows_error_and_falls_back_to_unfiltered(self, auth_client):
        response = auth_client.get("/profile", query_string={"start_date": "not-a-date"})
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "YYYY-MM-DD" in html, "A clear validation error should name the expected format"
        assert "₹6,220.50" in html, "Sections must fall back to unfiltered data on error"
        assert 'value="not-a-date"' in html, "The raw submitted value must be redisplayed"

    def test_malformed_end_date_shows_error_and_falls_back_to_unfiltered(self, auth_client):
        response = auth_client.get("/profile", query_string={"end_date": "banana"})
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "YYYY-MM-DD" in html
        assert "₹6,220.50" in html

    def test_invalid_calendar_date_rejected(self, auth_client):
        # 2026-13-45 is not a real date even though it matches YYYY-MM-DD shape.
        response = auth_client.get("/profile", query_string={"start_date": "2026-13-45"})
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "YYYY-MM-DD" in html
        assert "₹6,220.50" in html

    def test_wrong_format_date_rejected(self, auth_client):
        # Day/Month/Year ordering is not the accepted format.
        response = auth_client.get("/profile", query_string={"start_date": "03/12/2026"})
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "YYYY-MM-DD" in html

    def test_sql_injection_style_input_is_rejected_without_crashing(self, auth_client):
        response = auth_client.get(
            "/profile", query_string={"start_date": "' OR 1=1 --"}
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "YYYY-MM-DD" in html
        assert "₹6,220.50" in html, "Unfiltered fallback data must still render correctly"

    def test_very_long_input_is_rejected_without_crashing(self, auth_client):
        response = auth_client.get(
            "/profile", query_string={"start_date": "2026-01-01" * 500}
        )
        assert response.status_code == 200

    def test_start_after_end_shows_single_error_and_preserves_both_inputs(self, auth_client):
        response = auth_client.get(
            "/profile",
            query_string={"start_date": "2026-12-20", "end_date": "2026-12-01"},
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "on or before" in html.lower(), "Expect an order-validation message"
        assert "₹6,220.50" in html, "Falls back to unfiltered data, not a 500 or blank page"
        assert 'value="2026-12-20"' in html
        assert 'value="2026-12-01"' in html

    def test_equal_start_and_end_is_not_an_order_error(self, auth_client):
        # start_date == end_date is explicitly a valid single-day range, not
        # a "start after end" validation failure.
        response = auth_client.get(
            "/profile",
            query_string={"start_date": "2026-12-03", "end_date": "2026-12-03"},
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert "on or before" not in html.lower()
        assert "YYYY-MM-DD" not in html

    def test_one_malformed_value_produces_exactly_one_error_message(self, auth_client):
        response = auth_client.get(
            "/profile", query_string={"start_date": "nope", "end_date": "also-nope"}
        )
        html = response.get_data(as_text=True)
        assert response.status_code == 200
        assert html.count("YYYY-MM-DD") == 1, "Spec calls for one combined filter_error, not two"


class TestProfileDateFilterClearAndLayout:
    def test_clear_link_targets_unfiltered_profile_url(self, auth_client):
        html = auth_client.get("/profile", query_string=SUBSET_RANGE).get_data(as_text=True)
        assert 'href="/profile"' in html, (
            "A Clear link back to the plain /profile URL must be present when a filter is applied"
        )

    def test_requesting_plain_profile_after_filter_shows_full_history_again(self, auth_client):
        auth_client.get("/profile", query_string=SUBSET_RANGE)
        html = auth_client.get("/profile").get_data(as_text=True)
        assert "₹6,220.50" in html, "Clearing the filter must restore the all-time view"

    def test_filter_inputs_appear_before_summary_total_in_page_order(self, auth_client):
        html = auth_client.get("/profile", query_string=SUBSET_RANGE).get_data(as_text=True)
        filter_input_pos = html.find('name="start_date"')
        total_pos = html.find("₹2,770.50")
        assert filter_input_pos != -1, "start_date input must be present"
        assert total_pos != -1, "Filtered total must be rendered"
        assert filter_input_pos < total_pos, "Filter form must sit above the stats row"


# --------------------------------------------------------------------- #
# DB side-effect tests: filtering must never mutate expense data        #
# --------------------------------------------------------------------- #

class TestProfileDateFilterIsReadOnly:
    def test_valid_filter_request_does_not_change_row_count(self, auth_client):
        user_id = _demo_user_id()
        before = _count_expenses_for_user(user_id)
        auth_client.get("/profile", query_string=SUBSET_RANGE)
        after = _count_expenses_for_user(user_id)
        assert before == after == 8

    def test_invalid_filter_request_does_not_change_row_count(self, auth_client):
        user_id = _demo_user_id()
        before = _count_expenses_for_user(user_id)
        auth_client.get(
            "/profile",
            query_string={"start_date": "garbage", "end_date": "garbage"},
        )
        after = _count_expenses_for_user(user_id)
        assert before == after

    def test_empty_range_request_does_not_change_row_count(self, auth_client):
        user_id = _demo_user_id()
        before = _count_expenses_for_user(user_id)
        auth_client.get("/profile", query_string=EMPTY_RANGE)
        after = _count_expenses_for_user(user_id)
        assert before == after

    def test_filtering_does_not_alter_underlying_expense_amounts(self, auth_client):
        user_id = _demo_user_id()
        before_total = get_summary_stats(user_id)["total_spent"]
        auth_client.get("/profile", query_string=SUBSET_RANGE)
        after_total = get_summary_stats(user_id)["total_spent"]
        assert before_total == after_total == 6220.50
