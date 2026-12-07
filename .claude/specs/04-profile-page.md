# Spec: Profile Page

## Overview
Spendly currently renders `/profile` as a plain-text stub ("Profile page —
coming in Step 4"), even though a visitor can already register (Step 2),
sign in (Step 3), and has real data in the `users` table (Step 1). This step
replaces the stub with a full profile page layout.

- The **user info card** is real: name, email and member-since date come
  from the signed-in user's `users` row.
- The **summary stats, transaction history and category breakdown** are
  **hardcoded placeholders**. They establish the page design only. No
  expense queries are made. Real data is wired in during the expense steps
  (Steps 7-9).

It is a display-only step: no editing, password changes, or avatar uploads.

## Depends on
- Step 1 — Database setup (`.claude/specs/01-database-setup.md`): the
  `users` table (`id`, `name`, `email`, `password_hash`, `created_at`)
  must exist.
- Step 2 — Registration: users can be created, so real rows exist.
- Step 3 — Login and Logout (`.claude/specs/03-login-and-logout.md`):
  session-based auth (`session["user_id"]`) must be in place so `/profile`
  knows who is asking.

## Pre-implementation checks
Confirm these against the existing code before building. Adjust the
implementation, not the spec intent, if any differ:
- The login view function is named `login` (so `url_for("login")` works).
- `base.html` links a logged-in user's name to `url_for("profile")`.
- Check whether `auth-card` styles form-specific things (inputs, centered
  form layout). If so, add new rules to `static/css/style.css` for the
  profile layout rather than forcing the class to fit.

## Routes
- `GET /profile` — render the profile page. Logged-in only:
  - No `session.get("user_id")` → `redirect(url_for("login"))`.
  - `user_id` in session but no matching row (stale session) →
    `session.clear()`, then `redirect(url_for("login"))`.

No other routes change.

## Database changes
No database changes. The existing `users` table already has every field
the user info card needs (`name`, `email`, `created_at`). No new columns,
no new tables. The `expenses` table (if present) is not queried.

## Templates
- **Create:** `templates/profile.html` — extends `base.html`; four sections:
  1. **User info card (real data)**
     - Avatar initials, name, email, member-since date.
     - Initials: first letter of up to the first two words of the name,
       uppercased; fall back to `?` if the name is empty. Computed in the
       route and passed as `initials`.
     - Member-since format: `DD Mon YYYY` (e.g. `07 Dec 2026`). If
       `created_at` is `NULL` or unparseable, show `—`; never crash.
     - Name and email rely on Jinja auto-escaping. No `|safe` on user
       fields.
  2. **Summary stats row (hardcoded)** — total spent, number of
     transactions, top category. Amounts in ₹.
  3. **Transaction history table (hardcoded)** — 5-8 sample rows with date,
     description, category badge, amount (₹).
  4. **Category breakdown (hardcoded)** — per-category totals as a list or
     progress-bar rows (₹). Bar widths may use inline `style="width: N%"`;
     no hex colors.
  - Sections 2-4 must be wrapped in an HTML comment marker, e.g.
    `<!-- PLACEHOLDER DATA: replace with real queries in Steps 7-9 -->`.
  - Hardcoded sample figures must be internally consistent (the stats,
    table and breakdown add up to the same totals).
  - Reuse existing card classes (e.g. `auth-card`) where they fit; all new
    rules go in `static/css/style.css`.
  - The transaction table must not overflow on narrow screens (wrap it in
    a horizontally scrollable container).
- **Modify:** none, assuming the pre-implementation check on `base.html`
  passes.

## Files to change
- `app.py`
  - Replace the `/profile` stub. Check `session.get("user_id")` first;
    if absent, `redirect(url_for("login"))`.
  - Fetch the user with a parameterized
    `SELECT id, name, email, created_at FROM users WHERE id = ?` using
    `get_db()`. Wrap in `try/finally` so the connection always closes,
    including when the query raises.
  - If no row is returned: `session.clear()` and
    `redirect(url_for("login"))`.
  - Format `created_at` in the route (`datetime.strptime(...,
    "%Y-%m-%d %H:%M:%S")` then `strftime("%d %b %Y")`), falling back to
    `None` on `NULL`/`ValueError`, and pass the result as `member_since`.
  - Compute `initials` as described under Templates.
  - `render_template("profile.html", user=user, member_since=member_since,
    initials=initials)`.

## Files to create
- `templates/profile.html`

## New dependencies
No new dependencies. `datetime` is standard library.

## Rules for implementation
- No SQLAlchemy or ORMs — raw `sqlite3` only.
- Parameterized queries only (`?` placeholders) — never f-strings or
  concatenation.
- Passwords hashed with werkzeug — not touched in this step. `password_hash`
  must never be selected or passed to the template.
- Use CSS variables — never hardcode hex values; reuse existing classes in
  `style.css` before adding new ones, and add any new rules only to
  `static/css/style.css`.
- All templates extend `base.html`.
- Close the DB connection after use via `try/finally`.
- Use `url_for()` for every link/redirect, not hard-coded paths.
- Keep the route thin and in `app.py` — no blueprints.
- Read-only page: no edit-profile form, no password-change form, no avatar
  upload (initials are generated, not uploaded).
- Hardcoded placeholder data lives in the template only; do not add
  expense queries, new routes or new tables for it.
- All currency amounts use INR (₹), never USD.
- Don't touch `/expenses/*` stub routes or `/logout`.

## Out of scope (deferred)
- Editing name/email from the profile page
- Changing password from the profile page
- Avatar/profile picture upload
- Real (database-driven) stats, transaction history and category
  breakdown. This step ships hardcoded placeholders only.
- Filtering, sorting or pagination of the transaction table
- `Cache-Control: no-store` to prevent back-button caching after logout
  (revisit with auth hardening)

## Definition of done
- [ ] Logged out, `GET /profile` returns 302 to `/login` and renders no
      user data.
- [ ] Logged in (e.g. seeded `demo@spendly.com`), `/profile` renders
      `profile.html` with the user's actual name, email, initials and
      member-since date in `DD Mon YYYY` format. No plain-text stub remains.
- [ ] Session with a `user_id` that has no row: redirects to `/login` and
      the session is cleared.
- [ ] `created_at = NULL` renders `—` without error; an empty name renders
      `?` as initials.
- [ ] All four sections render: user info card, stats row, transaction
      table, category breakdown.
- [ ] Sections 2-4 are hardcoded, marked with the placeholder comment, use
      ₹ everywhere (no `$`), and their totals are consistent.
- [ ] No expense queries are made by the `/profile` route.
- [ ] Rendered HTML contains no `password_hash`, and user fields are
      auto-escaped (no `|safe`).
- [ ] The page extends `base.html` (shared nav/footer appear, no duplicated
      markup).
- [ ] The DB connection is closed on both success and error paths.
- [ ] No new tables/columns; the user row is read with a parameterized
      query.
- [ ] No per-page CSS file was created; no hardcoded hex values; new
      styling lives in `static/css/style.css`.
- [ ] A Flask test-client test covers: logged out → 302 with `Location`
      ending in `/login`; logged in → 200 containing the user's name and
      email.
- [ ] App starts and runs with `python app.py` with no errors.