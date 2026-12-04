# CLAUDE.md — Spendly

Spendly is a personal expense tracker built as a **step-by-step learning project**. Each step adds one small, well-scoped feature. Favor clarity and simplicity over cleverness.

- **Location:** `C:\Users\RahulRaj1\Desktop\expense-tracker` (Windows)
- **Git:** `main` branch; history is small and feature-per-commit (landing page, footer links, terms, privacy, hero redesign, YouTube modal).

---

## 1. Tech Stackf

| Layer | Choice | Notes |
|---|---|---|
| Backend | Flask `3.1.3`, Werkzeug `3.1.6` | Single `app.py` |
| Templates | Jinja2 | Server-rendered; **no SPA / JS framework** |
| Frontend JS | Vanilla JS only | Intentional constraint — `static/js/main.js` |
| CSS | One global stylesheet | `static/css/style.css` |
| Database | SQLite via stdlib `sqlite3` | **Planned, not yet implemented**; no ORM |
| Testing | `pytest==8.3.5`, `pytest-flask==1.3.0` | Declared in `requirements.txt`; **no tests exist yet** |

---

## 2. Project Structure

```
expense-tracker/
├── app.py                  # Single Flask app; ALL routes live here
├── database/
│   ├── __init__.py         # Empty
│   └── db.py               # Stub: get_db(), init_db(), seed_db() (comments only)
├── templates/
│   ├── base.html           # Shared shell: nav, footer, {% block content %}, {% block scripts %}
│   ├── landing.html
│   ├── login.html
│   ├── register.html
│   ├── terms.html
│   └── privacy.html        # All pages extend base.html
├── static/
│   ├── css/style.css       # Only stylesheet (no per-page CSS)
│   └── js/main.js          # Placeholder; vanilla JS only
├── docs/codemie/analytics/ # CodeMie JSON exports — unrelated to the app
├── requirements.txt
├── .gitignore              # venv/, expense_tracker.db, __pycache__/, .env, etc.
└── file.txt                # Untracked scratch log of past prompts — NOT documentation
```

---

## 3. Commands

Run from the project root in a Windows terminal.

```powershell
# One-time setup
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt

# Run the app (port 5001, debug=True)
python app.py
# → http://localhost:5001

# Tests (once test files exist)
pytest
pytest -v
pytest tests/test_<name>.py::test_<case>   # single test
```

---

## 4. Routes

**Implemented**

| Route | Template | Purpose |
|---|---|---|
| `/` | `landing.html` | Landing page |
| `/register` | `register.html` | Sign-up |
| `/login` | `login.html` | Sign-in |
| `/terms` | `terms.html` | Terms of service |
| `/privacy` | `privacy.html` | Privacy policy |

**Stubs (return plain text — reserved for later steps; do not implement unless asked)**

`/logout`, `/profile`, `/expenses/add`, `/expenses/<id>/edit`, `/expenses/<id>/delete`

---

## 5. Database Plan (`database/db.py`)

Not implemented yet. Intended functions:

- `get_db()` — open SQLite connection, set `row_factory = sqlite3.Row`, enable `PRAGMA foreign_keys = ON`
- `init_db()` — create schema with `CREATE TABLE IF NOT EXISTS`
- `seed_db()` — insert sample data for development

DB file: `expense_tracker.db` (gitignored). Never commit it.

---

## 6. Code Style

**Python**
- Follow PEP 8; 4-space indent; `snake_case` for functions/variables.
- Keep routes thin and readable; one function per route, descriptive names.
- Use `render_template` for pages; keep logic out of templates beyond simple Jinja control flow.
- Short comments explaining *why*, since this is a learning project.

**SQL / DB**
- Raw `sqlite3` only — **no SQLAlchemy or any ORM**.
- Always use parameterized queries (`?` placeholders). Never build SQL with f-strings or string concatenation.
- Close/teardown connections properly (e.g. `teardown_appcontext` or context managers).

**Jinja2 templates**
- Every page extends `base.html` and fills `{% block content %}`; page-specific JS goes in `{% block scripts %}`.
- Use `url_for()` for links and static assets — no hard-coded paths.
- Rely on Jinja autoescaping; avoid `|safe` unless strictly necessary.

**CSS**
- All styles go in `static/css/style.css`. Do **not** create per-page stylesheets (e.g. `landing.css`), even though some past commit messages mention it.
- Keep class names descriptive; reuse existing classes before adding new ones.

**JavaScript**
- Vanilla JS only, in `static/js/main.js` (or inline in `{% block scripts %}` when page-specific).
- No jQuery, React, Vue, Alpine, htmx, bundlers, or npm tooling. No CDN frameworks.
- Prefer `addEventListener`, `querySelector`, `fetch`; `const`/`let` only (no `var`).

---

## 7. Preferred Libraries

- **Allowed:** Flask, Werkzeug (e.g. `generate_password_hash` / `check_password_hash` for passwords), stdlib `sqlite3`, pytest, pytest-flask.
- **Avoid unless explicitly requested:** ORMs, frontend frameworks, CSS frameworks, extra Flask extensions (Flask-Login, Flask-SQLAlchemy, WTForms, etc.).
- Adding any new dependency requires pinning it in `requirements.txt` and confirming with the user first.

---

## 8. Critical Rules

1. **Vanilla JS only.** This is a deliberate constraint — never introduce a JS framework or library.
2. **No ORM.** Raw `sqlite3` with parameterized queries.
3. **Stay strictly in scope.** Past work was tightly limited (often one section or one file). Change only what the task names; do not refactor, reformat, or "improve" unrelated code.
4. **One global stylesheet.** Edit `static/css/style.css`; don't add new CSS files.
5. **All routes stay in `app.py`.** Don't split into blueprints unless asked.
6. **Don't implement stub routes** (`/logout`, `/profile`, expense CRUD) unless the current step asks for them.
7. **Don't touch** `file.txt` or `docs/codemie/analytics/` — they're unrelated to the app. Never commit `file.txt`.
8. **Never commit** `venv/`, `expense_tracker.db`, `.env`, or `__pycache__/`.
9. **Never store plain-text passwords.** Hash with Werkzeug when auth is built.
10. **Don't use `debug=True` outside local dev** (it's on for `python app.py` on port 5001 only).
11. **Keep templates consistent.** New pages extend `base.html`; don't duplicate nav/footer markup.

---

## 9. Workflow Expectations

- Work **one step at a time**; finish and verify before moving on.
- After each change, give a short (1–2 line) summary of what was done.
- When adding a feature: route in `app.py` → template extending `base.html` → styles in `style.css` → JS (if needed) in `main.js` → DB function in `db.py` (if needed).
- Once tests exist, put them in `tests/` named `test_*.py`, using `pytest-flask` fixtures (`client`, `app`). Run `pytest` before declaring a step done.
- Commit messages: short, imperative, describing the single feature (e.g. "Add privacy page").

---

## 10. Known Quirks

- `file.txt` is a history of past prompts (footer links, terms/privacy pages, hero redesign, YouTube modal) — reference only.
- Some older commit messages mention `landing.css`, but no such file exists; all styling lives in `style.css`.
- `database/db.py` and `static/js/main.js` are placeholders — expect them to be filled in during later steps.
