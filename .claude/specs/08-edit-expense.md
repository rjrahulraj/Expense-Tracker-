# Spec: Edit Expense

## Overview
Step 8 turns the `/expenses/<id>/edit` stub into a working feature. Since Step 7
a user can add expenses, but a typo in an amount, category or date can only be
fixed by living with it. This step adds an "Edit" link to every row of the
profile transactions table and a pre-filled form where the owner can change an
expense's amount, category, date and description. On success the user is
returned to `/profile` with the change reflected in the stats, table, category
breakdown and any active date filter. It is an update-only step: no deleting
(Step 9), no bulk edit, no new charts.

## Depends on
- Step 1: Database setup (`expenses` table, `get_db()`, `CATEGORIES` in `database/db.py`)
- Step 3: Login and Logout (`session["user_id"]`)
- Step 4/5: Profile page and its transactions table (where the Edit links go)
- Step 6: Date filter (stored dates must stay exactly `YYYY-MM-DD`)
- Step 7: Add expense (the validation rules, `add_expense.html` form pattern and
  `insert_expense` helper this step mirrors)

## Routes
- `GET /expenses/<int:id>/edit` — render the add-expense-style form pre-filled
  with the expense's current values — logged-in, owner only
- `POST /expenses/<int:id>/edit` — validate the submitted form with the same
  rules as Step 7, update the row, flash "Expense updated." and redirect to
  `/profile`; on validation failure re-render the form with an error and the
  submitted values (HTTP 400) — logged-in, owner only

Access rules, checked in this order:
1. Not logged in (either method) → redirect to `/login` (302).
2. Logged in but no expense with that `id` exists, **or it belongs to another
   user** → `abort(404)`. Both cases must be indistinguishable so a user cannot
   probe which ids exist.
3. Otherwise proceed.

The route function stays named `edit_expense` (existing `url_for('edit_expense')`
references stay valid). `/expenses/<id>/delete` is **not** touched.

## Database changes
No database changes. The existing `expenses` table already has every needed
column (`id`, `user_id`, `amount`, `category`, `date`, `description`).
Verified against `database/db.py`.

New helpers in `database/queries.py`:
- `get_expense_by_id(user_id, expense_id)` — returns
  `{"id", "amount", "category", "date", "description"}` for that expense **only
  if it belongs to `user_id`**, else `None`. `date` is the raw stored
  `YYYY-MM-DD` (not the display format used by `get_recent_transactions`).
- `update_expense(user_id, expense_id, amount, category, date, description)` —
  one parameterized `UPDATE ... WHERE id = ? AND user_id = ?`; returns the
  number of rows changed. The `user_id` condition is mandatory even though the
  route has already checked ownership.

`get_recent_transactions` additionally returns each expense's `id` so the
profile template can build Edit links (see "Files to change").

## Templates
- **Create:** `templates/edit_expense.html` — extends `base.html`; same layout
  and classes as `add_expense.html` (`auth-section`, `auth-container`,
  `auth-card`, `form-group`, `form-input`, `btn-submit`, `alert alert-danger`)
  with title "Edit expense", the same four fields (`amount`, `category`
  `<select>` from `CATEGORIES`, `date` with `max="{{ today }}"`, optional
  `description` with `maxlength="200"`), a "Save changes" button, and a "Cancel"
  link to `url_for('profile')`. The form posts to
  `url_for('edit_expense', id=expense_id)`. Fields are pre-filled with the
  stored values on GET and with the submitted values after a validation error.
  Autoescape stays on; no `|safe`.
- **Modify:** `templates/profile.html` — add an actions column to the
  "Recent transactions" table: an empty-titled `<th>` and, per row, an "Edit"
  link to `url_for('edit_expense', id=expense.id)`.

## Files to change
- `app.py`
  - Replace the `edit_expense` stub with the `GET`/`POST` route described above.
    Import `abort` from `flask`, and the two new helpers from `database.queries`.
  - Extract the amount/category/date/description validation currently inline in
    `add_expense()` into one shared private helper (e.g.
    `_validate_expense_form(form, today)` returning the cleaned values or an
    error message) and call it from **both** routes, so the two forms cannot
    drift apart. This refactor must not change `add_expense` behaviour — every
    Step 7 test must still pass untouched.
- `database/queries.py` — add `get_expense_by_id` and `update_expense`; add
  `"id"` to the dicts returned by `get_recent_transactions`.
- `templates/profile.html` — actions column with Edit links.
- `static/css/style.css` — only what the new column needs (e.g. a small
  `.profile-row-action` link style using existing colour variables, and
  `.profile-table` adjustments so the extra column does not overflow on mobile).
- `tests/test_backend_connection.py` — the existing assertion at line 65,
  `set(t.keys()) == {"date", "description", "category", "amount"}`, pins the
  old return shape; update it to include `"id"`. This is the only existing test
  that should change.

## Files to create
- `templates/edit_expense.html`
- `tests/test_08-edit-expense.py` (see "Tests to write")

## New dependencies
No new dependencies.

## Rules for implementation
- No SQLAlchemy or ORMs.
- Parameterised queries only (`?` placeholders) — never f-strings or string
  concatenation, including the `UPDATE`.
- Passwords hashed with werkzeug (not touched by this step; no plain-text
  passwords anywhere).
- Use CSS variables — never hardcode hex values; add rules only to
  `static/css/style.css`, no per-page stylesheet.
- All templates extend `base.html`.
- Ownership is enforced in SQL (`WHERE id = ? AND user_id = ?`) for both the
  read and the update, with `user_id` taken from `session["user_id"]` only —
  never from the URL or a form field. A posted `user_id` must be ignored.
- Another user's expense and a non-existent id both return 404, never 403 and
  never a different message.
- Validation rules are identical to Step 7: amount finite, `> 0`, at most 2
  decimals and not overflowing to `inf`; category in `CATEGORIES`; date valid,
  normalized to zero-padded `YYYY-MM-DD` and **not in the future**; description
  at most 200 characters, blank stored as NULL. Do not weaken or fork them.
- Seed data note: the demo user's seeded expenses are dated up to 2026-12-18,
  which can be later than today. Editing one therefore requires choosing a
  non-future date; this is accepted behaviour, not a bug.
- Editing must never change an expense's `id`, `user_id` or `created_at`.
- A bad submission must re-render the form with a clear error and the user's
  values preserved — never a 500 or a half-saved row.
- Currency is INR: any amount label or hint uses ₹, never $ or £.
- Do not implement `/expenses/<id>/delete`, `/logout` changes, or touch
  unrelated sections of `app.py`.

## Tests to write

### Unit tests
File: `tests/test_08-edit-expense.py`

| Function | Input | Expected output |
|---|---|---|
| `get_expense_by_id` | owner's user_id + an expense id | dict with `id`, `amount`, `category`, raw `YYYY-MM-DD` `date`, `description` |
| `get_expense_by_id` | a different user's id for that expense | `None` |
| `get_expense_by_id` | non-existent expense id | `None` |
| `update_expense` | owner, new values | returns 1; row now holds the new values; `id`, `user_id`, `created_at` unchanged |
| `update_expense` | a different user's id for that expense | returns 0; row unchanged |
| `update_expense` | description `None` | stored as NULL |
| `update_expense` | SQL-injection-style description (`'); DROP TABLE expenses;--`) | stored verbatim; `expenses` table still exists |
| `get_recent_transactions` | demo user | every item has an `id` matching a real `expenses.id` |

### Route tests
`GET /expenses/<id>/edit` — authenticated as the owner:
- 200; form shows all four fields pre-filled with the stored values (amount,
  selected category, raw ISO date, description); category `<select>` lists every
  item in `CATEGORIES`; form action points at this expense's edit URL; Cancel
  link goes to `/profile`; ₹ shown and no `$`/`£`.
- Expense with NULL description: description input renders empty, not "None".

`POST /expenses/<id>/edit` — authenticated as the owner:
- Valid change: 302 to `/profile`; DB row updated; "Expense updated." flash;
  the profile table, total spent and category breakdown reflect the new values.
- Changing the category moves the amount between breakdown categories.
- Non-padded date (`2026-1-5`) is stored as `2026-01-05`.
- Blank description is stored as NULL and `/profile` does not render "None".
- Submitting the unchanged values succeeds (no-op update).
- Missing/zero/negative/non-numeric/`nan`/`inf`/`1e999` amount, more than 2
  decimals: 400 with error, row unchanged, submitted values re-filled.
- Category not in `CATEGORIES`: 400, row unchanged.
- Malformed or future date: 400, row unchanged.
- Description over 200 characters: 400, row unchanged.
- A posted `user_id` field is ignored; the row stays with its owner.
- Edited expense stays visible under a Step 6 date filter that covers its new
  date, and disappears from one that covers only its old date.

Access control:
- Logged-out `GET` and `POST` to `/expenses/<id>/edit`: 302 to `/login`, nothing
  changed.
- Logged in as user B, `GET` and `POST` to user A's expense: 404, A's row
  unchanged.
- Logged in, non-existent id: 404 (same response as another user's expense).

Profile page:
- Each transaction row has an Edit link whose href is that expense's
  `/expenses/<id>/edit`.
- Step 7 behaviour is unchanged: all `tests/test_07-add-expense.py` and
  `tests/test_add_expense.py` tests still pass.

## Definition of done
- [ ] Every row in the profile transactions table has an "Edit" link to
      `/expenses/<id>/edit`.
- [ ] Logged-out visit to `/expenses/<id>/edit` redirects to `/login`.
- [ ] Logged-in owner sees the form pre-filled with the expense's current
      amount, category, date and description.
- [ ] Saving a valid change redirects to `/profile` with an "Expense updated."
      message, and the transaction table, total spent, top category and
      category breakdown all reflect it.
- [ ] A date filter on `/profile` applies to the edited expense using its new
      date.
- [ ] Invalid amount, category, date, future date, or over-long description
      each show a clear error, keep the entered values, and save nothing.
- [ ] A blank description is accepted, stored as empty, and shown as "—", not
      "None".
- [ ] Editing another user's expense, or an id that does not exist, returns a
      404 page and changes nothing.
- [ ] `id`, `user_id` and `created_at` of an edited expense are unchanged.
- [ ] `/expenses/<id>/delete` still returns its Step 9 stub.
- [ ] Adding an expense (Step 7) behaves exactly as before.
- [ ] Amounts display with ₹; no `$` or `£` in the new UI.
- [ ] All SQL uses `?` placeholders; no hardcoded hex values; no new CSS file.
- [ ] `pytest` passes, including the new `tests/test_08-edit-expense.py` and the
      updated assertion in `tests/test_backend_connection.py`.
- [ ] App starts with `python app.py` with no errors.
