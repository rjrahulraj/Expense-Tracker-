# Implementation Plan: Profile Page (Step 4)

## Context

`/profile` was a plain-text stub (`"Profile page — coming in Step 4"`), even though Steps 1-3 already built the `users` table, registration, and session-based login/logout — so a real signed-in user exists to show a profile for. This step makes the user-info part of `/profile` real (name, email, initials, member-since, backed by a `SELECT` against `users`) while the summary stats, transaction history, and category breakdown stay hardcoded placeholders — real `expenses` queries are explicitly deferred to Steps 7-9. It's display-only: no editing, password change, or avatar upload. A follow-up request in the same session also changed where a *logged-in* visitor lands: successful login, and visiting `/login`/`/register` while already signed in, now go to `/profile` instead of `/`.

Full detailed spec: `.claude/specs/04-profile-page.md` (written, then revised on disk to make sections 2-4 hardcoded placeholders instead of live `expenses` queries — the revision was treated as the real intent).

Scope is deliberately tight: `app.py` (`/profile` route + the three `landing`→`profile` redirect targets), one new template (`templates/profile.html`), additive CSS in `static/css/style.css` only, and new `tests/conftest.py` + `tests/test_profile.py`. No new DB tables/columns, no `expenses` queries, no new routes, no edits to `templates/base.html` (its nav already links to `url_for('profile')` from Step 3), no new dependencies.

A generic `.claude/skills/profile-page/SKILL.md` ("spendly-ui-designer") exists and recommends Lucide icons via an `unpkg.com` CDN script plus a different palette. This was intentionally **not** followed — it conflicts with `CLAUDE.md`'s higher-priority rules (vanilla JS only, no CDN frameworks, confirm before new dependencies). All visuals use plain HTML/CSS and existing `:root` variables, following the precedent of `base.html`'s `◈` Unicode brand icon and the `₹` literal used elsewhere.

## Current state (confirmed by reading the code before implementing)

- `app.py`: `/profile` was `@app.route("/profile")` → `return "Profile page — coming in Step 4"`. `login()`/`register()` already demonstrate the connection pattern to mirror (`conn = get_db()` → `try/finally: conn.close()`), and the logged-in guard pattern (`if session.get("user_id"): return redirect(...)`).
- `database/db.py`: `users` table has `id`, `name`, `email`, `password_hash`, `created_at` (`TEXT DEFAULT (datetime('now'))`) — everything the info card needs. `expenses` table exists (seeded with 8 sample rows totalling ₹6,220.50 across 7 categories) but is intentionally not queried this step.
- `templates/base.html`: nav already has `<a href="{{ url_for('profile') }}">{{ session.get("user_name") or "Profile" }}</a>` when logged in (added in Step 3) — confirmed no change needed.
- `static/css/style.css`: `.auth-card` (background/border/radius/padding only, nothing form-specific) is safe to reuse for the info card. `.mock-stat*` classes exist but are landing-page hero-mockup specific (fixed 3-column grid, category colors that don't match real `CATEGORIES`, and `.mock-stat-delta-positive` hardcodes `#2a9d5c`) — decided **not** to reuse/extend them; added an independent `.profile-*` family instead so the two pages can't break each other.
- No `tests/` source files existed, but stale `tests/__pycache__/test_profile.cpython-*.pyc` / `conftest.cpython-*.pyc` artifacts confirmed those exact filenames were used before in some prior session/branch. No `pytest.ini`/`pyproject.toml`. `requirements.txt` already pins `pytest==8.3.5` and `pytest-flask==1.3.0`.

## Order of edits

1. **`app.py` imports** — add `from datetime import datetime`.
2. **`app.py` `/profile`** — replace the stub with the real route.
3. **`templates/profile.html`** (new) — four sections, real info card + three hardcoded sections wrapped in a placeholder comment.
4. **`static/css/style.css`** — new "Profile page" section inserted before `/* Responsive */`, plus two additions to the existing `@media` blocks.
5. **`tests/conftest.py` + `tests/test_profile.py`** (new) — pytest-flask `app`/`client` fixtures and two route tests.
6. **(Follow-up request) `app.py`** — change the three `redirect(url_for("landing"))` calls in `register()`'s guard, `login()`'s guard, and `login()`'s success path to `redirect(url_for("profile"))`.

## `app.py` changes

**`/profile` route:**
```python
@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
    finally:
        conn.close()

    if user is None:
        session.clear()
        return redirect(url_for("login"))

    parts = (user["name"] or "").split()
    initials = "".join(p[0] for p in parts[:2]).upper() or "?"

    member_since = None
    if user["created_at"]:
        try:
            member_since = datetime.strptime(
                user["created_at"], "%Y-%m-%d %H:%M:%S"
            ).strftime("%d %b %Y")
        except (ValueError, TypeError):
            member_since = None

    return render_template(
        "profile.html", user=user, member_since=member_since, initials=initials
    )
```
- Logged-out guard first, matching `register()`/`login()`'s existing style.
- `password_hash` is never selected, so it can never reach the template.
- Stale session (a `user_id` with no matching row) clears the session and redirects to `/login` rather than crashing.
- `initials`: first letter of up to the first two words of `name`, uppercased, `"?"` if empty — one expression, no special-casing needed.
- `member_since`: parses sqlite's `datetime('now')` format; `NULL`/malformed/non-string values fall back to `None` → template shows `—`, never a 500.
- No `flash()` — a plain `GET` with nothing user-actionable, consistent with `landing()`/`terms()`/`privacy()`.

**Logged-in redirect targets (follow-up request):** all three `redirect(url_for("landing"))` calls below became `redirect(url_for("profile"))`:
- `register()`'s `if session.get("user_id"):` guard.
- `login()`'s `if session.get("user_id"):` guard.
- `login()`'s success path, after `session["user_id"]`/`session["user_name"]` are set and the welcome flash is queued.

Net effect: a signed-in visitor who hits `/login` or `/register` (GET or POST) is sent to `/profile`, and a fresh successful login lands on `/profile` instead of `/`. Visiting `/` directly while logged in is unchanged — it still renders the landing page (confirmed in scope with the user before implementing; no guard added to `landing()`).

## `templates/profile.html` (new)

Extends `base.html`. Four sections inside `.profile-section` > `.profile-container`:
1. **User info card (real)** — `.auth-card.profile-info-card` with `.profile-avatar` (`{{ initials }}`), `.profile-name` (`{{ user["name"] }}`), `.profile-email` (`{{ user["email"] }}`), `.profile-member-since` (`Member since {{ member_since or "—" }}`). No `|safe` anywhere — relies on Jinja autoescaping.
2. **Stats row (hardcoded)** — `.profile-stats` grid of three `.profile-stat` cards: Total spent `₹6,220.50`, Transactions `8`, Top category `Shopping`. Figures equal the sum/count/max of `seed_db()`'s `sample_expenses`, so the placeholder already looks right against the seeded demo data.
3. **Transaction table (hardcoded)** — `.profile-card` > `.profile-table-scroll` (`overflow-x: auto`) > `.profile-table`, 8 rows mirroring `sample_expenses` (most-recent-first), each category as `<span class="category-badge category-badge--{accent|amber|neutral}">`, amounts right-aligned with a literal `₹` prefix.
4. **Category breakdown (hardcoded)** — `.profile-card` > `.profile-bars` > one `.profile-bar-row` per category (label, `.profile-bar-track > .profile-bar-fill` with inline `style="width: N%"`, `₹` amount), ordered by amount descending. Percentages are each category's exact share of `₹6,220.50`, summing to 100%.

Sections 2-4 are wrapped in `<!-- PLACEHOLDER DATA: replace with real queries in Steps 7-9 -->` ... `<!-- END PLACEHOLDER DATA -->`.

Badge-variant mapping (reuses existing tokens, not `--danger` which signals errors elsewhere):
| Category | Badge class | Token |
|---|---|---|
| Food, Health | `category-badge--accent` | `var(--accent)` / `var(--accent-light)` |
| Bills, Shopping | `category-badge--amber` | `var(--accent-2)` / `var(--accent-2-light)` |
| Transport, Entertainment, Other | `category-badge--neutral` | `var(--ink-muted)` / `var(--border-soft)` |

## `static/css/style.css` changes

New "Profile page" section inserted immediately before `/* Responsive */` (after "Legal pages"): `.profile-section`, `.profile-container`, `.profile-info-card`, `.profile-avatar`, `.profile-name`, `.profile-email`, `.profile-member-since`, `.profile-stats`, `.profile-stat(-label/-value)`, `.profile-card(-title)`, `.profile-table-scroll`, `.profile-table` (+ `th`/`td`, `min-width: 480px` so the scroll wrapper has something to scroll), `.profile-amount`, `.category-badge` + its 3 modifiers, `.profile-bars`, `.profile-bar-row(-label/-track/-fill/-amount)`. Every color is one of the existing `:root` variables — no new hex values.

Extended the existing media queries instead of adding new ones:
- `@media (max-width: 900px)` — added `.profile-stats { grid-template-columns: 1fr; }` and a tighter `.profile-bar-row` grid.
- `@media (max-width: 600px)` — added smaller `.profile-section` padding and a smaller `.profile-avatar`.

## `tests/conftest.py` + `tests/test_profile.py` (new)

Not listed in the spec's "Files to create," but required by its Definition of Done. Created fresh (the stale `.pyc` files only confirmed the expected filenames).

```python
# tests/conftest.py
import pytest
from app import app as flask_app

@pytest.fixture
def app():
    flask_app.config.update(TESTING=True)
    yield flask_app
```
pytest-flask derives the `client` fixture from this automatically.

```python
# tests/test_profile.py
def test_profile_redirects_when_logged_out(client):
    response = client.get("/profile")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

def test_profile_shows_user_when_logged_in(client):
    client.post("/login", data={"email": "demo@spendly.com", "password": "demo123"})
    response = client.get("/profile")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert "Demo User" in body
    assert "demo@spendly.com" in body
```
Runs against the real gitignored `expense_tracker.db` — no test-DB isolation exists yet, consistent with the current architecture. `client.post` then `client.get` on the same client share the session cookie automatically. **Known risk, not fixed here:** `seed_db()` only seeds the demo user if `users` is empty, so a pre-existing non-demo row from manual testing would make the second test fail at the login step; if that happens, delete the local `expense_tracker.db` and rerun.

## Verification (performed, all passed)

1. `pytest -v` — both new tests pass.
2. `python -c` smoke test via `app.test_client()`: logged-out `GET /profile` → `302` to `/login`; logged-in `GET /profile` → `200`, response body contains no `password_hash`, no `$`, and does contain `₹`.
3. `python app.py` boots without import/startup errors.
4. After the follow-up redirect change: `POST /login` with valid credentials → `302 /profile`; `GET /login` while logged in → `302 /profile`; `GET /register` while logged in → `302 /profile`. Re-ran `pytest -v` — still 2/2 passing.
5. `git status` — only `app.py`, `static/css/style.css` modified, plus new `templates/profile.html`, `tests/`, `.claude/specs/04-profile-page.md` untracked; nothing under `docs/codemie/analytics/` or `file.txt` touched.
