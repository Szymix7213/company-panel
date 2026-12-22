# FirmaPanel — Panel zarządzania zadaniami i zespołem

Modularny panel webowy zbudowany w **Flask** z trwałą bazą **SQLite**, obsługą wielu motywów kolorystycznych, kategoriami zadań, śledzeniem terminów oraz chronionym panelem administratora.

## Główne funkcje

* **Zarządzanie zadaniami (CRUD):** dodawanie, edycja, usuwanie, szybka zmiana statusu (`Nowe` -> `W toku` -> `Gotowe`), filtrowanie, wyszukiwanie oraz sortowanie (po terminie, priorytecie lub ID).
* **Kategorie zadań:** obsługa kategorii (`Ogólne`, `Projekty`, `Klienci`, `Faktury`, `Spotkania`, `IT / Admin`) z filtrowaniem, odznakami w tabeli oraz szybkimi skrótami w panelu bocznym.
* **Inteligentne terminy i filtr zaległości:** czytelne etykiety czasu (`termin za X dni/dzień`, `dziś upływa termin`, `X dni/dzień po terminie`) oraz szybki filtr zadań po terminie.
* **Zarządzanie zespołem:** dodawanie i usuwanie pracowników (z blokadą usunięcia osoby posiadającej otwarte zadania) oraz podgląd obciążenia.
* **Panel administratora:** logowanie hasłem weryfikowanym hashem (`werkzeug.security`), eksport backupu do JSON, eksport zadań do CSV oraz podgląd ukończonych zadań przed czyszczeniem.
* **Motywy kolorystyczne:** przełącznik motywów (`dark`, `nord`, `emerald`, `light`) zapisywany w `localStorage`.

## Struktura projektu

```text
.
├── app.py              # Fabryka aplikacji Flask i konfiguracja
├── database.py         # Obsługa SQLite, migracje, zapytania i logika terminów/filtrów
├── routes.py           # Blueprint z trasami aplikacji, eksportami i autoryzacją admina
├── templates/
│   └── index.html      # Szablon widoku (Pulpit, Zadania, Pracownicy, Admin)
├── static/
│   └── style.css       # Zmienne CSS motywów i style interfejsu
├── tests/
│   └── test_app.py     # Testy jednostkowe i integracyjne (unittest)
├── .gitignore
└── README.md
```

## Uruchomienie lokalne

1. **Utwórz i aktywuj środowisko wirtualne:**

   ```bash
   python -m venv .venv
   # Windows (PowerShell):
   .venv\Scripts\Activate.ps1
   # Linux / macOS:
   source .venv/bin/activate
   ```

2. **Zainstaluj zależności:**

   ```bash
   pip install flask 
   ```

3. **Uruchom aplikację:**

   ```bash
   python app.py
   ```

   Aplikacja uruchomi się lokalnie w przeglądarce (domyślnie na `http://127.0.0.1:5000`).

## Uruchomienie testów

```bash
python -m unittest discover -s tests
```

## Eksport danych

* **CSV:** dostępny bezpośrednio w zakładce **Zadania** (`Eksportuj CSV`) z uwzględnieniem aktywnych filtrów i sortowania.
* **JSON (backup):** dostępny w zakładce **Admin** po zalogowaniu (`Pobierz backup JSON`).