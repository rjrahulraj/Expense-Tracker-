# Spec: Date Filter

## Overview
Step 6 adds a date-range filter to the `/profile` page. Since Step 5, the
summary stats, recent transactions, and category breakdown all reflect a
user's *entire* expense history with no way to narrow it down. This step
lets a logged-in user pick a start and end date (or clear back to all-time)
and see all three dynamic sections recompute for just that window, using the
existing `expenses.date` column. It is a read-only filtering step — no new
tables, no editing of expenses, no charting.

## Depends on
- Step 1: Database setup (`expenses` table with a `date` column)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4: Profile page static UI (page layout and sections already exist)
- Step 5: Backend routes for profile page (`database/queries.py` helpers and
  live data wiring already exist)

## Routes
No new routes. `GET /profile` is modified to accept two optional query
string parameters:
- `start_date` — `YYYY-MM-DD`, inclusive lower bound
- `end_date` — `YYYY-MM-DD`, inclusive upper bound

Both optional and independent (either, both, or neither may be supplied).
A single-day range (`start_date == end_date`) is valid.
Access level: logged-in only (unchanged from Step 4/5).

## Database changes
No database changes. Filtering uses the existing `expenses.date` column
(`TEXT`, `YYYY-MM-DD`), which supports lexicographic range comparison with
`?` placeholders.

**Assumption:** every stored `expenses.date` is date-only, exactly
`YYYY-MM-DD` (zero-padded, no time suffix). Seed data and any insert path
must keep this true, otherwise `date <= end_date` would drop rows on the
end day.

## Templates
- **Modify:** `templates/profile.html`
  - Add a date filter form (`GET`, no `action`, so it submits to
    `/profile`) **above the stats row**, so it visibly sits over everything
    it controls:
    - `<input type="date" name="start_date">` and
      `<input type="date" name="end_date">`, each pre-filled with the
      value the route passes in (`value="{{ start_date or '' }}"` etc.).
    - Optional light client-side guard: `max="{{ end_date }}"` on start,
      `min="{{ start_date }}"` on end when set. Server validation remains
      the source of truth.
    - Submit button reusing `btn-submit` (or the closest existing class).
    - A "Clear" link (`<a href="{{ url_for('profile') }}">`) that resets to
      the unfiltered, all-time view.
    - If `filter_error` is set, show it using the existing error-message
      styling from `login.html`/`register.html`.
  - Jinja autoescaping stays on; never use `|safe` on submitted values.
  - No structural change to the stats row, transaction table, or category
    breakdown — they keep rendering whatever the route passes in.

## Files to change
- `app.py`
  - Add `from datetime import datetime` (needed in `app.py` itself).
  - In `profile()`:
    - Read `start_date` and `end_date` from `request.args`; strip
      whitespace; treat blank/missing as `None`.
    - Validate each present value with
      `datetime.strptime(value, "%Y-%m-%d")`. **On success, normalize to
      `parsed.date().isoformat()`** and use that normalized string for
      queries (so `2026-1-5` becomes `2026-01-05`).
    - Produce **one** combined `filter_error` string if any value is
      malformed, or if `start_date > end_date` (compare normalized values).
      Message examples: "Enter dates as YYYY-MM-DD." /
      "Start date must be on or before end date."
    - **On any `filter_error`:** re-render (no redirect, HTTP 200), run all
      three queries **unfiltered** (`None`, `None`), and pass the **raw
      submitted values** back as `start_date` / `end_date` so the user can
      correct them.
    - **On success:** pass the normalized values (or `None`) into
      `get_summary_stats`, `get_recent_transactions`, and
      `get_category_breakdown`, and pass the same values to the template.
    - Always pass `filter_error` (or `None`) to the template.
- `database/queries.py` — add optional `start_date=None, end_date=None`
  keyword arguments to `get_summary_stats`, `get_recent_transactions`, and
  `get_category_breakdown`. Build the `WHERE` clause conditionally:
  - Always filter by `user_id = ?`.
  - If `start_date` is given, add `AND date >= ?`.
  - If `end_date` is given, add `AND date <= ?`.
  - Keep every value parameterized; never interpolate dates into the SQL
    string.
  - `get_recent_transactions`: any row limit from Step 5 **still applies**
    under a filter (rows are the newest N within the range). Stats totals
    and counts cover the *whole* range, so the count may exceed the rows
    shown.
  - `get_summary_stats`: `top_category` ties are broken by highest total,
    then alphabetical by category name.
- `templates/profile.html` — filter form as described under Templates.
- `static/css/style.css` — styling for the new filter form (layout for the
  two date inputs, submit button, and clear link), reusing existing
  `form-group` / `form-input` / `btn-submit` classes where they fit.

## Files to create
- `tests/test_date_filter.py` (see "Tests to write")

## New dependencies
No new packages. Standard-library `datetime` only.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterised queries only (`?` placeholders) — never f-strings or string
  concatenation, including for the conditional date clauses.
- Use CSS variables — never hardcode hex values; add new filter-form rules
  only to `static/css/style.css`.
- All templates extend `base.html` (unchanged — `profile.html` already does).
- A malformed date or `start_date > end_date` must re-render `/profile` with
  a clear error and unfiltered data, and must not raise an unhandled
  exception or 500.
- An empty result set for the selected range must render the existing
  "No expenses yet." empty states, not an error.
- Currency must always display as ₹ — never £ or $ (unchanged from Step 5).
- Don't touch `/expenses/*` stub routes, `/logout`, or unrelated sections of
  `app.py`.

## Tests to write

### Unit tests
File: `tests/test_date_filter.py`

| Function | Input | Expected output |
|---|---|---|
| `get_summary_stats` | `user_id`, range covering a subset of seed expenses | `total_spent`/`transaction_count`/`top_category` computed only from expenses within `[start_date, end_date]` |
| `get_summary_stats` | `user_id`, range with no matching expenses | `{"total_spent": 0, "transaction_count": 0, "top_category": "—"}` |
| `get_summary_stats` | two categories with equal totals | `top_category` is the alphabetically first |
| `get_recent_transactions` | `user_id`, range covering a subset | only expenses within range, still newest-first |
| `get_category_breakdown` | `user_id`, range covering a subset | only categories present in range; `pct` values are integers summing to 100 |
| all three | expense dated exactly on `start_date` / exactly on `end_date` | both boundary expenses included |
| all three | only `start_date` passed / only `end_date` passed | bound applied on that side only |
| all three | `start_date == end_date` | only that day's expenses |
| all three | no `start_date`/`end_date` passed | identical output to Step 5 (unfiltered) behaviour |

### Route tests
`GET /profile?start_date=...&end_date=...` — authenticated as seed user:
- Valid range covering all seed expenses: stats/table/breakdown match Step
  5's unfiltered totals.
- Valid range covering none of the seed expenses: 200, ₹0.00 total, 0
  transactions, "No expenses yet." shown, no error.
- Valid range covering a known subset: totals match the subset only.
- Only `start_date` supplied; only `end_date` supplied: each filters one
  side only.
- Non-padded input (`2026-1-5`): accepted and treated as `2026-01-05`.
- Malformed `start_date` (e.g. `not-a-date`): 200, validation error shown,
  all sections still render with unfiltered data, no 500.
- Injection-style input (`start_date=' OR 1=1 --`): 200, validation error,
  no SQL error.
- `start_date` after `end_date`: 200, validation error shown, sections
  render unfiltered, and the submitted values are redisplayed in the inputs.
- Applied valid filter: response HTML contains `value="<start>"` and
  `value="<end>"`.
- Filtered response still shows ₹ and never £ or $.
- No query params at all: behaves exactly like Step 5 (full history).

`GET /profile?start_date=...` — unauthenticated:
- Redirects to `/login` (302), same as the unfiltered route.

## Definition of done
- [ ] Visiting `/profile` with no query params shows the full, unfiltered
      history exactly as it did after Step 5.
- [ ] Submitting a start and end date that cover only some seed expenses
      updates total spent, transaction count, top category, the
      transaction table, and the category breakdown to match only that
      subset.
- [ ] Expenses dated exactly on the start or end date are included.
- [ ] Either date can be supplied alone; a single-day range works.
- [ ] A range with no matching expenses shows ₹0.00, 0 transactions, and
      "No expenses yet." in both the table and breakdown, with no error
      page.
- [ ] An invalid date or a start date after the end date shows one
      validation error, unfiltered data, and the entered values still in
      the inputs; no crash.
- [ ] After applying a valid filter and reloading/resubmitting, the date
      inputs still show the applied `start_date` and `end_date`.
- [ ] Clicking "Clear" returns to the unfiltered, all-time view.
- [ ] Filter form sits above the stats row.
- [ ] All amounts still display with the ₹ symbol.
- [ ] No new tables/columns; all date comparisons use parameterized queries.
- [ ] No per-page CSS file created; no hardcoded hex values.
- [ ] `pytest` passes, including the new `tests/test_date_filter.py`.
- [ ] App starts and runs with `python app.py` with no errors.