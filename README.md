# Metody-wirtualizacji-projekt

Projekt zaliczeniowy z przedmiotu **Metody wirtualizacji** (Cyberbezpieczeństwo, I stopień, sem. 3, 2026/2027), Politechnika Poznańska.

## Temat

**Inwentaryzacja sprzętu IT** – aplikacja webowa do ewidencji urządzeń IT w organizacji (komputery, monitory, drukarki, sprzęt sieciowy) z przypisaniem do kategorii i lokalizacji oraz pełną historią zmian każdego rekordu.

## Zespół

| Imię i nazwisko |
|---|
| Wojciech Młynarczyk |
| Antoni Iwiński |

## Uruchomienie

Wymagany jest tylko Docker z Docker Compose. Z czystego klonu, bez żadnych ręcznych kroków:

```bash
git clone https://github.com/a-iwinski/Metody-wirtualizacji-projekt.git
cd Metody-wirtualizacji-projekt
docker compose up --build
```

- Aplikacja: http://localhost:8080
- API: http://localhost:8000 (dokumentacja Swagger: http://localhost:8000/docs)

Zatrzymanie: `docker compose down` (dane zostają). Reset bazy (ponowne wykonanie `db/init.sql`): `docker compose down -v`.

## Testy

Testy automatyczne API (pytest, 39 testów) uruchamia jedna komenda:

```bash
docker compose run --rm --build tests
```

Komenda sama buduje obrazy, uruchamia bazę i backend, czeka aż będą zdrowe (healthcheck) i odpala testy w osobnym kontenerze. Testy obejmują:

- każdy endpoint i każdy przypadek błędu (400, 404, 409),
- zmianę od klienta: wpisy historii przy dodaniu, zmianie i usunięciu (kto, kiedy, stara/nowa wartość), zachowanie historii po usunięciu, archiwum.

Lokalnie, przy działającym compose: `pip install -r tests/requirements.txt && pytest -v tests`.

## Architektura

```
                    frontend_net                         backend_net
[ przeglądarka ] → [ frontend (nginx) ] → [ backend (FastAPI) ] → [ db (PostgreSQL) ]
     :8080           statyczne pliki +        :8000                 brak portu
                     proxy /api/* → backend                         na zewnątrz
```

| Kontener | Obraz | Rola | Sieci | Port na hosta |
|---|---|---|---|---|
| `frontend` | własny Dockerfile (`nginx:alpine`) | strony HTML/JS/CSS, reverse proxy `/api/*` → backend | `frontend_net` | 8080 |
| `backend` | własny Dockerfile (`python:3.12-slim`) | REST API (FastAPI + uvicorn), walidacja, SQL | `frontend_net`, `backend_net` | 8000 |
| `db` | oficjalny `postgres:16-alpine` | baza danych, dane na wolumenie `db_data` | `backend_net` | brak |
| `tests` | własny Dockerfile (`python:3.12-slim`) | testy pytest (profil `test`, tylko na żądanie) | `frontend_net` | brak |

- **Frontend łączy się wyłącznie z backendem** – przeglądarka pyta nginx o `/api/*`, nginx przekazuje do backendu.
- **Jawnie zdefiniowane sieci** – `frontend_net` (frontend ↔ backend) i `backend_net` (backend ↔ baza). Frontend nie ma żadnej drogi do bazy.
- **Kolejność startu** – `db` (healthcheck `pg_isready`) → `backend` (healthcheck `GET /health`) → `frontend`; `depends_on: condition: service_healthy`.
- **Dane trwałe** – nazwany wolumen `db_data`; schemat i dane startowe z `db/init.sql` (wykonywany przy pierwszym starcie).

### Model danych

```
categories     (id, name UNIQUE)
locations      (id, name UNIQUE)
devices        (id, name, serial_number, category_id → categories, location_id → locations,
                status, created_at, deleted_at)
device_history (id, device_id → devices, action, changed_by, changed_at, changes JSONB)
```

Relacje 1:N: kategoria → urządzenia, lokalizacja → urządzenia, urządzenie → wpisy historii.

## Konfiguracja

Hasła i adresy są w zmiennych środowiskowych. `docker-compose.yml` ma wartości domyślne (`${ZMIENNA:-domyślna}`), więc plik `.env` nie jest wymagany. Aby je zmienić (np. hasło bazy): `cp .env.example .env` i edycja `.env` (plik jest w `.gitignore`).

| Zmienna | Domyślnie | Opis |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `inwentaryzacja`, `zmien_mnie`, `inwentaryzacja` | dane dostępowe do bazy |
| `DB_HOST`, `DB_PORT` | `db`, `5432` | adres bazy widziany z backendu |
| `BACKEND_URL` | `http://backend:8000` | adres backendu widziany z nginx |
| `BACKEND_PORT`, `FRONTEND_PORT` | `8000`, `8080` | porty wystawione na hosta |

## Zmiana od klienta: historia zmian

> „Klient chce wiedzieć kto i kiedy zmienił, dodał lub usunął każdy rekord”.

| Warstwa | Realizacja |
|---|---|
| Baza | tabela `device_history` powiązana kluczem obcym z `devices`: `action` (CREATE/UPDATE/DELETE), `changed_by` (kto), `changed_at` (kiedy), `changes` (stara i nowa wartość każdego zmienionego pola) |
| Backend | każdy `POST`, `PUT` i `DELETE` zapisuje wpis w historii w tej samej transakcji co zmiana; nowy endpoint `GET /api/devices/{id}/history` |
| Usuwanie | **miękkie** – `DELETE` ustawia `deleted_at` (archiwum) zamiast kasować wiersz, dzięki czemu historia usuniętego rekordu zostaje |
| Kto | nagłówek `X-User` (kodowanie URL, np. `Wojciech%20M%C5%82ynarczyk`); bez nagłówka – `anonim` |
| Frontend | pole „Użytkownik” w nagłówku strony, link „Historia” przy każdym urządzeniu, widok `history.html`, przełącznik „Pokaż usunięte” |

## API

Wszystkie odpowiedzi i ciała żądań w formacie JSON.

| Metoda | Ścieżka | Opis | Kody |
|---|---|---|---|
| GET | `/health` | stan backendu i bazy | 200, 503 |
| GET | `/api/devices` | lista aktywnych urządzeń; `?include_deleted=true` – także usunięte | 200 |
| GET | `/api/devices/{id}` | pojedyncze urządzenie | 200, 400, 404 |
| POST | `/api/devices` | dodanie urządzenia (+ wpis historii) | 201, 400, 409 |
| PUT | `/api/devices/{id}` | aktualizacja urządzenia (+ wpis historii) | 200, 400, 404, 409 |
| DELETE | `/api/devices/{id}` | miękkie usunięcie (+ wpis historii) | 204, 400, 404 |
| GET | `/api/devices/{id}/history` | historia zmian rekordu (także usuniętego) | 200, 400, 404 |
| GET | `/api/categories` | lista kategorii | 200 |
| GET | `/api/locations` | lista lokalizacji | 200 |

Nagłówek `X-User` (opcjonalny) przy `POST`, `PUT`, `DELETE` – kto wykonuje zmianę.

### Urządzenie – żądanie (POST / PUT)

```json
{
  "name": "Lenovo ThinkPad T14",
  "serial_number": "LT14-0001",
  "category_id": 1,
  "location_id": 2,
  "status": "w_magazynie"
}
```

| Pole | Typ | Wymagane | Reguły |
|---|---|---|---|
| `name` | string | tak | 1–150 znaków |
| `serial_number` | string | tak | 1–100 znaków, unikalny wśród aktywnych urządzeń |
| `category_id` | int | tak | > 0, musi istnieć |
| `location_id` | int | tak | > 0, musi istnieć |
| `status` | string | nie | `w_uzyciu` (domyślnie), `w_magazynie`, `w_naprawie`, `wycofany` |

### Urządzenie – odpowiedź

```json
{
  "id": 5,
  "name": "Lenovo ThinkPad T14",
  "serial_number": "LT14-0001",
  "status": "w_magazynie",
  "created_at": "2026-12-07T09:00:00",
  "deleted_at": null,
  "category_id": 1,
  "category": "Laptop",
  "location_id": 2,
  "location": "Pokój 102"
}
```

### Historia – odpowiedź (`GET /api/devices/5/history`)

```json
[
  {
    "id": 12, "device_id": 5, "action": "CREATE",
    "changed_by": "Wojciech Młynarczyk", "changed_at": "2026-12-07T09:00:00+00:00",
    "changes": {"name": {"old": null, "new": "Lenovo ThinkPad T14"}, "status": {"old": null, "new": "w_magazynie"}}
  },
  {
    "id": 13, "device_id": 5, "action": "UPDATE",
    "changed_by": "Antoni Iwiński", "changed_at": "2026-12-07T09:05:00+00:00",
    "changes": {"status": {"old": "w_magazynie", "new": "w_uzyciu"}}
  }
]
```

W `changes` zapisywane są tylko pola, które się zmieniły.

### Błędy

| Kod | Kiedy | Przykład |
|---|---|---|
| 400 | błędne dane wejściowe, zły JSON, id niebędące liczbą, nieistniejąca kategoria/lokalizacja | `{"detail": "Błędne dane wejściowe", "errors": [{"field": "name", "message": "..."}]}` |
| 404 | zasób nie istnieje (lub został usunięty) | `{"detail": "Urządzenie o id=99 nie istnieje"}` |
| 409 | duplikat numeru seryjnego | `{"detail": "Urządzenie o tym numerze seryjnym już istnieje"}` |
| 503 | brak połączenia z bazą (`/health`) | `{"detail": "Brak połączenia z bazą"}` |

### Przykłady (curl)

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/devices
curl http://localhost:8000/api/devices/1
curl -X POST http://localhost:8000/api/devices -H "Content-Type: application/json" -H "X-User: jan" \
     -d '{"name":"Lenovo ThinkPad T14","serial_number":"LT14-0001","category_id":1,"location_id":2}'
curl -X PUT http://localhost:8000/api/devices/1 -H "Content-Type: application/json" -H "X-User: jan" \
     -d '{"name":"Dell Latitude 5440","serial_number":"DL5440-001","category_id":1,"location_id":3,"status":"w_naprawie"}'
curl -X DELETE http://localhost:8000/api/devices/1 -H "X-User: jan"
curl http://localhost:8000/api/devices/1/history
```

## Frontend

| Widok | Pliki | Funkcja |
|---|---|---|
| Lista urządzeń | `index.html` + `list.js` | tabela urządzeń, usuwanie, przejście do edycji i historii, przełącznik archiwum |
| Urządzenie | `device.html` + `device.js` | formularz dodawania (`device.html`) i edycji (`device.html?id=1`) |
| Historia | `history.html` + `history.js` | kto, kiedy i co zmienił w rekordzie (`history.html?id=1`) |
| — | `common.js` | pole „Użytkownik” i wysyłanie nagłówka `X-User` |

## Struktura repozytorium

```
.
├── backend/            # FastAPI: Dockerfile, main.py, requirements.txt
├── frontend/           # nginx: Dockerfile, default.conf.template, public/ (HTML, JS, CSS)
├── db/init.sql         # schemat (z tabelą historii) + dane startowe
├── tests/              # pytest: Dockerfile, test_api.py, requirements.txt
├── docker-compose.yml  # 4 serwisy, 2 sieci, wolumen, healthchecki
├── .env.example        # opcjonalne nadpisanie konfiguracji
└── README.md
```

## Kamienie milowe

- [x] KM1 – działający szkielet (3 kontenery, frontend pobiera JSON z backendu, backend łączy się z bazą)
- [x] KM2 – endpointy backendu (CRUD, walidacja 400, 404, `/health`, healthcheck w compose)
- [x] KM3 – relacje w bazie danych i widoki frontendu
- [x] Zmiana od klienta – historia zmian (baza, backend, frontend) + miękkie usuwanie
- [x] Stan końcowy – testy pytest, jawne sieci, start z czystego klonu, README
- [ ] Moduły bonusowe

## Użycie AI

Zgodnie z polityką przedmiotu oznaczamy wszystkie fragmenty wygenerowane lub wspomagane przez AI (także w nagłówkach plików i opisach commitów – dopisek „(z AI)”).

| Element | Narzędzie | Zakres / cel |
|---|---|---|
| README.md | Claude (Anthropic) | struktura i treść dokumentacji, dokumentacja API |
| Szkielet KM1: `docker-compose.yml`, `backend/`, `frontend/`, `db/init.sql` | Claude (Anthropic) | szkielet trzech kontenerów i połączenia frontend → backend → baza |
| KM2: `backend/main.py` (CRUD, walidacja, obsługa błędów), healthcheck backendu w compose | Claude (Anthropic) | implementacja endpointów zgodnie z wymaganiami KM2 |
| Frontend: `index.html`, `device.html`, `list.js`, `device.js`, `style.css` | Claude (Anthropic) | widoki listy i formularza dodawania/edycji |
| Zmiana od klienta: `device_history` i miękkie usuwanie w `db/init.sql`, historia w `backend/main.py`, `history.html`, `history.js`, `common.js` | Claude (Anthropic) | implementacja historii zmian w bazie, backendzie i frontendzie |
| `docker-compose.yml`: sieci, wartości domyślne zmiennych, serwis `tests` | Claude (Anthropic) | wymagania stanu końcowego (jawna sieć, start z czystego klonu) |
| `tests/` (pytest) | Claude (Anthropic) | testy automatyczne wszystkich endpointów, błędów i historii |

Wszystkie fragmenty wspomagane przez AI zostały przeczytane i zrozumiane przez członków zespołu.
