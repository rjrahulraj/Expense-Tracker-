# Plan: Database Setup (Step 1)

## Context

`database/db.py` is currently a comment-only stub and `app.py` has no DB wiring. This step (per `.claude/specs/01-database-setup.md`) builds the data-layer foundation — `users` and `expenses` tables — that every later feature (auth, profile, expense CRUD) depends on. No new routes, no new dependencies; only `database/db.py` and `app.py` change.

## File: `database/db.py`

Replace the stub with three functions, raw `sqlite3` only, parameterized queries only.

```python
import sqlite3
from werkzeug.security import generate_password_hash

DB_PATH = "expense_tracker.db"

CATEGORIES = ["Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other"]


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn
```

- `DB_PATH = "expense_tracker.db"` — matches `.gitignore` and `CLAUDE.md` §5 (spec offers `spendly.db` as an alternative name, but the project's existing `.gitignore`/`CLAUDE.md` already commit to `expense_tracker.db`, so keep that name for consistency).

**`init_db()`**
- Opens a connection via `get_db()`.
- Runs two `CREATE TABLE IF NOT EXISTS` statements:
  - `users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, created_at TEXT DEFAULT (datetime('now')))`
  - `expenses(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL, amount REAL NOT NULL, category TEXT NOT NULL, date TEXT NOT NULL, description TEXT, created_at TEXT DEFAULT (datetime('now')), FOREIGN KEY (user_id) REFERENCES users(id))`
- `conn.commit()`, then close the connection.

**`seed_db()`**
- Opens a connection via `get_db()`.
- Checks `SELECT COUNT(*) FROM users` (or `SELECT 1 FROM users LIMIT 1`); if any row exists, close connection and return early — no duplication.
- Otherwise:
  - Insert demo user: name `"Demo User"`, email `"demo@spendly.com"`, `password_hash = generate_password_hash("demo123")`. Parameterized `INSERT`, capture `cursor.lastrowid` as `user_id`.
  - Insert 8 sample expenses tied to `user_id`, one per category in `CATEGORIES` (7 categories) plus one extra (e.g. a second `Food` entry) to reach 8, with varying `amount` and `date` values spread across the current month (`YYYY-MM-DD` strings), and short `description` text.
  - `conn.commit()`, close connection.

All SQL uses `?` placeholders — no f-strings/`.format()` in any query string.

## File: `app.py`

- Add import: `from database.db import get_db, init_db, seed_db`
- Immediately after `app = Flask(__name__)`, add:
  ```python
  with app.app_context():
      init_db()
      seed_db()
  ```
- No other changes — existing routes, stub routes, and `app.run(debug=True, port=5001)` stay exactly as-is.

## Out of scope (per spec + CLAUDE.md)

- No new routes, no blueprints, no templates/CSS/JS changes.
- No new pip dependencies (`sqlite3` is stdlib, `werkzeug.security` already installed).
- Don't touch stub routes (`/logout`, `/profile`, expense CRUD).
- Don't commit `expense_tracker.db` (already gitignored).

## Verification

1. Delete any stray `expense_tracker.db` if present (shouldn't exist yet — it's gitignored and not yet created).
2. Run `python app.py` — app should start without errors on port 5001, creating `expense_tracker.db` in the project root.
3. Run it a second time (or just re-import/call `init_db()`/`seed_db()` again) to confirm no errors and no duplicate rows — re-running `seed_db()` should be a no-op.
4. Inspect the DB directly, e.g.:
   ```powershell
   python -c "from database.db import get_db; c = get_db(); print([dict(r) for r in c.execute('SELECT * FROM users')]); print([dict(r) for r in c.execute('SELECT * FROM expenses')])"
   ```
   Confirm: 1 user with a hashed (non-plaintext) password, 8 expenses linked to that user's id, categories matching the fixed list, dates in `YYYY-MM-DD` form.
5. Confirm constraints:
   - Attempt a second insert with the same email → should raise `sqlite3.IntegrityError` (UNIQUE).
   - Attempt an expense insert with a bogus `user_id` → should raise `sqlite3.IntegrityError` (FOREIGN KEY), confirming `PRAGMA foreign_keys = ON` is active.
6. Visit `/`, `/register`, `/login` in the browser to confirm existing routes still render normally (unaffected by the DB wiring).
