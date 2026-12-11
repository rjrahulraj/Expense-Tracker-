# Plan: Step 7 — Add Expense (`feature/add-expense`)

## Context
`/expenses/add` was a plain-text stub, so every expense in Spendly came from `seed_db()`. This step lets a logged-in user record a real expense (amount, category, date, optional description) and see it on `/profile`. Source of truth: `.claude/specs/07-add-expense.md`. Create-only — the edit/delete stubs, `/logout`, and everything unrelated stay untouched.

## Deviations from the spec (found while reading the code)
1. **Helper name clash.** The spec originally named the query helper `add_expense`, the same as the route in `app.py`. Importing it would shadow the route function and break `url_for('add_expense')`. The helper is named **`insert_expense`**; the route keeps `add_expense`. The spec was updated to match.
2. **NULL description rendered as "None".** `profile.html` printed `{{ expense.description }}`, and blank descriptions are stored as NULL. The cell now renders `{{ expense.description or "—" }}`.
3. **`1e999` overflow (found by the test pipeline).** `Decimal("1e999")` is finite, positive and has no decimals, but `float()` turns it into `inf`, which would corrupt profile totals. The route now rejects any amount where `math.isfinite(float(amount))` is false. The spec's amount rule was updated to mention it.

## Implementation steps

### 1. `database/queries.py` — insert helper
`insert_expense(user_id, amount, category, date, description)`: `get_db()`, one parameterized `INSERT INTO expenses (user_id, amount, category, date, description) VALUES (?, ?, ?, ?, ?)`, `commit()`, `close()` in `finally`. No validation here; the route owns it.

### 2. `app.py` — replace the stub
- Imports: `math`, `date` (alongside `datetime`), `Decimal`/`InvalidOperation`, `CATEGORIES` from `database.db`, `insert_expense` from `database.queries`.
- `@app.route("/expenses/add", methods=["GET", "POST"])`, function name stays `add_expense`.
- Guard first: logged-out requests redirect to `url_for("login")`.
- `GET`: render `add_expense.html` with `categories`, `today`, and form defaults (date = today).
- `POST` validation, stopping at the first error and returning the form with `error` and the submitted values at HTTP 400 (reuses `_normalize_date()`):
  - **amount:** `Decimal(raw)`; reject `InvalidOperation`, non-finite, `<= 0`, more than 2 decimal places, or a value that overflows to `inf` as a float. Stored as `float(amount)`.
  - **category:** must be in `CATEGORIES`.
  - **date:** `_normalize_date()` (ValueError → error); reject anything after today.
  - **description:** stripped; `None` if blank; reject more than 200 characters.
- Success: `insert_expense(session["user_id"], ...)`, `flash("Expense added.", "success")`, redirect to `/profile`. `user_id` comes only from the session; a posted `user_id` is ignored.

### 3. `templates/add_expense.html` (new)
Extends `base.html`, copies the `login.html` structure (`auth-section` → `auth-container` → `auth-card`). Error uses the existing `alert alert-danger` block. Fields: amount (`type="number" step="0.01" min="0.01"`, labelled "Amount (₹)"), category `<select>` from `categories`, date (`max="{{ today }}"`), optional description (`maxlength="200"`). "Save expense" button plus a Cancel link to `/profile`. Every field is re-filled from the submitted values; autoescape stays on.

### 4. `templates/profile.html`
- "Recent transactions" title wrapped in a `.profile-card-header` row with an "Add expense" `btn-primary` link to `url_for('add_expense')`.
- Description cell fix (deviation 2).

### 5. `static/css/style.css`
Only `.profile-card-header` (flex row, title left, button right, wraps on small screens). No hex values, no new CSS file.

### 6. Tests
- `tests/test_07-add-expense.py` — 94 tests written from the spec by `spendly-test-writer`. Covers the helper, auth guards, the GET form, success paths, validation (including `1e999`), error re-render, profile integration, and the untouched edit/delete stubs.
- `tests/test_add_expense.py` — an earlier 29-test file that overlaps the one above; keep one of the two.
- Both use an autouse fixture that snapshots `MAX(id)` and deletes anything added afterwards, because other suites assert the demo user's exact seed totals (8 expenses). Valid submissions use `date.today()`-relative dates, since the spec forbids future dates.

## Files
- Modified: `app.py`, `database/queries.py`, `templates/profile.html`, `static/css/style.css`
- Created: `templates/add_expense.html`, `tests/test_07-add-expense.py`, `tests/test_add_expense.py`, `.claude/specs/07-add-expense.md`
- Not touched: `file.txt`, `docs/codemie/analytics/`, the edit/delete stub routes, `/logout`, `database/db.py` (no schema change)

## Verification
1. `python -m pytest -q` — full suite passes (204 tests at last run).
2. `/test-feature 07-add-expense` — 94/94 passing after the `1e999` and helper-name fixes.
3. Manual check at `http://localhost:5001` as `demo@spendly.com` / `demo123`:
   - Logged out, `/expenses/add` redirects to `/login`.
   - The profile page shows an "Add expense" button, and the form opens with today's date and all 7 categories.
   - A valid submission lands on `/profile` with "Expense added." and updated totals, table and breakdown; a blank description shows "—".
   - A bad amount, future date or tampered category shows an error, keeps the values, and saves nothing.
   - A Step 6 date filter covering the new date still shows the row.
4. Confirm the diff has no hardcoded hex, no f-string SQL, and the edit/delete stubs unchanged; delete any manual test rows afterwards.
