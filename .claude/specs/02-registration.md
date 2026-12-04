# Spec: Registration

## Overview
Spendly currently renders the `/register` page but does not create any
user records — submitting the form does nothing. This step wires up
`POST /register` so a visitor can create a real account: validate the
submitted name/email/password, hash the password, insert a row into the
`users` table (created in Step 1), and redirect to `/login` with a flashed
success message. Registration is the second step on the roadmap, after the
database foundation, and is required before login/session work can be
built on top of it.

## Depends on
- Step 1 — Database setup (`.claude/specs/01-database-setup.md`): the `users`
  table, `get_db()`, and the seeded `demo@spendly.com` user must already exist.
- A `/login` route that renders successfully (a placeholder is fine). Registration
  redirects to it.

## Routes
- `GET /register` — render the empty registration form — public (already exists, unchanged)
- `POST /register` — validate input, create the user, redirect to `/login` on success, or re-render the form with an error — public

## Database changes
No database changes. The `users` table (`id`, `name`, `email`,
`password_hash`, `created_at`) already covers everything registration needs.
No new tables or columns.

## Validation rules
Applied in this order on `POST /register`:

1. Read `name`, `email`, `password` from `request.form`. Strip whitespace from `name` and `email`; lowercase `email`. Do not strip the password.
2. Reject if `name`, `email`, or `password` is empty after stripping (whitespace-only counts as empty).
3. Reject if `email` does not contain `@` (basic check only; no regex).
4. Reject if `password` is shorter than 8 characters.
5. No confirm-password field in this step.

## Error handling and status codes
| Case | Behavior | HTTP status |
|---|---|---|
| Validation failure (rules above) | Re-render `register.html` with `error` | 400 |
| Duplicate email (`sqlite3.IntegrityError`) | Re-render `register.html` with `error` = "That email is already registered." | 409 |
| Success | Flash success message, redirect to `/login` | 302 |

- On any error re-render, pass `name` and `email` back to the template so the user does not have to retype them. **Never** pass the password back.
- The `IntegrityError` catch on the `UNIQUE` email constraint is the single source of truth for duplicates. Do not add a separate "SELECT then INSERT" pre-check (it is redundant and race-prone).

## Templates
- **Create:** none
- **Modify:**
  - `templates/register.html` — add `value="{{ name or '' }}"` and `value="{{ email or '' }}"` to the name and email inputs so values survive an error re-render. The `{% if error %}` block already exists. Never add a `value` to the password input.
  - `templates/base.html` — render flashed messages (`get_flashed_messages()`) so the success message appears on `/login`. Place the block above the main content, outside any page-specific block.

## Files to change
- `app.py`
  - Set `app.secret_key` (read from the `SECRET_KEY` environment variable, with a dev-only fallback) — required for `flash()`.
  - Change `/register` to accept `GET` and `POST`.
  - On `POST`: validate, hash with `generate_password_hash`, insert, `flash("Account created. Please log in.")`, `redirect(url_for("login"))`.
  - On failure: re-render `register.html` with `error`, `name`, `email` and the status code from the table above.
- `templates/register.html` — see Templates.
- `templates/base.html` — see Templates.

## Files to create
None.

## New dependencies
No new dependencies. (`flash` and `werkzeug.security` ship with Flask.)

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only.
- Parameterized queries only (`?` placeholders) — never f-strings or concatenation.
- Passwords hashed with `werkzeug.security.generate_password_hash` before insert — never store plain text.
- Close the DB connection after use (use the existing teardown handler if Step 1 added one, otherwise a `with`/`try...finally` in the route).
- All templates extend `base.html`.
- Use `url_for()` for redirects and links, not hard-coded paths.
- Keep the route thin and in `app.py` — no blueprints.
- Catch `sqlite3.IntegrityError` and turn it into the friendly duplicate-email error rather than a 500.
- Don't touch `/login`, `/logout`, `/profile`, or expense routes beyond what the redirect requires — out of scope for this step.

## Out of scope (deferred)
- CSRF protection (to be added in a later step)
- Confirm-password field
- Email verification
- Rate limiting

## Definition of done
- [ ] Submitting the form with a new name/email/password creates exactly one new row in `users`.
- [ ] The stored `password_hash` is not the plain-text password, and `check_password_hash(stored_hash, password)` returns `True`.
- [ ] After successful registration, the browser is redirected (302) to `/login`, and the success message is visible there.
- [ ] Submitting with an existing email (e.g. `demo@spendly.com`) re-renders `register.html` with a visible error and status 409.
- [ ] Submitting `DEMO@Spendly.com` (different case) is also rejected as a duplicate.
- [ ] After any duplicate attempt, the `users` row count is unchanged.
- [ ] Submitting with a missing, whitespace-only, or too-short field re-renders the form with a visible error and status 400 instead of crashing.
- [ ] The name and email the user typed are preserved after an error; the password field is always empty.
- [ ] `GET /register` still renders the empty form as before.
- [ ] App starts and runs with `python app.py` with no errors.