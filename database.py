from contextlib import contextmanager
from datetime import date
from pathlib import Path
import sqlite3

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "panel.db"

STATUS_ORDER = ["Nowe", "W toku", "Gotowe"]
PRIORITY_ORDER = ["Niski", "Średni", "Wysoki"]
CATEGORY_ORDER = ["Ogólne", "Projekty", "Klienci", "Faktury", "Spotkania", "IT / Admin"]
PRIORITY_RANK = {"Wysoki": 1, "Średni": 2, "Niski": 3}

DEFAULT_EMPLOYEES = [
    ("Ania", "Specjalistka ds. klienta"),
    ("Marek", "Administracja i finanse"),
]

DEFAULT_TASKS = [
    ("Przygotowac oferte dla klienta", "Ania", "W toku", "Wysoki", "", "Klienci"),
    ("Sprawdzic faktury za hosting", "Marek", "Nowe", "Średni", "", "Faktury"),
]


@contextmanager
def db_connection(db_path: Path = DB_PATH):
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_tasks_category_column(conn: sqlite3.Connection) -> None:
    columns = [row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()]
    if "category" not in columns:
        conn.execute("ALTER TABLE tasks ADD COLUMN category TEXT NOT NULL DEFAULT 'Ogólne'")


def get_category_options(tasks: list[dict]) -> list[str]:
    legacy_categories = {
        str(task.get("category") or "").strip()
        for task in tasks
    } - set(CATEGORY_ORDER)
    legacy_categories.discard("")
    return [*CATEGORY_ORDER, *sorted(legacy_categories, key=str.casefold)]


def init_db(db_path: Path = DB_PATH) -> None:
    with db_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS employees (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                role TEXT NOT NULL DEFAULT 'Pracownik'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                owner TEXT NOT NULL DEFAULT 'Nieprzypisane',
                status TEXT NOT NULL DEFAULT 'Nowe',
                priority TEXT NOT NULL DEFAULT 'Średni',
                deadline TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'Ogólne'
            )
            """
        )
        _ensure_tasks_category_column(conn)

        emp_count = conn.execute("SELECT COUNT(*) AS cnt FROM employees").fetchone()["cnt"]
        if emp_count == 0:
            conn.executemany(
                "INSERT INTO employees (name, role) VALUES (?, ?)",
                DEFAULT_EMPLOYEES,
            )

        task_count = conn.execute("SELECT COUNT(*) AS cnt FROM tasks").fetchone()["cnt"]
        if task_count == 0:
            conn.executemany(
                """
                INSERT INTO tasks (title, owner, status, priority, deadline, category)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                DEFAULT_TASKS,
            )


def normalize_deadline(raw_deadline: str) -> str:
    cleaned = (raw_deadline or "").strip()
    if not cleaned:
        return ""
    try:
        return date.fromisoformat(cleaned).isoformat()
    except ValueError:
        return ""


def _polish_day_word(days: int) -> str:
    return "dzień" if abs(days) == 1 else "dni"


def get_deadline_info(deadline_str: str, status: str) -> dict:
    if not deadline_str:
        return {"state": "none", "label": ""}

    try:
        d = date.fromisoformat(deadline_str)
    except ValueError:
        return {"state": "none", "label": ""}

    diff_days = (d - date.today()).days

    if status == "Gotowe":
        if diff_days < 0:
            n = abs(diff_days)
            return {"state": "done", "label": f"{n} {_polish_day_word(n)} po terminie"}
        if diff_days == 0:
            return {"state": "done", "label": "termin na dziś"}
        return {"state": "done", "label": f"termin za {diff_days} {_polish_day_word(diff_days)}"}

    if diff_days < 0:
        n = abs(diff_days)
        return {"state": "overdue", "label": f"{n} {_polish_day_word(n)} po terminie"}
    if diff_days == 0:
        return {"state": "today", "label": "dziś upływa termin"}
    return {"state": "upcoming", "label": f"termin za {diff_days} {_polish_day_word(diff_days)}"}


def get_deadline_state(deadline_str: str, status: str) -> str:
    return get_deadline_info(deadline_str, status)["state"]


def get_employees(db_path: Path = DB_PATH) -> list[dict]:
    with db_connection(db_path) as conn:
        rows = conn.execute("SELECT id, name, role FROM employees ORDER BY id ASC").fetchall()
        return [dict(r) for r in rows]


def get_tasks(db_path: Path = DB_PATH) -> list[dict]:
    with db_connection(db_path) as conn:
        _ensure_tasks_category_column(conn)
        rows = conn.execute(
            "SELECT id, title, owner, status, priority, deadline, category FROM tasks ORDER BY id ASC"
        ).fetchall()
        tasks = []
        for r in rows:
            item = dict(r)
            if item["priority"] not in PRIORITY_ORDER:
                item["priority"] = "Średni"
            if item["status"] not in STATUS_ORDER:
                item["status"] = "Nowe"
            if not item.get("category"):
                item["category"] = "Ogólne"
            tasks.append(item)
        return tasks


def get_task_by_id(task_id: int, db_path: Path = DB_PATH) -> dict | None:
    with db_connection(db_path) as conn:
        _ensure_tasks_category_column(conn)
        row = conn.execute(
            "SELECT id, title, owner, status, priority, deadline, category FROM tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        return dict(row) if row else None


def add_task(
    title: str,
    owner: str,
    priority: str,
    deadline: str,
    category: str = "Ogólne",
    db_path: Path = DB_PATH,
) -> None:
    clean_priority = priority if priority in PRIORITY_ORDER else "Średni"
    clean_category = (category or "").strip() or "Ogólne"
    clean_owner = (owner or "").strip() or "Nieprzypisane"
    clean_deadline = normalize_deadline(deadline)
    with db_connection(db_path) as conn:
        _ensure_tasks_category_column(conn)
        conn.execute(
            """
            INSERT INTO tasks (title, owner, status, priority, deadline, category)
            VALUES (?, ?, 'Nowe', ?, ?, ?)
            """,
            (title.strip(), clean_owner, clean_priority, clean_deadline, clean_category),
        )


def update_task(
    task_id: int,
    title: str,
    owner: str,
    status: str,
    priority: str,
    deadline: str,
    category: str = "Ogólne",
    db_path: Path = DB_PATH,
) -> None:
    clean_status = status if status in STATUS_ORDER else "Nowe"
    clean_priority = priority if priority in PRIORITY_ORDER else "Średni"
    clean_category = (category or "").strip() or "Ogólne"
    clean_owner = (owner or "").strip() or "Nieprzypisane"
    clean_deadline = normalize_deadline(deadline)
    with db_connection(db_path) as conn:
        _ensure_tasks_category_column(conn)
        conn.execute(
            """
            UPDATE tasks
            SET title = ?, owner = ?, status = ?, priority = ?, deadline = ?, category = ?
            WHERE id = ?
            """,
            (
                title.strip(),
                clean_owner,
                clean_status,
                clean_priority,
                clean_deadline,
                clean_category,
                task_id,
            ),
        )


def cycle_task_status(task_id: int, db_path: Path = DB_PATH) -> None:
    task = get_task_by_id(task_id, db_path)
    if not task:
        return
    current = task["status"] if task["status"] in STATUS_ORDER else "Nowe"
    next_status = STATUS_ORDER[(STATUS_ORDER.index(current) + 1) % len(STATUS_ORDER)]
    with db_connection(db_path) as conn:
        conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (next_status, task_id))


def delete_task(task_id: int, db_path: Path = DB_PATH) -> None:
    with db_connection(db_path) as conn:
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))


def add_employee(name: str, role: str, db_path: Path = DB_PATH) -> tuple[bool, str]:
    clean_name = (name or "").strip()
    clean_role = (role or "").strip() or "Pracownik"
    if not clean_name:
        return False, "Podaj imię pracownika."
    try:
        with db_connection(db_path) as conn:
            conn.execute(
                "INSERT INTO employees (name, role) VALUES (?, ?)",
                (clean_name, clean_role),
            )
        return True, f"Dodano pracownika: {clean_name}."
    except sqlite3.IntegrityError:
        return False, f"Pracownik o imieniu „{clean_name}” już istnieje."


def delete_employee(employee_id: int, db_path: Path = DB_PATH) -> tuple[bool, str]:
    with db_connection(db_path) as conn:
        emp = conn.execute(
            "SELECT id, name FROM employees WHERE id = ?",
            (employee_id,),
        ).fetchone()
        if not emp:
            return False, "Nie znaleziono pracownika."

        open_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM tasks WHERE owner = ? AND status != 'Gotowe'",
            (emp["name"],),
        ).fetchone()["cnt"]

        if open_count > 0:
            return (
                False,
                f"Pracownik {emp['name']} ma jeszcze otwarte zadania ({open_count}) — najpierw przepisz lub zamknij zadania.",
            )

        conn.execute("DELETE FROM employees WHERE id = ?", (employee_id,))
        return True, "Usunięto pracownika z listy."


def clear_completed_tasks(db_path: Path = DB_PATH) -> int:
    with db_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE status = 'Gotowe'")
        return cursor.rowcount


def filter_and_sort_tasks(
    tasks: list[dict],
    selected_status: str,
    selected_owner: str,
    selected_priority: str,
    search_query: str,
    sort_by: str = "id",
    only_overdue: bool = False,
    selected_category: str = "Wszystkie",
) -> list[dict]:
    result = list(tasks)

    if selected_status in STATUS_ORDER:
        result = [t for t in result if t.get("status") == selected_status]
    if selected_owner != "Wszyscy" and selected_owner.strip():
        result = [t for t in result if t.get("owner") == selected_owner]
    if selected_priority in PRIORITY_ORDER:
        result = [t for t in result if t.get("priority") == selected_priority]
    if selected_category != "Wszystkie":
        result = [t for t in result if t.get("category", "Ogólne") == selected_category]
    if only_overdue:
        result = [
            t
            for t in result
            if get_deadline_state(t.get("deadline", ""), t.get("status", "")) == "overdue"
        ]

    query_clean = (search_query or "").strip().lower()
    if query_clean:
        result = [
            t
            for t in result
            if query_clean in str(t.get("title", "")).lower()
            or query_clean in str(t.get("owner", "")).lower()
            or query_clean in str(t.get("category", "")).lower()
        ]

    if sort_by == "priority":
        result.sort(
            key=lambda t: (
                PRIORITY_RANK.get(t.get("priority", "Średni"), 99),
                t.get("id", 0),
            )
        )
    elif sort_by == "deadline":
        result.sort(
            key=lambda t: (
                1 if not t.get("deadline") else 0,
                t.get("deadline") or "9999-12-31",
                t.get("id", 0),
            )
        )
    else:
        result.sort(key=lambda t: t.get("id", 0))

    return result