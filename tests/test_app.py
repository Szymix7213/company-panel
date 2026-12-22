from datetime import date, timedelta
from pathlib import Path
import sqlite3
import tempfile
import unittest
from app import create_app
import database as db


class CompanyPanelTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_panel.db"
        self.app = create_app(
            {
                "TESTING": True,
                "DB_PATH": self.db_path,
                "ADMIN_PASSWORD": "tajne-haslo-test",
            }
        )
        self.client = self.app.test_client()
        self.client.__enter__()

    def tearDown(self) -> None:
        try:
            self.client.__exit__(None, None, None)
        finally:
            self.tmp_dir.cleanup()

    def test_dashboard_and_tabs_load(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Pulpit", res.get_data(as_text=True))

        res_tasks = self.client.get("/?tab=tasks")
        self.assertEqual(res_tasks.status_code, 200)
        self.assertIn("Przygotowac oferte dla klienta", res_tasks.get_data(as_text=True))

    def test_add_toggle_edit_and_delete_task(self) -> None:
        self.client.post(
            "/add-task",
            data={
                "title": "Testowe zadanie",
                "owner": "Ania",
                "priority": "Wysoki",
                "deadline": "2026-12-31",
            },
            follow_redirects=True,
        )
        html = self.client.get("/?tab=tasks").get_data(as_text=True)
        self.assertIn("Testowe zadanie", html)
        self.assertIn("2026-12-31", html)

        self.client.post("/toggle-task/1", follow_redirects=True)
        self.client.post(
            "/edit-task/1",
            data={
                "title": "Zmieniona oferta",
                "owner": "Ania",
                "status": "Gotowe",
                "priority": "Niski",
                "deadline": "",
            },
            follow_redirects=True,
        )
        html_after_edit = self.client.get("/?tab=tasks").get_data(as_text=True)
        self.assertIn("Zmieniona oferta", html_after_edit)

        self.client.post("/delete-task/1", follow_redirects=True)
        html_after_del = self.client.get("/?tab=tasks").get_data(as_text=True)
        self.assertNotIn("Zmieniona oferta", html_after_del)

    def test_category_create_edit_filter_and_export(self) -> None:
        self.assertEqual(
            db.CATEGORY_ORDER,
            ["Ogólne", "Projekty", "Klienci", "Faktury", "Spotkania", "IT / Admin"],
        )
        self.client.post(
            "/add-task",
            data={
                "title": "Zadanie kategorii",
                "owner": "Ania",
                "priority": "Średni",
                "deadline": "",
                "category": "Faktury",
            },
        )
        task = next(task for task in db.get_tasks(self.db_path) if task["title"] == "Zadanie kategorii")
        self.assertEqual(task["category"], "Faktury")

        all_html = self.client.get("/?tab=tasks").get_data(as_text=True)
        self.assertIn('name="category"', all_html)
        self.assertIn('<span class="badge cat-badge">Faktury</span>', all_html)
        self.assertIn('class="table-wrap"', all_html)
        self.assertIn("category=Faktury", all_html)

        filtered_html = self.client.get("/?tab=tasks&category=Faktury").get_data(as_text=True)
        self.assertIn("Zadanie kategorii", filtered_html)
        self.assertNotIn("Przygotowac oferte dla klienta", filtered_html)

        edit_html = self.client.get(f"/?tab=tasks&edit_id={task['id']}").get_data(as_text=True)
        self.assertIn('<option value="Faktury" selected>', edit_html)
        self.client.post(
            f"/edit-task/{task['id']}",
            data={
                "title": "Zadanie kategorii",
                "owner": "Ania",
                "status": "Nowe",
                "priority": "Średni",
                "deadline": "",
                "category": "IT / Admin",
            },
        )

        export = self.client.get("/export-tasks?category=IT%20%2F%20Admin")
        export_text = export.get_data(as_text=True)
        self.assertIn("Kategoria", export_text)
        self.assertIn("IT / Admin", export_text)
        self.assertIn("Zadanie kategorii", export_text)

        css = self.client.get("/static/style.css")
        try:
            self.assertEqual(css.status_code, 200)
            self.assertIn(b".cat-badge", css.data)
            self.assertIn(b':root[data-theme="light"]', css.data)
        finally:
            css.close()

    def test_legacy_category_is_preserved_and_quick_filter_works(self) -> None:
        db.add_task(
            "Stare zadanie finansowe",
            "Marek",
            "Średni",
            "",
            category="Finanse",
            db_path=self.db_path,
        )

        sidebar_html = self.client.get("/").get_data(as_text=True)
        self.assertIn("Finanse", sidebar_html)
        self.assertIn("category=Finanse", sidebar_html)
        self.assertIn('<span>Finanse</span>\n          <span class="category-count">1</span>', sidebar_html)

        filtered_html = self.client.get("/?tab=tasks&category=Finanse").get_data(as_text=True)
        self.assertIn("Stare zadanie finansowe", filtered_html)
        self.assertNotIn("Sprawdzic faktury za hosting", filtered_html)
        self.assertIn('class="category-shortcut active"', filtered_html)

    def test_existing_database_migrates_task_category(self) -> None:
        legacy_path = self.db_path.with_name("legacy.db")
        conn = sqlite3.connect(legacy_path)
        try:
            conn.execute(
                """
                CREATE TABLE tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    owner TEXT NOT NULL DEFAULT 'Nieprzypisane',
                    status TEXT NOT NULL DEFAULT 'Nowe',
                    priority TEXT NOT NULL DEFAULT 'Średni',
                    deadline TEXT NOT NULL DEFAULT ''
                )
                """
            )
            conn.execute("INSERT INTO tasks (title) VALUES ('Stare zadanie')")
            conn.commit()
        finally:
            conn.close()

        db.init_db(legacy_path)
        migrated_task = db.get_tasks(legacy_path)[0]
        self.assertEqual(migrated_task["title"], "Stare zadanie")
        self.assertEqual(migrated_task["category"], "Ogólne")

    def test_deadline_labels_and_overdue_filter(self) -> None:
        today = date.today()
        in_3_days = (today + timedelta(days=3)).isoformat()
        three_days_ago = (today - timedelta(days=3)).isoformat()
        today_iso = today.isoformat()

        self.client.post(
            "/add-task",
            data={
                "title": "Zadanie za 3 dni",
                "owner": "Ania",
                "priority": "Średni",
                "deadline": in_3_days,
            },
        )
        self.client.post(
            "/add-task",
            data={
                "title": "Zadanie na dziś",
                "owner": "Ania",
                "priority": "Wysoki",
                "deadline": today_iso,
            },
        )
        self.client.post(
            "/add-task",
            data={
                "title": "Zadanie po terminie",
                "owner": "Marek",
                "priority": "Wysoki",
                "deadline": three_days_ago,
            },
        )

        all_html = self.client.get("/?tab=tasks").get_data(as_text=True)
        self.assertIn("termin za 3 dni", all_html)
        self.assertIn("dziś upływa termin", all_html)
        self.assertIn("3 dni po terminie", all_html)

        overdue_html = self.client.get("/?tab=tasks&overdue=1").get_data(as_text=True)
        self.assertIn("Zadanie po terminie", overdue_html)
        self.assertNotIn("Zadanie za 3 dni", overdue_html)

    def test_admin_auth_and_protected_routes(self) -> None:
        blocked_backup = self.client.get("/admin/backup", follow_redirects=True)
        self.assertIn("Zaloguj się do panelu admina", blocked_backup.get_data(as_text=True))

        blocked_clear = self.client.post("/admin/clear-completed", follow_redirects=True)
        self.assertIn("Zaloguj się do panelu admina", blocked_clear.get_data(as_text=True))

        bad_login = self.client.post(
            "/admin/login",
            data={"password": "zle-haslo"},
            follow_redirects=True,
        )
        self.assertIn("Nieprawidłowe hasło administratora", bad_login.get_data(as_text=True))

        good_login = self.client.post(
            "/admin/login",
            data={"password": "tajne-haslo-test"},
            follow_redirects=True,
        )
        self.assertIn("Zalogowano do panelu admina", good_login.get_data(as_text=True))
        self.assertIn("Obciążenie zespołu", good_login.get_data(as_text=True))
        self.assertIn("Brak ukończonych zadań do wyczyszczenia.", good_login.get_data(as_text=True))
        self.assertNotIn('action="/admin/clear-completed"', good_login.get_data(as_text=True))

        backup_res = self.client.get("/admin/backup")
        self.assertEqual(backup_res.status_code, 200)
        self.assertIn("application/json", backup_res.content_type)

        logout_res = self.client.post("/admin/logout", follow_redirects=True)
        self.assertIn("Wylogowano z panelu admina", logout_res.get_data(as_text=True))
        self.assertIn("Logowanie do panelu admina", logout_res.get_data(as_text=True))

    def test_admin_previews_and_clears_only_completed_tasks(self) -> None:
        db.add_task(
            "Ukończone zadanie do usunięcia",
            "Marek",
            "Średni",
            "2026-12-30",
            category="IT / Admin",
            db_path=self.db_path,
        )
        completed = next(
            task for task in db.get_tasks(self.db_path)
            if task["title"] == "Ukończone zadanie do usunięcia"
        )
        db.update_task(
            completed["id"],
            completed["title"],
            completed["owner"],
            "Gotowe",
            completed["priority"],
            completed["deadline"],
            category=completed["category"],
            db_path=self.db_path,
        )

        admin_page = self.client.post(
            "/admin/login",
            data={"password": "tajne-haslo-test"},
            follow_redirects=True,
        ).get_data(as_text=True)
        self.assertIn("Liczba ukończonych zadań do usunięcia:", admin_page)
        self.assertIn("Ukończone zadanie do usunięcia", admin_page)
        self.assertIn("IT / Admin", admin_page)
        self.assertIn("Marek", admin_page)
        self.assertIn("2026-12-30", admin_page)
        self.assertIn("Liczba zadań: 1.", admin_page)

        cleared_page = self.client.post(
            "/admin/clear-completed",
            follow_redirects=True,
        ).get_data(as_text=True)
        self.assertIn("Wyczyszczono ukończone zadania (1).", cleared_page)
        remaining_tasks = db.get_tasks(self.db_path)
        self.assertFalse(any(task["status"] == "Gotowe" for task in remaining_tasks))
        self.assertTrue(any(task["status"] == "W toku" for task in remaining_tasks))
        self.assertTrue(any(task["status"] == "Nowe" for task in remaining_tasks))

    def test_employee_lifecycle_and_open_task_guard(self) -> None:
        res_block = self.client.post("/delete-employee/1", follow_redirects=True)
        self.assertIn("ma jeszcze otwarte zadania", res_block.get_data(as_text=True))

        self.client.post(
            "/add-employee",
            data={"name": "Kasia", "role": "Marketing"},
            follow_redirects=True,
        )
        html = self.client.get("/?tab=employees").get_data(as_text=True)
        self.assertIn("Kasia", html)

        self.client.post("/delete-employee/3", follow_redirects=True)
        html_after = self.client.get("/?tab=employees").get_data(as_text=True)
        self.assertNotIn("Kasia", html_after)

    def test_csv_export_and_404(self) -> None:
        csv_res = self.client.get("/export-tasks")
        self.assertEqual(csv_res.status_code, 200)
        self.assertIn("text/csv", csv_res.content_type)
        self.assertIn("Zadanie", csv_res.get_data(as_text=True))

        err_res = self.client.get("/nieistniejaca-sciezka")
        self.assertEqual(err_res.status_code, 404)
        self.assertIn("404", err_res.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()