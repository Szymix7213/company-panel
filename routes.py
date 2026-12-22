import csv
from functools import wraps
import io
import json
from flask import (
    Blueprint,
    Response,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash
import database as db

bp = Blueprint("main", __name__)

VALID_TABS = {"dashboard", "tasks", "employees", "admin"}
VALID_SORTS = {"id", "deadline", "priority"}


def get_db_path():
    return current_app.config.get("DB_PATH", db.DB_PATH)


def is_admin_authenticated() -> bool:
    return bool(session.get("is_admin"))


def admin_required(view_func):
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not is_admin_authenticated():
            flash("Zaloguj się do panelu admina, aby wykonać tę akcję.", "warning")
            return redirect(url_for("main.index", tab="admin"))
        return view_func(*args, **kwargs)

    return wrapper


def _parse_only_overdue() -> bool:
    return request.args.get("overdue", "").strip().lower() in {"1", "true", "on", "yes"}


@bp.route("/admin/login", methods=["POST"])
def admin_login():
    password = request.form.get("password", "")
    password_hash = current_app.config.get("ADMIN_PASSWORD_HASH", "")

    if password and password_hash and check_password_hash(password_hash, password):
        session["is_admin"] = True
        flash("Zalogowano do panelu admina.", "success")
    else:
        flash("Nieprawidłowe hasło administratora.", "warning")

    return redirect(url_for("main.index", tab="admin"))


@bp.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("is_admin", None)
    flash("Wylogowano z panelu admina.", "success")
    return redirect(url_for("main.index", tab="admin"))


@bp.route("/", methods=["GET"])
def index():
    db_path = get_db_path()
    tasks = db.get_tasks(db_path)
    employees = db.get_employees(db_path)
    completed_tasks = [task for task in tasks if task.get("status") == "Gotowe"]
    category_order = db.get_category_options(tasks)
    category_counts = {
        category: sum(1 for task in tasks if task.get("category") == category)
        for category in category_order
    }

    active_tab = request.args.get("tab", "dashboard")
    if active_tab not in VALID_TABS:
        active_tab = "dashboard"

    selected_status = request.args.get("status", "Wszystkie")
    selected_owner = request.args.get("owner", "Wszyscy")
    selected_priority = request.args.get("priority", "Wszystkie")
    selected_category = request.args.get("category", "Wszystkie")
    search_query = request.args.get("q", "")
    only_overdue = _parse_only_overdue()
    sort_by = request.args.get("sort", "id")
    if sort_by not in VALID_SORTS:
        sort_by = "id"

    edit_id_raw = request.args.get("edit_id", "")
    edit_task = None
    if edit_id_raw.isdigit():
        edit_task = db.get_task_by_id(int(edit_id_raw), db_path)

    overdue_count = sum(
        1
        for t in tasks
        if db.get_deadline_state(t.get("deadline", ""), t.get("status", "")) == "overdue"
    )

    counts = {
        "Wszystkie": len(tasks),
        "Nowe": sum(1 for t in tasks if t.get("status") == "Nowe"),
        "W toku": sum(1 for t in tasks if t.get("status") == "W toku"),
        "Gotowe": sum(1 for t in tasks if t.get("status") == "Gotowe"),
        "Pracownicy": len(employees),
        "Po terminie": overdue_count,
    }

    workload = []
    for emp in employees:
        emp_name = emp.get("name", "")
        emp_tasks = [t for t in tasks if t.get("owner") == emp_name]
        workload.append(
            {
                "id": emp.get("id"),
                "name": emp_name,
                "role": emp.get("role", "Pracownik"),
                "total": len(emp_tasks),
                "open": sum(1 for t in emp_tasks if t.get("status") != "Gotowe"),
                "in_progress": sum(1 for t in emp_tasks if t.get("status") == "W toku"),
                "done": sum(1 for t in emp_tasks if t.get("status") == "Gotowe"),
            }
        )

    filtered_tasks = db.filter_and_sort_tasks(
        tasks,
        selected_status=selected_status,
        selected_owner=selected_owner,
        selected_priority=selected_priority,
        search_query=search_query,
        sort_by=sort_by,
        only_overdue=only_overdue,
        selected_category=selected_category,
    )

    enriched_tasks = []
    for t in filtered_tasks:
        item = dict(t)
        info = db.get_deadline_info(item.get("deadline", ""), item.get("status", ""))
        item["deadline_state"] = info["state"]
        item["deadline_label"] = info["label"]
        enriched_tasks.append(item)

    return render_template(
        "index.html",
        tasks=enriched_tasks,
        completed_tasks=completed_tasks,
        employees=employees,
        counts=counts,
        workload=workload,
        db_exists=db_path.exists(),
        db_name=db_path.name,
        status_order=db.STATUS_ORDER,
        priority_order=db.PRIORITY_ORDER,
        category_order=category_order,
        category_counts=category_counts,
        selected_status=selected_status,
        selected_owner=selected_owner,
        selected_priority=selected_priority,
        selected_category=selected_category,
        search_query=search_query,
        only_overdue=only_overdue,
        sort_by=sort_by,
        edit_task=edit_task,
        active_tab=active_tab,
        is_admin=is_admin_authenticated(),
    )


@bp.route("/add-task", methods=["POST"])
def add_task():
    title = request.form.get("title", "").strip()
    owner = request.form.get("owner", "").strip() or "Nieprzypisane"
    priority = request.form.get("priority", "Średni").strip()
    category = request.form.get("category", "Ogólne").strip()
    deadline = request.form.get("deadline", "")

    if not title:
        flash("Wpisz treść zadania przed dodaniem.", "warning")
        return redirect(url_for("main.index", tab="tasks"))

    db.add_task(title, owner, priority, deadline, category=category, db_path=get_db_path())
    flash("Dodano nowe zadanie.", "success")
    return redirect(url_for("main.index", tab="tasks"))


@bp.route("/edit-task/<int:task_id>", methods=["POST"])
def edit_task(task_id: int):
    title = request.form.get("title", "").strip()
    owner = request.form.get("owner", "").strip() or "Nieprzypisane"
    status = request.form.get("status", "Nowe").strip()
    priority = request.form.get("priority", "Średni").strip()
    category = request.form.get("category", "Ogólne").strip()
    deadline = request.form.get("deadline", "")

    if not title:
        flash("Treść zadania nie może być pusta.", "warning")
        return redirect(url_for("main.index", tab="tasks", edit_id=task_id))

    db.update_task(
        task_id,
        title,
        owner,
        status,
        priority,
        deadline,
        category=category,
        db_path=get_db_path(),
    )
    flash("Zapisano zmiany w zadaniu.", "success")
    return redirect(url_for("main.index", tab="tasks"))


@bp.route("/toggle-task/<int:task_id>", methods=["POST"])
def toggle_task(task_id: int):
    db.cycle_task_status(task_id, get_db_path())
    flash("Zmieniono status zadania.", "success")
    return redirect(url_for("main.index", tab="tasks"))


@bp.route("/delete-task/<int:task_id>", methods=["POST"])
def delete_task(task_id: int):
    db.delete_task(task_id, get_db_path())
    flash("Usunięto zadanie.", "success")
    return redirect(url_for("main.index", tab="tasks"))


@bp.route("/export-tasks", methods=["GET"])
def export_tasks():
    tasks = db.get_tasks(get_db_path())
    selected_status = request.args.get("status", "Wszystkie")
    selected_owner = request.args.get("owner", "Wszyscy")
    selected_priority = request.args.get("priority", "Wszystkie")
    selected_category = request.args.get("category", "Wszystkie")
    search_query = request.args.get("q", "")
    only_overdue = _parse_only_overdue()
    sort_by = request.args.get("sort", "id")
    if sort_by not in VALID_SORTS:
        sort_by = "id"

    rows = db.filter_and_sort_tasks(
        tasks,
        selected_status,
        selected_owner,
        selected_priority,
        search_query,
        sort_by,
        only_overdue=only_overdue,
        selected_category=selected_category,
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(["ID", "Zadanie", "Kategoria", "Osoba", "Status", "Priorytet", "Termin"])
    for t in rows:
        writer.writerow(
            [
                t.get("id", ""),
                t.get("title", ""),
                t.get("category", "Ogólne"),
                t.get("owner", ""),
                t.get("status", ""),
                t.get("priority", "Średni"),
                t.get("deadline", ""),
            ]
        )

    csv_bytes = ("\ufeff" + buffer.getvalue()).encode("utf-8")
    return Response(
        csv_bytes,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=zadania.csv"},
    )


@bp.route("/add-employee", methods=["POST"])
def add_employee():
    name = request.form.get("name", "").strip()
    role = request.form.get("role", "").strip() or "Pracownik"
    ok, message = db.add_employee(name, role, get_db_path())
    flash(message, "success" if ok else "warning")
    return redirect(url_for("main.index", tab="employees"))


@bp.route("/delete-employee/<int:employee_id>", methods=["POST"])
def delete_employee(employee_id: int):
    ok, message = db.delete_employee(employee_id, get_db_path())
    flash(message, "success" if ok else "warning")
    return redirect(url_for("main.index", tab="employees"))


@bp.route("/admin/clear-completed", methods=["POST"])
@admin_required
def clear_completed_tasks():
    removed_count = db.clear_completed_tasks(get_db_path())
    flash(f"Wyczyszczono ukończone zadania ({removed_count}).", "success")
    return redirect(url_for("main.index", tab="admin"))


@bp.route("/admin/backup", methods=["GET"])
@admin_required
def download_backup():
    db_path = get_db_path()
    payload = {
        "tasks": db.get_tasks(db_path),
        "employees": db.get_employees(db_path),
    }
    raw_json = json.dumps(payload, ensure_ascii=False, indent=2)
    return Response(
        raw_json.encode("utf-8"),
        mimetype="application/json; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=backup_panel.json"},
    )