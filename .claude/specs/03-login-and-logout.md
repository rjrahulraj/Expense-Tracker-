# Spec: Login and Logout

## Overview
Spendly currently renders `/login` but never authenticates anyone, and
`/logout` is a plain-text stub ("Logout — coming in Step 3"). This step wires
up real session-based authentication: `POST /login` checks the submitted
email/password against the `users` table (created in Step 1, populated by
Step 2's registration flow and the seeded demo user), starts a Flask
session on success, and `/logout` clears that session. The nav bar in
`base.html` reflects whether a visitor is signed in. This is the third step
on the roadmap — it is the piece that turns a created account into a usable
session, and is a prerequisite for the profile page (Step 4) and any
expense routes that need to know "whose expenses are these."

## Depends on
- Step 1 — Database setup (`.claude/specs/01-database-setup.md`): the `users`
  table and `get_db()` must already exist.
- Step 2 — Registration (`.claude/specs/02-registration.md`): there must be a
  way to create a user to log in as (or use the seeded `demo@spendly.com` /
  `demo123` account).

## Routes
- `GET /login` — render the empty sign-in form — logged-out only (redirects to `/` if already logged in)
- `POST /login` — validate credentials, start a session on success, redirect to `/`, or re-render the form with an error — logged-out only (redirects to `/` if already logged in)
- `GET /register` / `POST /register` — unchanged behavior, but now logged-out only (redirects to `/` if already logged in)
- `GET /logout` — clear the session, flash a confirmation, redirect to `/` — logged-in (replaces the current plain-text stub)

## Database changes
No database changes. The existing `users` table (`id`, `name`, `email`,
`password_hash`, `created_at`) has everything login needs. Sessions are
held in Flask's signed cookie session (`flask.session`), not a DB table —
no new tables.

## Validation rules
Applied in this order on `POST /login`:

1. Read `email`, `password` from `request.form`. Strip whitespace and
   lowercase `email`. Do not strip or alter the password.
2. Reject if `email` or `password` is empty after stripping.
3. Look up the user by email with a parameterized `SELECT`.
4. Reject if no user is found for that email, **or** if
   `check_password_hash(stored_hash, password)` returns `False`.
5. Use one generic error message ("Invalid email or password.") for both
   "no such user" and "wrong password" — never reveal which one failed.

## Session rules
- On successful login, store `session["user_id"]` (the user's integer id)
  and `session["user_name"]` (for display in the nav). Do not store the
  password or password hash in the session.
- On `GET /logout`, call `session.clear()`.
- `base.html` nav checks `session.get("user_id")`:
  - Logged out: show "Sign in" (`/login`) and "Get started" (`/register`), as today.
  - Logged in: show the user's name (or "Profile", linking to `/profile`) and a "Sign out" link (`/logout`).
- `/login` and `/register` (both `GET` and `POST`) check `session.get("user_id")`
  first, before anything else in the route. If already logged in, redirect
  (302) to `/` immediately — a logged-in visitor should never see the
  sign-in or sign-up form again until they log out.

## Error handling and status codes
| Case | Behavior | HTTP status |
|---|---|---|
| Already logged in, visits `/login` or `/register` (any method) | Redirect to `/`, no form processing | 302 |
| Validation failure / wrong credentials (rules above) | Re-render `login.html` with `error` | 401 |
| Success | Set session, flash welcome message, redirect to `/` | 302 |
| `GET /logout` | Clear session, flash "You have been signed out.", redirect to `/` | 302 |

- On an error re-render, pass `email` back to the template so the user does
  not have to retype it. **Never** pass the password back.

## Templates
- **Create:** none
- **Modify:**
  - `templates/login.html` — add `value="{{ email or '' }}"` to the email input so it survives an error re-render. The `{% if error %}` block already exists and needs no change.
  - `templates/base.html` — make the `nav-links` block conditional on `session.get("user_id")` per the Session rules above. Keep the existing flashed-messages block as is.

## Files to change
- `app.py`
  - Change `/login` to accept `GET` and `POST` (GET behavior unchanged).
  - At the top of `login()` and `register()` (before the `GET`/`POST` branch), add
    `if session.get("user_id"): return redirect(url_for("landing"))`.
  - On `POST`: validate, look up the user, verify the password with `check_password_hash`, set `session["user_id"]` / `session["user_name"]`, `flash(...)`, `redirect(url_for("landing"))`.
  - On failure: re-render `login.html` with `error` and `email`, status 401.
  - Replace the `/logout` stub: `session.clear()`, `flash("You have been signed out.")`, `redirect(url_for("landing"))`.
- `templates/login.html` — see Templates.
- `templates/base.html` — see Templates.

## Files to create
None.

## New dependencies
No new dependencies. (`session`, `flash`, and `werkzeug.security.check_password_hash` ship with Flask/Werkzeug.)

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only.
- Parameterized queries only (`?` placeholders) — never f-strings or concatenation.
- Passwords verified with `werkzeug.security.check_password_hash` — never compare plain text.
- Use CSS variables — never hardcode hex values (reuse existing `auth-*` / `nav-*` classes in `style.css`; add new rules there only if the logged-in nav state genuinely needs one).
- All templates extend `base.html`.
- Close the DB connection after use in the login route.
- Use `url_for()` for every redirect and link, not hard-coded paths.
- Keep the route thin and in `app.py` — no blueprints.
- Use one generic invalid-credentials message — do not reveal whether the email exists.
- Don't implement `/profile` beyond its existing stub, and don't touch `/expenses/*` routes — out of scope for this step.
- The logged-in guard on `/login`/`/register` must run before any other logic in those routes (including before the `GET`/`POST` branch), so a logged-in visitor never sees the form rendered, even for a moment.
- Don't add a "remember me" option, password reset, or CSRF protection — deferred to later steps.

## Out of scope (deferred)
- Building out the real `/profile` page (Step 4)
- "Remember me" / persistent sessions beyond the default cookie
- CSRF protection
- Password reset / forgot-password flow
- Rate limiting or account lockout on repeated failed logins

## Definition of done
- [ ] `GET /login` still renders the empty form as before (when logged out).
- [ ] Logging in with the seeded `demo@spendly.com` / `demo123` succeeds, redirects (302) to `/`, and shows a flashed welcome message there.
- [ ] After login, the nav bar shows the logged-in state ("Sign out" link) instead of "Sign in"/"Get started".
- [ ] While logged in, visiting `/login` (GET or POST) redirects (302) to `/` without rendering the form.
- [ ] While logged in, visiting `/register` (GET or POST) redirects (302) to `/` without rendering the form.
- [ ] Logging in with a wrong password re-renders `login.html` with a visible generic error and status 401; the password field is empty, the email field keeps the typed value.
- [ ] Logging in with an email that has no account produces the exact same generic error and status 401 (no hint it doesn't exist).
- [ ] Submitting an empty email or password re-renders the form with an error instead of crashing.
- [ ] Visiting `/logout` while logged in clears the session, flashes a sign-out confirmation, redirects (302) to `/`, and the nav reverts to the logged-out state.
- [ ] Visiting `/logout` while already logged out does not crash (clearing an empty session is a no-op) and still redirects to `/`.
- [ ] After logging out, `/login` and `/register` render normally again.
- [ ] App starts and runs with `python app.py` with no errors.
