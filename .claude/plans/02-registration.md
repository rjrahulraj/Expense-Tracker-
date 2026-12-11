# Implementation Plan: Registration (Step 2)

## Context

Spendly's `/register` page currently only renders a form — submitting it does nothing, because the route is `GET`-only and there's no logic to create a user. Step 1 already built the data layer (`users` table with `id`, `name`, `email` UNIQUE, `password_hash`, `created_at`, plus a working `get_db()`), so the foundation this feature needs already exists. This step closes that gap: `POST /register` should validate the submitted name/email/password, hash the password, insert a real row, and send the user on to `/login` with a visible success message. This is the first "real" interactive feature in the app and the template every later auth/CRUD step (login sessions, expense forms) will follow, so it's worth getting the validation/error/redirect shape right now.

Full detailed spec: `.claude/specs/02-registration.md` (already written and approved).

Scope is deliberately tight: touch only `app.py`, `templates/register.html`, `templates/base.html`, `static/css/style.css`. Do not touch `/login`, `/logout`, `/profile`, expense routes, or `database/db.py` (schema is already correct and unchanged).

## Current state (confirmed by reading the code)

- `app.py`: `/register` is `@app.route("/register")` → `return render_template("register.html")`, `GET` only. No `app.secret_key` set anywhere. `/login` is the same shape (GET-only stub) — fine to depend on, not touched.
- `database/db.py`: `get_db()` opens a raw `sqlite3.connect()`, sets `row_factory` + `PRAGMA foreign_keys = ON`, returns the connection. There is **no** `teardown_appcontext`/`g.db` pattern anywhere in the app — `init_db()`/`seed_db()` each just call `conn.close()` themselves at the end of their own function.
- `templates/register.html`: posts to `/register`, has `name`/`email`/`password` inputs (no `value=` attributes yet), already has an `{% if error %}<div class="auth-error">{{ error }}</div>{% endif %}` block.
- `templates/base.html` (46 lines): nav closes at line 26, `<main class="main-content">` opens at line 28 wrapping `{% block content %}{% endblock %}` (line 29), footer starts at line 32. No `get_flashed_messages()` call anywhere.
- `static/css/style.css`: `:root` defines `--accent: #1a472a`, `--accent-light: #e8f0eb`, `--danger: #c0392b`, `--danger-light: #fdecea`, `--border: #e4e1da` (and others). `.auth-error` (line 468) is `background: var(--danger-light); color: var(--danger); border: 1px solid #f5c6c2; border-radius: var(--radius-sm); padding: 0.75rem 1rem; font-size: 0.875rem; margin-bottom: 1.25rem;`. No `.flash-success`/`.alert`/`.notice` class exists.
- No `tests/` directory exists yet — verification below is manual.

## Order of edits

Do these in order so the app is never in a half-broken state if work pauses between steps:

1. **`static/css/style.css`** — add `.flash-success` next to `.auth-error`. Pure addition, nothing references it yet.
2. **`templates/base.html`** — add the flashed-messages loop. `get_flashed_messages()` returns `[]` until a route calls `flash()`, so this is visually inert until step 4.
3. **`templates/register.html`** — add `value="{{ name or '' }}"` / `value="{{ email or '' }}"` to the name/email inputs. The `or ''` guard means `GET /register` (where `name`/`email` are undefined) still renders an empty form exactly as today. Never add a `value` to the password input.
4. **`app.py`** — last, since it's the only change with real behavior, and by now the templates/CSS it relies on are already in place.

## `app.py` changes

**Imports:** add `os`, `sqlite3`, and from `flask` add `request`, `redirect`, `url_for`, `flash` alongside the existing `Flask`, `render_template`. Add `generate_password_hash` from `werkzeug.security`.

**Secret key:** immediately after `app = Flask(__name__)`, set `app.secret_key` from `os.environ.get("SECRET_KEY")` with a dev-only fallback string (clearly named so it's obviously not production-safe). `flash()` raises without this.

**Route:** change the decorator to `@app.route("/register", methods=["GET", "POST"])`. Keep the `GET` branch exactly as today (`return render_template("register.html")`). On `POST`, run this sequence:

1. **Normalize input.** `name = request.form.get("name", "").strip()`; `email = request.form.get("email", "").strip().lower()`; `password = request.form.get("password", "")` — password is read as-is, never stripped.
2. **Empty-field check.** If `name`, `email`, or `password` is falsy (covers missing/whitespace-only, since name/email are already stripped) → `render_template("register.html", error="Please fill in all fields.", name=name, email=email), 400`. Never pass `password` back.
3. **Email shape check.** If `"@" not in email` → same re-render pattern with an email-format error, `400`.
4. **Password length check.** If `len(password) < 8` → same re-render pattern with a password-length error, `400`.
5. **Insert.** All checks passed: `password_hash = generate_password_hash(password)`. Open `conn = get_db()`. In a `try/except sqlite3.IntegrityError`, execute the parameterized insert (`INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)`) and `conn.commit()`. Wrap both the `try` and `except` in a `finally: conn.close()` so the connection always closes. Only open the connection after validation passes — invalid submissions never touch the DB.
   - **Success:** `flash("Account created. Please log in.")`, `return redirect(url_for("login"))` (302).
   - **`IntegrityError` (duplicate email):** re-render `register.html` with `error="That email is already registered.", name=name, email=email`, status `409`. This is the *only* duplicate-detection mechanism — no separate `SELECT`-then-`INSERT` pre-check (redundant and race-prone).

Every re-render passes exactly `error`, `name`, `email` — never `password` — matching the template edit above.

**Connection-closing strategy rationale:** the codebase has no shared `g.db`/`teardown_appcontext` pattern today; inventing one now would reach beyond this feature's scope. Instead, scope a local `try/finally` to this one route, consistent with how `init_db`/`seed_db` already manage their own connections.

## `templates/base.html` change

Insert a flashed-messages block inside `<main class="main-content">`, directly above `{% block content %}{% endblock %}` (so it appears above whatever each page renders, without every template needing to know about it):

```
{% for message in get_flashed_messages() %}
<div class="flash-success">{{ message }}</div>
{% endfor %}
```

No categories needed — every `flash()` call in this app is a plain string with no `category=` argument, so one fixed class is enough.

## `static/css/style.css` change

Add `.flash-success` next to `.auth-error`, mirroring its shape (padding, border-radius, font-size, margin-bottom) but using the "success" tokens already in `:root`: `background: var(--accent-light); color: var(--accent); border: 1px solid var(--accent);`. No new hex values, no new file — stays in the one global stylesheet.

## `templates/register.html` change

Add `value="{{ name or '' }}"` to the `name` input and `value="{{ email or '' }}"` to the `email` input. Leave the password input untouched (no `value`).

## Verification (manual — no automated tests exist yet)

Run `python app.py` and walk through in a browser, then confirm DB state directly:

1. **Startup** — confirm no tracebacks (missing-import or missing-`secret_key` errors would show here first).
2. **`GET /register`** — still renders an empty form, no error banner, no pre-filled values (regression check).
3. **New registration** — valid name/email/password (≥8 chars) → redirect to `/login`, green `.flash-success` banner "Account created. Please log in." visible there.
4. **Duplicate email, same case** — resubmit the same email → re-render `register.html`, red error "That email is already registered.", HTTP 409 (check Network tab), name/email pre-filled, password field empty.
5. **Duplicate email, different case** — try `DEMO@Spendly.com` against the seeded `demo@spendly.com` → also rejected as duplicate (email is lowercased before the insert attempt).
6. **Short password** — valid name/email, password under 8 chars → 400, error shown, name/email preserved, password empty.
7. **Empty/whitespace-only fields** — blank or spaces-only name/email/password → 400, no crash.
8. **Invalid email shape** — no `@` in email → 400 with the email-format error.
9. **Re-check `GET /register`** after all the above — still a clean empty form, no state leaking across requests.

Direct SQLite checks against `expense_tracker.db` (project root):
- After step 3: `SELECT id, name, email, password_hash FROM users WHERE email = '<new email>';` — exactly one row, `password_hash` is a werkzeug-style hash (e.g. `pbkdf2:sha256:...`), never the plaintext password.
- Verify the hash actually works: in a Python shell, `check_password_hash(stored_hash, original_password)` should return `True`.
- `SELECT COUNT(*) FROM users;` before/after steps 4–8 — count must be unchanged across all of them (no partial inserts on any failure path).
- `SELECT * FROM users WHERE email = 'demo@spendly.com';` — confirm the seeded demo row and its original hash are untouched throughout.
