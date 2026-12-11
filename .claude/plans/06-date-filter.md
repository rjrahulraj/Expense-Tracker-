# Implementation Plan: Date Filter (Step 6)

## Context

After Step 5, `/profile` always showed a user's *entire* expense history —
no way to narrow the summary stats, transaction list, or category breakdown
to a specific window. This step adds an optional `start_date`/`end_date`
query-string filter (`YYYY-MM-DD`, inclusive both ends) to the existing
`GET /profile` route. It's read-only filtering only: no new routes, no new
tables/columns, no editing of expenses, no charting, no new dependencies.

Full detailed spec: `.claude/specs/06-date-filter.md`. Branch:
`feature/date-filter`.

Scope is deliberately tight: `app.py` (`profile()` route only), additive
optional params on the three helpers in `database/queries.py`, one new
filter form inside `templates/profile.html`, additive CSS in
`static/css/style.css` only, and new tests. No blueprints, no ORM, no
per-page stylesheet, no touching `/expenses/*` stubs or `/logout`.

## Current state (confirmed by reading the code before implementing)

- `app.py`: `profile()` already builds `stats`, `recent_expenses`, and
  `category_breakdown` via `database/queries.py` helpers (wired in Step 5).
  Logged-out / stale-session guards already redirect to `/login`.
- `database/queries.py`: `get_summary_stats`, `get_recent_transactions`,
  `get_category_breakdown` all built their `WHERE user_id = ?` queries with
  no date awareness; all three close their own connection via `get_db()`.
- `database/db.py`: `expenses.date` is `TEXT`, stored `YYYY-MM-DD`
  (zero-padded, no time suffix), so lexicographic `>=`/`<=` comparison
  works directly.
- `templates/profile.html`: four sections already render whatever the route
  passes in (user card, `.profile-stats`, `.profile-card` transaction table,
  `.profile-card` category breakdown). `login.html`/`register.html` establish
  the `.alert.alert-danger` error pattern and `form-group`/`form-input`/
  `btn-submit` classes to reuse.
- `static/css/style.css`: `.profile-*` family already exists from Steps 4-5;
  no filter-specific rules yet.
- `tests/`: `tests/test_backend_connection.py` established the pattern this
  step follows (`_demo_user_id()` helper against the real dev DB, `client`
  fixture from `pytest-flask` + `tests/conftest.py`).

## Order of edits

1. **`database/queries.py`** — add a shared `_expense_filter(user_id,
   start_date, end_date)` helper; thread optional `start_date=None,
   end_date=None` kwargs through `get_recent_transactions`,
   `get_summary_stats`, `get_category_breakdown`.
2. **`app.py`** — add `from datetime import datetime`, a `_normalize_date`
   helper, and validation/normalization logic in `profile()`.
3. **`templates/profile.html`** — new filter form above `.profile-stats`.
4. **`static/css/style.css`** — new `.profile-filter*` rules next to the
   existing `.profile-*` block, plus one mobile-breakpoint addition.
5. **`tests/test_date_filter.py`** (new) — unit tests for the three query
   helpers plus route tests for `/profile` with filter params.

## `database/queries.py` changes

```python
def _expense_filter(user_id, start_date=None, end_date=None):
    # Returns a fixed SQL fragment plus its params — dates are never put into the SQL string.
    clause = "WHERE user_id = ?"
    params = [user_id]
    if start_date:
        clause += " AND date >= ?"
        params.append(start_date)
    if end_date:
        clause += " AND date <= ?"
        params.append(end_date)
    return clause, params
```

- `get_recent_transactions(user_id, limit=10, start_date=None, end_date=None)`
  — row `limit` still applies *within* the filtered range.
- `get_summary_stats(user_id, start_date=None, end_date=None)` — top-category
  tie-break changed to `ORDER BY total DESC, category ASC` (alphabetical on
  ties), scoped to whatever range is active.
- `get_category_breakdown(user_id, start_date=None, end_date=None)` — pct
  rounding/remainder logic unchanged, just scoped to the range.
- All three keep every value parameterized; defaults of `None` reproduce
  Step 5's exact unfiltered behavior, so existing callers/tests don't change.

## `app.py` changes

```python
def _normalize_date(value):
    # "2026-1-5" -> "2026-01-05" so string comparison in SQL stays correct; raises ValueError
    return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
```

In `profile()`, after the user lookup:
1. Read `start_date`/`end_date` from `request.args`, strip, blank → `None`.
2. Normalize each present value; a `ValueError` sets one combined
   `filter_error` ("Enter dates as YYYY-MM-DD.").
3. If both valid and `start_date > end_date`: `filter_error` = "Start date
   must be on or before end date."
4. On any `filter_error`: query all three helpers unfiltered (`None, None`)
   but redisplay the user's *raw* submitted values in the form.
5. On success: query with the normalized values and redisplay those same
   normalized values.
6. Always pass `start_date`, `end_date`, `filter_error` into
   `render_template` — response is always `200`, never a redirect or 500.

## `templates/profile.html` changes

New `<form method="GET">` inserted directly above `.profile-stats`:
- `error` block reusing `alert alert-danger` + `alert-close` (dismiss JS
  already wired in `static/js/main.js`).
- Two `<input type="date">` fields (`start_date`, `end_date`) using
  `form-input`, pre-filled with `value="{{ start_date or '' }}"` /
  `{{ end_date or '' }}"`, with a light client-side `max`/`min` cross-guard
  (server validation remains the source of truth).
- `Apply` button (`btn-submit`) and a `Clear` link to `{{ url_for('profile')
  }}` that resets to the unfiltered view.
- No `|safe` anywhere; Jinja autoescaping stays on for the echoed values.

## `static/css/style.css` changes

Added next to the existing `.profile-*` rules, before `/* Responsive */`:
`.profile-filter .alert`, `.profile-filter-fields` (flex row, wraps), a
`.profile-filter .form-group` override (no bottom margin, flexible width),
`.profile-filter-submit` (override `btn-submit`'s full width to be inline),
`.profile-filter-clear` (muted link, accent on hover). One addition to the
existing `@media (max-width: 600px)` block so the two date fields stack full
width on phones. Every color uses an existing `:root` variable — no new hex.

## `tests/test_date_filter.py` (new)

Follows the `tests/test_backend_connection.py` pattern: runs against the
real dev DB, `_demo_user_id()` helper, `client` fixture. Known seed subset
`2026-12-03`..`2026-12-10` → Transport 120.50 + Bills 1500 + Health 800 +
Entertainment 350 = **₹2,770.50**, 4 transactions, top category **Bills**.
Full seed total **₹6,220.50**, 8 transactions, top category **Shopping**.

Covers: subset range, empty range (zeros/"—"/`[]`), boundary days included,
start-only/end-only, single-day range, no-args parity with Step 5, pct
sums to 100 under a filter, alphabetical tie-break (throwaway user cleaned
up in `finally`), non-padded date normalization, malformed date and
injection-style input (`' OR 1=1 --`) rejected with one error and no 500,
`start_date > end_date` rejected with values redisplayed, unauthenticated
request still redirects to `/login`, filtered responses never show `$`/`£`.

## Verification (performed, all passed)

1. `pytest -v` — full suite green, including the new `tests/test_date_filter.py`.
2. `python app.py` manual check: logged in as `demo@spendly.com`/`demo123`,
   applied 03-10 Dec 2026 → ₹2,770.50 / 4 / Bills; empty range → ₹0.00 /
   "No expenses yet."; reversed range → validation error, inputs keep their
   values; Clear → back to ₹6,220.50 / 8 / Shopping.
3. `git status` — only `app.py`, `database/queries.py`,
   `static/css/style.css`, `templates/profile.html` modified; new
   `.claude/specs/06-date-filter.md` and test file(s) untracked; nothing
   under `docs/codemie/analytics/` or `file.txt` touched.

## `/test-feature 06-date-filter` pipeline

A second, independently spec-driven test file was generated by the
`spendly-test-writer`/`spendly-test-runner` pipeline: `tests/test_06-date-filter.py`
(53 tests, all passing). It overlaps heavily with the hand-written
`tests/test_date_filter.py` (20 tests, also all passing) since both were
built from the same spec. **Open cleanup item:** the spec's "Files to
create" section names only `tests/test_date_filter.py` — one of the two
files should be treated as canonical (folding in anything unique from the
other, e.g. `test_06-date-filter.py`'s named constants and
`_count_expenses_for_user` helper) and the other deleted before this step
is considered fully done.

## `/code-review-feature 06-date-filter` results

Both reviewers ran in parallel against the diff.

**Security — no vulnerabilities found.** Verified: no SQL injection
(`_expense_filter` only concatenates fixed fragments, values always go
through `?` params); validation happens before any query runs; every query
keeps the unconditional `user_id = ?` scope regardless of filter;
autoescaping prevents XSS on the redisplayed raw values on the error path;
the existing login guard still gates the whole route. Noted as
informational only (no action needed now): no CSRF protection project-wide
(low risk for this side-effect-free `GET`; relevant once `POST
/expenses/*` ships).

**Quality — APPROVED WITH SUGGESTIONS.** Strengths: parameterized queries
used consistently, SQL stays out of `app.py`, no duplicated WHERE-building
logic, CSS/template conventions followed exactly, docstrings kept in sync.

### Outstanding action items (not yet applied)
1. *(Medium)* Resolve the duplicate test files per the cleanup item above.
2. *(Low)* In `app.py`'s `profile()`, stop reusing `start_date`/`end_date`
   for three different meanings (normalized → reset → raw-for-template);
   use distinct `query_start`/`query_end` and `display_start`/`display_end`
   names instead.
3. *(Low)* Rename `_expense_filter`'s local `where` → `where_clause` in
   `database/queries.py` for clarity (shadows the SQL keyword visually).
4. *(Low, optional)* Wrap the long `<input type="date" ...>` lines in
   `profile.html` for readability.

Overall verdict from the review: **APPROVED WITH SUGGESTIONS** — no
security blockers; the above are readability/cleanup follow-ups, not
required before committing.
