# Implementation Plan: Login and Logout (Step 3)

## Context

Spendly's `/login` route currently only renders the sign-in form (`GET`-only) — submitting it does nothing. `/logout` is a plain-text stub (`"Logout — coming in Step 3"`). Steps 1 and 2 already built the `users` table and a working `POST /register`, so there are real accounts (plus the seeded `demo@spendly.com` / `demo123` user) to authenticate against. This step closes the loop: `POST /login` checks submitted credentials against the `users` table and starts a Flask session on success; `/logout` clears that session. The nav in `base.html` reflects whether a visitor is signed in. This is the piece that turns a created account into a usable session, and is a prerequisite for the profile page (Step 4) and any expense routes that need to know "whose expenses are these."

Full detailed spec: `.claude/specs/03-login-and-logout.md` (already written and approved).

Scope is deliberately tight: touch only `app.py`, `templates/login.html`, `templates/base.html`. No new DB tables (sessions live in Flask's signed cookie, not the DB), no new dependencies, no CSS changes, no work on `/profile` beyond leaving its existing stub alone, no CSRF/remember-me/password-reset.

## Current state (confirmed by reading the code)

- `app.py`: `/login` is `@app.route("/login")` → `return render_template("login.html")`, `GET`-only. `/logout` is `@app.route("/logout")` → `return "Logout — coming in Step 3"`. `app.secret_key` is already set (`os.environ.get("SECRET_KEY", "dev-only-insecure-secret-key")`) from Step 2's registration work, so `flash()`/`session` both work with no further setup. `register` already demonstrates the connection pattern to mirror: `conn = get_db()` → `try/except/finally: conn.close()`.
- `database/db.py`: `users` table has `id`, `name`, `email` (UNIQUE), `password_hash`, `created_at` — everything login needs already exists. `get_db()` returns a `sqlite3.Row`-factory connection. No schema changes required.
- `templates/login.html`: posts to `/login`, has `email`/`password` inputs (no `value=` on email yet), already has `{% if error %}<div class="auth-error">{{ error }}</div>{% endif %}`.
- `templates/base.html`: `.nav-links` div has two static links ("Sign in" → `/login`, "Get started" → `/register`). Flashed-messages loop already renders in `<main>` (added in Step 2) — no change needed there.
- `static/css/style.css`: `.nav-links a` (plain muted link) and `.nav-cta` (highlighted button-style link) already exist and are reused as-is; no new classes needed for the logged-in nav state.
- No existing `session` usage anywhere in the codebase prior to this step (confirmed by search).

## Order of edits

1. **`app.py` imports** — add `session` to the `flask` import line, add `check_password_hash` alongside the existing `generate_password_hash` import.
2. **`app.py` `/login`** — add the logged-in guard, then the `POST` branch.
3. **`app.py` `/register`** — add the same logged-in guard.
4. **`app.py` `/logout`** — replace the stub body.
5. **`templates/login.html`** — add `value="{{ email or '' }}"` to the email input.
6. **`templates/base.html`** — make the nav conditional on `session.get("user_id")`.

## `app.py` changes

**Imports:**
```python
from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
```

**`/login` route** — `@app.route("/login", methods=["GET", "POST"])`. First line of the function body, before the `GET`/`POST` branch:
```python
if session.get("user_id"):
    return redirect(url_for("landing"))
```
This guard means a logged-in visitor is redirected (302) to `/` for *both* `GET` and `POST` — they never see the form rendered again until they log out. `GET` branch otherwise unchanged. On `POST`:

1. **Normalize input.** `email = request.form.get("email", "").strip().lower()`; `password = request.form.get("password", "")` — password read as-is, never stripped.
2. **Empty-field check.** If `email` or `password` is falsy → re-render with the generic error, status `401`.
3. **Look up user.** `conn = get_db()`; `try/finally: conn.close()` around `conn.execute("SELECT id, name, password_hash FROM users WHERE email = ?", (email,)).fetchone()`. Only `id`, `name`, `password_hash` are selected.
4. **Verify.** If `user is None` or `check_password_hash(user["password_hash"], password)` is `False` → re-render with the *same* generic error (`"Invalid email or password."`) and status `401` — never reveal which check failed.
5. **Success.** `session["user_id"] = user["id"]`; `session["user_name"] = user["name"]`; `flash(f"Welcome back, {user['name']}.")`; `return redirect(url_for("landing"))` (302) — redirects to the home/landing page, not the `/profile` stub.

Every error re-render passes `error` and `email` — never `password`.

**`/register` route** — same guard added as the first line of the function body, before its existing `GET`/`POST` branch:
```python
if session.get("user_id"):
    return redirect(url_for("landing"))
```
No other change to `/register`'s logic.

**`/logout` route** — unchanged signature (`GET`-only, matches the spec's routes table):
```python
@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.")
    return redirect(url_for("landing"))
```
`session.clear()` is a safe no-op when already logged out.

## `templates/login.html` change

Add `value="{{ email or '' }}"` to the email `<input>`, mirroring the pattern already used in `register.html`. No other change — password input stays without a `value` attribute so it's always empty on re-render.

## `templates/base.html` change

Replace the static `.nav-links` markup with:
```jinja
<div class="nav-links">
    {% if session.get("user_id") %}
    <a href="{{ url_for('profile') }}">{{ session.get("user_name") or "Profile" }}</a>
    <a href="{{ url_for('logout') }}">Sign out</a>
    {% else %}
    <a href="{{ url_for('login') }}">Sign in</a>
    <a href="{{ url_for('register') }}" class="nav-cta">Get started</a>
    {% endif %}
</div>
```
`session` is available in Jinja automatically. `.nav-cta` stays reserved for the single logged-out primary action; both logged-in links use the plain `.nav-links a` style — no new CSS needed.

## Verification (manual — performed via `python app.py` + `curl`, no automated tests exist yet)

1. **Startup** — `python app.py` starts cleanly, no import errors.
2. **`GET /login`** (logged out) — still renders an empty form, no error, no pre-filled values.
3. **Successful login** — `demo@spendly.com` / `demo123` → `302` to `/` (not `/profile`), `Set-Cookie: session=...` issued, flash "Welcome back, Demo User." visible on `/`.
4. **Nav reflects session** — after login, `/` shows "Demo User" / "Sign out" instead of "Sign in" / "Get started".
5. **`/login` blocked while logged in** — `GET /login` and `POST /login` both redirect (302) to `/` without rendering the form or processing the submission.
6. **`/register` blocked while logged in** — `GET /register` and `POST /register` both redirect (302) to `/` without rendering the form or creating a user (verified the submitted new-user `POST` did not insert a row).
7. **Wrong password** (logged out) — `demo@spendly.com` + bad password → `401`, generic error shown, email retained (`value="demo@spendly.com"`), password field empty.
8. **Unknown email** (logged out) — nonexistent email + any password → identical `401` + identical generic error text (no distinguishing wording).
9. **Empty fields** (logged out) — blank email/password → `401` re-render, no crash/500.
10. **Logout while logged in** — `/logout` → `302` to `/`, flash "You have been signed out." visible on `/`, nav reverts to logged-out state.
11. **Logout while already logged out** — `/logout` again (fresh cookie jar) → no crash, still `302` to `/`.
12. **Forms reachable again after logout** — after step 10, `/login` and `/register` render normally (no longer blocked).

All checks were run against the live dev server (`curl -i -c cookies.txt -b cookies.txt ...`) and passed.
