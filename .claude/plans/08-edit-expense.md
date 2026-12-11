# Plan: Step 8 — Edit Expense (`feature/edit-expense`)

## Context
`/expenses/<id>/edit` is still a plain-text stub. Since Step 7 users can add expenses but cannot fix a typo in one. This step adds an "Edit" link to every row of the profile transactions table and a pre-filled form where the owner can change amount, category, date and description. Source of truth: `.claude/specs/08-edit-expense.md`. Update-only — `/expenses/<id>/delete` (Step 9) and everything unrelated stay untouched.

## Findings from reading the code
1. **Rows have no id.** `get_recent_transactions` (`database/queries.py:48`) selects only date/description/category/amount, so the profile template cannot build Edit links. → add `id` to the SELECT and the returned dicts.
2. **One existing test pins the old shape.** `tests/test_backend_connection.py:65` asserts `set(t.keys()) == {"date", "description", "category", "amount"}`. → update it to include `"id"`. It's the only existing test that should change.
3. **Validation is inline in `add_expense()`** (`app.py:238–277`). Edit needs identical rules, so extract once and call from both routes; no copy-paste drift.
4. **Edit form needs the raw ISO date.** `get_recent_transactions` returns a display date ("07 Dec 2026"), so a separate `get_expense_by_id` returns the stored `YYYY-MM-DD`.
5. **Seed edge case (accepted by the spec).** Seeded expenses dated 2026-12-12, 12-15 and 12-18 are later than today (2026-12-11). Their pre-filled date is a "future date", so saving them unchanged is rejected until the user picks a non-future date. Matches the spec's "Seed data note"; no code workaround.
6. No custom 404 page exists; Flask's default is fine for `abort(404)`.

## Implementation steps (in order)

### 0. Save this plan in the repo
Plan mode only lets me write the plan file above, so as the first action after approval, copy this plan to `.claude/plans/08-edit-expense.md` (that folder is gitignored, same as earlier steps).

### 1. `database/queries.py`
- `get_recent_transactions`: add `id` to the `SELECT` and to each returned dict.
- `get_expense_by_id(user_id, expense_id)`: `SELECT id, amount, category, date, description FROM expenses WHERE id = ? AND user_id = ?`; return a dict (raw `date`) or `None`. Same `get_db()` / `try…finally: conn.close()` shape as the other helpers.
- `update_expense(user_id, expense_id, amount, category, date, description)`: one `UPDATE expenses SET amount = ?, category = ?, date = ?, description = ? WHERE id = ? AND user_id = ?`, `commit()`, return `cursor.rowcount`. Never touches `id`, `user_id`, `created_at`.

### 2. `tests/test_backend_connection.py`
Change line 65's expected key set to `{"id", "date", "description", "category", "amount"}`.

### 3. `app.py` — refactor validation (behaviour-neutral)
- Add `_validate_expense_form(form, today)` returning `(cleaned, error)`: `cleaned = {"amount": float, "category", "date", "description"}` on success, `(None, "<message>")` on the first failure. Move the existing checks over **verbatim** — same order, same messages: Decimal parse → finite and > 0 → ≤ 2 decimals → `math.isfinite(float(...))` → category in `CATEGORIES` → `_normalize_date` + not future → description ≤ 200 (blank → `None`).
- Add `_submitted_values(form)` returning the `{amount, category, date, description}` dict used to re-fill the form on error.
- Rewrite the body of `add_expense()` to use both helpers; `render_form`, status codes and the redirect/flash are unchanged.
- **Checkpoint:** run `python -m pytest -q` now. Every Step 7 test (`test_07-add-expense.py`, `test_add_expense.py`) must pass before touching the edit route.

### 4. `app.py` — the edit route
- Imports: add `abort` to the `flask` import; add `get_expense_by_id`, `update_expense` to the `database.queries` import.
- Replace the stub with `@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])`, function name `edit_expense`:
  1. Not logged in → `redirect(url_for("login"))`.
  2. `expense = get_expense_by_id(session["user_id"], id)`; `None` → `abort(404)` (covers both "no such id" and "someone else's", indistinguishably).
  3. Local `render_form(error=None, status=200, **values)` rendering `edit_expense.html` with `categories`, `today`, `expense_id=id`, `form`, `error`. GET defaults: `amount` = `f"{expense['amount']:.2f}"`, `category`, raw `date`, `description` = `expense["description"] or ""`.
  4. POST: `cleaned, error = _validate_expense_form(request.form, today)`; on error re-render with `_submitted_values(...)` at 400.
  5. Success: `update_expense(session["user_id"], id, **cleaned)`; if it returns 0 → `abort(404)`; else `flash("Expense updated.", "success")` and redirect to `/profile`.
- A posted `user_id` is never read; ownership comes only from the session and the SQL `AND user_id = ?`.

### 5. `templates/edit_expense.html` (new)
Copy the structure of `add_expense.html` (`auth-section` → `auth-container` → `auth-header` → `auth-card`, `alert alert-danger`, `form-group`/`form-input`/`btn-submit`). Title "Edit expense", subtitle "Update the details of this expense", form `action="{{ url_for('edit_expense', id=expense_id) }}"`, same four fields (amount "Amount (₹)", category `<select>` re-selecting `form.category`, date with `max="{{ today }}"`, description `maxlength="200"`), button "Save changes", Cancel link to `url_for('profile')`. Autoescape on, no `|safe`. Kept as a separate template (like login/register) so the working add form isn't touched.

### 6. `templates/profile.html` + `static/css/style.css`
- Add an empty `<th></th>` and, per row, `<td class="profile-actions"><a href="{{ url_for('edit_expense', id=expense.id) }}" class="profile-row-action">Edit</a></td>`.
- CSS (variables only, no hex): `.profile-actions { text-align: right; white-space: nowrap; }`, `.profile-row-action { color: var(--accent); font-size: 0.85rem; font-weight: 500; }`, `.profile-row-action:hover { text-decoration: underline; }`. The table already scrolls horizontally on mobile via `.profile-table-scroll`.

### 7. Tests for the new feature
Not written during implementation. After the code is in, run `/test-feature 08-edit-expense` so the writer produces `tests/test_08-edit-expense.py` from the spec (helpers, owner GET/POST, validation, cross-user 404, logged-out redirect, Edit links, date-filter interaction). Its fixtures must clean up after themselves because other suites assert the demo user's exact 8 seed expenses.

## Files
- Modify: `app.py`, `database/queries.py`, `templates/profile.html`, `static/css/style.css`, `tests/test_backend_connection.py`
- Create: `templates/edit_expense.html`, `tests/test_08-edit-expense.py` (via `/test-feature`), `.claude/plans/08-edit-expense.md` (gitignored)
- Not touched: `/expenses/<id>/delete` stub, `/logout`, `database/db.py` (no schema change), `file.txt`, `docs/codemie/analytics/`, `add_expense.html`

## Verification
1. After step 3: `python -m pytest -q` — all Step 7 tests still pass (refactor is behaviour-neutral).
2. After step 6: `python -m pytest -q` — whole suite passes, including the updated `test_backend_connection.py`.
3. `/test-feature 08-edit-expense` — new spec-based tests all pass; any failure gets classified, not auto-fixed.
4. Manual at `http://localhost:5001` as `demo@spendly.com` / `demo123`:
   - Each profile row shows "Edit"; clicking opens a form pre-filled with that expense's values.
   - Change amount and category, save: lands on `/profile` with "Expense updated.", and totals, top category, table and breakdown reflect it.
   - Bad amount, future date or tampered category: error banner, values kept, row unchanged.
   - Clear the description: row shows "—", not "None".
   - Logged out, `/expenses/1/edit` redirects to `/login`; `/expenses/999999/edit` (logged in) gives 404.
   - Register a second user and open the demo user's `/expenses/<id>/edit`: 404.
   - `/expenses/1/delete` still shows the Step 9 stub.
5. Confirm the diff has no hardcoded hex and no f-string SQL, and remove any manual test data from the DB afterwards (restore the demo user's seeded values).
