# Spec: Add Expense

## Overview
Step 7 turns the `/expenses/add` stub into a working feature. Until now every
expense in Spendly has come from `seed_db()`; a logged-in user has no way to
record their own spending, so the profile stats, transaction table, category
breakdown and date filter only ever show demo data. This step adds a form where
a logged-in user enters an amount, category, date and optional description, and
saves it as a new row in the existing `expenses` table. On success the user is
returned to `/profile`, where the new expense is immediately reflected. It is a
create-only step: no editing, deleting, or new charts.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`, `CATEGORIES` in `database/db.py`)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4/5: Profile page and its live data (where the new expense must appear)
- Step 6: Date filter (stored dates must stay exactly `YYYY-MM-DD` so range
  filtering keeps working)

## Routes
- `GET /expenses/add` — render the add-expense form (date defaults to today) — logged-in
- `POST /expenses/add` — validate the submitted form, insert the expense, flash
  a success message and redirect to `/profile`; on validation failure re-render
  the form with an error and the submitted values (HTTP 400) — logged-in

Unauthenticated requests to either method redirect to `/login` (302), matching
`/profile` and `/analytics`. The route function is still named `add_expense`
so existing `url_for('add_expense')` references stay valid.

The `/expenses/<id>/edit` and `/expenses/<id>/delete` stubs are **not** touched.
  
## Database changes
No database changes. The existing `expenses` table already has every needed
column (`user_id`, `amount REAL NOT NULL`, `category TEXT NOT NULL`,
`date TEXT NOT NULL`, `description TEXT`, `created_at` default). Verified
against `database/db.py`.

Insert logic goes in a new helper in `database/queries.py` (alongside the
Step 5 read helpers), not inline in the route.

## Templates
- **Create:** `templates/add_expense.html` — extends `base.html`; form card
  reusing the auth-page patterns (`auth-section`, `auth-container`,
  `auth-card`, `form-group`, `form-input`, `btn-submit`, `alert alert-danger`)
  with fields:
  - `amount` — `<input type="number" step="0.01" min="0.01" required>`
  - `category` — `<select>` populated from `CATEGORIES` (passed in by the route)
  - `date` — `<input type="date" required>`, default today
  - `description` — optional text input, `maxlength="200"`
  - A "Cancel" link back to `url_for('profile')`
  - Error banner when `error` is set; re-fill every field from the submitted
    values. Jinja autoescaping stays on; no `|safe`.
- **Modify:** `templates/profile.html` — add an "Add expense" link/button
  (`url_for('add_expense')`) near the transactions card title so the page is
  reachable without typing the URL.

## Files to change
- `app.py` — replace the `add_expense` stub with a `GET`/`POST` route:
  - Guard: `if not session.get("user_id"): return redirect(url_for("login"))`
  - Validation (server is the source of truth):
    - `amount`: must parse as a number, be finite, `> 0`, and have at most two
      decimal places; reject `nan`/`inf`/empty, and values that overflow to
      `inf` as a float (e.g. `1e999`).
    - `category`: must be one of `CATEGORIES` (reject anything else, including
      a tampered value).
    - `date`: must parse with `datetime.strptime(value, "%Y-%m-%d")`; normalize
      with the existing `_normalize_date()` so stored dates are always
      zero-padded `YYYY-MM-DD`. Reject future dates (later than today).
    - `description`: strip whitespace; store `None` when blank; reject longer
      than 200 characters.
  - On success: insert via the new helper, `flash("Expense added.", "success")`,
    redirect to `url_for("profile")` (PRG pattern).
  - Import `CATEGORIES` from `database.db` and the new helper from
    `database.queries`.
- `database/queries.py` — add `insert_expense(user_id, amount, category, date, description)`
  (not `add_expense`, which would clash with the route function of the same
  name in `app.py`) using one parameterized `INSERT` and `conn.commit()`,
  closing the connection in a `finally`. `user_id` always comes from the
  session, never the form.
- `templates/profile.html` — "Add expense" entry point (see Templates).
- `static/css/style.css` — only the small rules the form needs that existing
  classes don't cover (e.g. a `<select>` matching `.form-input`, and the
  "Add expense" button/link placement on the profile card). Reuse existing
  classes first.

## Files to create
- `templates/add_expense.html`
- `tests/test_add_expense.py` (see "Tests to write")

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterised queries only (`?` placeholders) — never f-strings or string
  concatenation.
- Passwords hashed with werkzeug (not touched by this step; no plain-text
  passwords anywhere).
- Use CSS variables — never hardcode hex values; add rules only to
  `static/css/style.css`, no per-page stylesheet.
- All templates extend `base.html`.
- `user_id` is taken from `session["user_id"]` only — never from a form field.
- Stored `date` must always be zero-padded `YYYY-MM-DD` (Step 6 depends on it).
- Currency is INR: any amount label or hint uses ₹, never $ or £.
- A bad submission must re-render the form with a clear error and the user's
  values preserved — never a 500 or a half-saved row.
- Do not implement the `edit`/`delete` stub routes, `/logout`, or touch
  unrelated sections of `app.py`.

## Tests to write

### Unit tests
File: `tests/test_add_expense.py`

| Function | Input | Expected output |
|---|---|---|
| `insert_expense` (query helper) | valid user_id, 250.50, "Food", "2026-12-20", "Lunch" | one new row for that user with exactly those values |
| `insert_expense` (query helper) | description `None` | row stored with `description` NULL |
| `insert_expense` (query helper) | SQL-injection-style description (`'); DROP TABLE expenses;--`) | stored verbatim as text; `expenses` table still exists |

### Route tests
`GET /expenses/add` — authenticated: 200, form shows all fields, category
`<select>` lists every item in `CATEGORIES`, date input defaults to today.

`POST /expenses/add` — authenticated:
- Valid submission: 302 to `/profile`; the expense appears in the DB for that
  user and in the profile transaction table; success flash shown.
- Non-padded date (`2026-1-5`) is stored as `2026-01-05`.
- Blank description is accepted and stored as NULL.
- Missing amount / zero / negative / non-numeric / `nan` / `inf`: 400 with error,
  nothing inserted, other submitted fields re-filled.
- More than two decimal places in amount: 400 with error.
- Category not in `CATEGORIES`: 400, nothing inserted.
- Malformed date, or a future date: 400, nothing inserted.
- Description over 200 characters: 400, nothing inserted.
- A posted `user_id` form field is ignored; the row is saved under the session user.
- New expense falls inside a Step 6 date filter that covers its date.

Unauthenticated: `GET` and `POST /expenses/add` redirect to `/login` (302) and
insert nothing.

## Definition of done
- [ ] Logged-out visit to `/expenses/add` redirects to `/login`.
- [ ] Logged-in visit shows a form with amount, category, date (defaulting to
      today) and optional description.
- [ ] The category dropdown lists exactly the categories in `CATEGORIES`.
- [ ] Submitting a valid expense redirects to `/profile` with an "Expense
      added." message, and the transaction table, total spent, transaction
      count and category breakdown all reflect it.
- [ ] The new expense appears when a date filter covering its date is applied.
- [ ] Invalid amount, category, date, or over-long description each show a
      clear error, keep the entered values, and save nothing.
- [ ] A future date is rejected.
- [ ] Blank description is accepted.
- [ ] The profile page has a working "Add expense" link to the form.
- [ ] `/expenses/<id>/edit` and `/expenses/<id>/delete` are unchanged.
- [ ] Amounts display with ₹; no `$` or `£` anywhere in the new UI.
- [ ] All SQL uses `?` placeholders; no hardcoded hex values; no new CSS file.
- [ ] `pytest` passes, including the new `tests/test_add_expense.py`.
- [ ] App starts with `python app.py` with no errors.
