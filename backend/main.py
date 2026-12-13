# AI: plik przygotowany z pomocą Claude (Anthropic) – API backendu (KM1, KM2, zmiana od klienta, bonusy)
import os
import time
from typing import Literal
from urllib.parse import unquote

import psycopg
from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

import cache    # BONUS 1: Redis
import metrics  # BONUS 3: Prometheus

app = FastAPI(title="Inwentaryzacja sprzętu IT")


@app.middleware("http")
async def measure_requests(request: Request, call_next):
    """BONUS 3: liczba i czas trwania każdego zapytania (etykieta path = szablon trasy, np. /api/devices/{device_id})."""
    start = time.perf_counter()
    response = await call_next(request)
    route = request.scope.get("route")
    path = route.path if route else "inne"
    if path != "/metrics":
        metrics.REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        metrics.LATENCY.labels(request.method, path).observe(time.perf_counter() - start)
    return response

# Dozwolone statusy urządzenia
Status = Literal["w_uzyciu", "w_magazynie", "w_naprawie", "wycofany"]

# Pola urządzenia, których zmiany zapisujemy w historii
TRACKED_FIELDS = ["name", "serial_number", "category_id", "location_id", "status"]


class DeviceIn(BaseModel):
    """Dane wejściowe dla POST i PUT – walidowane automatycznie przez Pydantic."""
    name: str = Field(min_length=1, max_length=150)
    serial_number: str = Field(min_length=1, max_length=100)
    category_id: int = Field(gt=0)
    location_id: int = Field(gt=0)
    status: Status = "w_uzyciu"


def get_conn():
    """Połączenie z bazą – wszystkie dane ze zmiennych środowiskowych."""
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        port=os.environ.get("DB_PORT", "5432"),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        dbname=os.environ["DB_NAME"],
        row_factory=dict_row,
    )


def current_user(x_user: str | None) -> str:
    """Kto wykonuje zmianę – z nagłówka X-User (kodowanie URL, żeby przeszły polskie znaki)."""
    user = unquote(x_user or "").strip()
    if len(user) > 100:
        raise HTTPException(400, "Nazwa użytkownika (X-User) może mieć maksymalnie 100 znaków")
    return user or "anonim"


# ---------- obsługa błędów ----------

@app.exception_handler(RequestValidationError)
def validation_error(request: Request, exc: RequestValidationError):
    """Błędne dane wejściowe → 400 (domyślnie FastAPI zwraca 422)."""
    errors = [
        {"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=400, content={"detail": "Błędne dane wejściowe", "errors": errors})


def db_error(e: psycopg.Error):
    """Zamiana błędów bazy na czytelne kody HTTP."""
    if isinstance(e, psycopg.errors.UniqueViolation):
        raise HTTPException(409, "Urządzenie o tym numerze seryjnym już istnieje")
    if isinstance(e, psycopg.errors.ForeignKeyViolation):
        raise HTTPException(400, "Podana kategoria lub lokalizacja nie istnieje")
    raise e


# ---------- cache (BONUS 1) ----------

def cached(key: str, load, ttl: int = cache.CACHE_TTL):
    """Odpowiedź z Redisa (HIT) albo z bazy (MISS) – status w nagłówku X-Cache."""
    data, status = cache.get(key)
    metrics.CACHE.labels(status.lower()).inc()
    if data is None:
        data = jsonable_encoder(load())
        if status == "MISS":
            cache.put(key, data, ttl)
    return JSONResponse(content=data, headers={"X-Cache": status})


# ---------- health ----------

@app.get("/health")
@app.get("/api/health")
def health():
    """Stan backendu i połączenia z bazą (używany przez healthcheck w compose)."""
    try:
        with get_conn() as conn:
            conn.execute("SELECT 1")
    except Exception:
        raise HTTPException(503, "Brak połączenia z bazą")
    # cache nie jest krytyczny – bez Redisa aplikacja działa, tylko wolniej
    return {"status": "ok", "db": "ok", "cache": "ok" if cache.ping() else "niedostępny"}


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    """BONUS 3: metryki w formacie Prometheusa (pobierane przez kontener prometheus)."""
    try:
        with get_conn() as conn:
            n = conn.execute("SELECT count(*) AS n FROM devices WHERE deleted_at IS NULL").fetchone()["n"]
        metrics.DEVICES.set(n)
    except Exception:
        pass  # brak bazy nie może blokować metryk
    body, content_type = metrics.render()
    return Response(content=body, media_type=content_type)


# ---------- słowniki ----------

@app.get("/api/categories")
def list_categories():
    """Lista kategorii (do formularza)."""
    def load():
        with get_conn() as conn:
            return conn.execute("SELECT id, name FROM categories ORDER BY name").fetchall()
    return cached("dict:categories", load, ttl=300)


@app.get("/api/locations")
def list_locations():
    """Lista lokalizacji (do formularza)."""
    def load():
        with get_conn() as conn:
            return conn.execute("SELECT id, name FROM locations ORDER BY name").fetchall()
    return cached("dict:locations", load, ttl=300)


# ---------- historia (zmiana od klienta) ----------

def add_history(conn, device_id: int, action: str, user: str, old: dict | None, new: dict | None):
    """Zapis wpisu historii: tylko pola, które się zmieniły, w formacie {"pole": {"old": .., "new": ..}}."""
    changes = {}
    for f in TRACKED_FIELDS:
        o = old.get(f) if old else None
        n = new.get(f) if new else None
        if o != n:
            changes[f] = {"old": o, "new": n}
    conn.execute(
        "INSERT INTO device_history (device_id, action, changed_by, changes) VALUES (%s, %s, %s, %s)",
        (device_id, action, user, Jsonb(changes)),
    )
    metrics.CHANGES.labels(action).inc()


# ---------- urządzenia (CRUD) ----------

DEVICE_SELECT = """
    SELECT d.id, d.name, d.serial_number, d.status, d.created_at, d.deleted_at,
           d.category_id, c.name AS category,
           d.location_id, l.name AS location
    FROM devices d
    LEFT JOIN categories c ON c.id = d.category_id
    LEFT JOIN locations  l ON l.id = d.location_id
"""


def fetch_device(conn, device_id: int, include_deleted: bool = False):
    """Pojedyncze urządzenie; 404 jeśli nie istnieje (lub jest usunięte)."""
    sql = DEVICE_SELECT + " WHERE d.id = %s" + ("" if include_deleted else " AND d.deleted_at IS NULL")
    device = conn.execute(sql, (device_id,)).fetchone()
    if device is None:
        raise HTTPException(404, f"Urządzenie o id={device_id} nie istnieje")
    return device


# Biała lista kolumn sortowania: nazwy kolumny nie da się przekazać jako parametru %s,
# więc do SQL trafia wyłącznie wartość z tego słownika (ochrona przed SQL injection).
SORT_COLUMNS = {
    "id": "d.id",
    "name": "d.name",
    "serial_number": "d.serial_number",
    "category": "c.name",
    "location": "l.name",
    "status": "d.status",
    "created_at": "d.created_at",
}
SortField = Literal["id", "name", "serial_number", "category", "location", "status", "created_at"]


@app.get("/api/devices")
def list_devices(
    request: Request,
    q: str | None = Query(default=None, max_length=100),          # szukaj w nazwie i nr seryjnym
    category_id: int | None = Query(default=None, gt=0),
    location_id: int | None = Query(default=None, gt=0),
    status: Status | None = None,
    sort: SortField = "id",                                       # po której kolumnie sortować
    order: Literal["asc", "desc"] = "asc",                        # rosnąco / malejąco
    include_deleted: bool = False,                                # także usunięte (archiwum)
):
    """Lista urządzeń z filtrowaniem i sortowaniem, np. ?q=dell&status=w_uzyciu&sort=name&order=desc"""
    where, params = [], []
    if not include_deleted:
        where.append("d.deleted_at IS NULL")
    if q:
        where.append("(d.name ILIKE %s OR d.serial_number ILIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    if category_id:
        where.append("d.category_id = %s")
        params.append(category_id)
    if location_id:
        where.append("d.location_id = %s")
        params.append(location_id)
    if status:
        where.append("d.status = %s")
        params.append(status)

    sql = DEVICE_SELECT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {SORT_COLUMNS[sort]} {order.upper()}, d.id {order.upper()}"

    def load():
        with get_conn() as conn:
            return conn.execute(sql, params).fetchall()

    # klucz cache = posortowane parametry zapytania, np. devices:list:order=desc&q=dell&sort=name
    key = "devices:list:" + "&".join(f"{k}={v}" for k, v in sorted(request.query_params.items()))
    return cached(key, load)


@app.get("/api/devices/{device_id}")
def get_device(device_id: int):
    """Pojedyncze urządzenie; 404 jeśli nie istnieje lub zostało usunięte."""
    with get_conn() as conn:
        return fetch_device(conn, device_id)


@app.post("/api/devices", status_code=201)
def create_device(data: DeviceIn, x_user: str | None = Header(default=None, max_length=300)):
    """Dodanie urządzenia + wpis CREATE w historii; 400 przy błędnych danych, 409 przy duplikacie."""
    user = current_user(x_user)
    try:
        with get_conn() as conn:
            new_id = conn.execute(
                """INSERT INTO devices (name, serial_number, category_id, location_id, status)
                   VALUES (%s, %s, %s, %s, %s) RETURNING id""",
                (data.name, data.serial_number, data.category_id, data.location_id, data.status),
            ).fetchone()["id"]
            add_history(conn, new_id, "CREATE", user, None, data.model_dump())
            created = fetch_device(conn, new_id)
    except psycopg.Error as e:
        db_error(e)
    cache.invalidate("devices:")  # po zatwierdzeniu transakcji – lista w cache jest już nieaktualna
    return created


@app.put("/api/devices/{device_id}")
def update_device(device_id: int, data: DeviceIn, x_user: str | None = Header(default=None, max_length=300)):
    """Pełna aktualizacja urządzenia + wpis UPDATE w historii; 404 jeśli nie istnieje."""
    user = current_user(x_user)
    try:
        with get_conn() as conn:
            old = fetch_device(conn, device_id)  # 404, jeśli brak
            conn.execute(
                """UPDATE devices
                   SET name = %s, serial_number = %s, category_id = %s, location_id = %s, status = %s
                   WHERE id = %s""",
                (data.name, data.serial_number, data.category_id, data.location_id, data.status, device_id),
            )
            add_history(conn, device_id, "UPDATE", user, old, data.model_dump())
            updated = fetch_device(conn, device_id)
    except psycopg.Error as e:
        db_error(e)
    cache.invalidate("devices:")
    return updated


@app.delete("/api/devices/{device_id}", status_code=204)
def delete_device(device_id: int, x_user: str | None = Header(default=None, max_length=300)):
    """Miękkie usunięcie (przeniesienie do archiwum) + wpis DELETE w historii; 404 jeśli nie istnieje."""
    user = current_user(x_user)
    with get_conn() as conn:
        old = fetch_device(conn, device_id)  # 404, jeśli brak lub już usunięte
        conn.execute("UPDATE devices SET deleted_at = NOW() WHERE id = %s", (device_id,))
        add_history(conn, device_id, "DELETE", user, old, None)
    cache.invalidate("devices:")
    return Response(status_code=204)


@app.get("/api/devices/{device_id}/history")
def device_history(device_id: int):
    """Historia zmian urządzenia (także usuniętego): kto, kiedy, co zmienił; 404 jeśli nie istniało."""
    with get_conn() as conn:
        fetch_device(conn, device_id, include_deleted=True)  # 404, jeśli nigdy nie istniało
        return conn.execute(
            """SELECT id, device_id, action, changed_by, changed_at, changes
               FROM device_history WHERE device_id = %s ORDER BY changed_at, id""",
            (device_id,),
        ).fetchall()
