# AI: plik przygotowany z pomocą Claude (Anthropic) – testy automatyczne API (pytest)
#
# Uruchomienie (jedna komenda, z katalogu projektu):
#     docker compose run --rm tests
# albo lokalnie przy działającym compose:
#     pip install -r tests/requirements.txt && pytest -v tests
import os
import uuid
from urllib.parse import quote

import pytest
import requests

API = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
MISSING_ID = 999999


def url(path):
    return API + path


def unique_serial():
    return "TEST-" + uuid.uuid4().hex[:12]


def device_body(**overrides):
    body = {"name": "Laptop testowy", "serial_number": unique_serial(),
            "category_id": 1, "location_id": 1, "status": "w_magazynie"}
    body.update(overrides)
    return body


def user_header(name):
    return {"X-User": quote(name)}


@pytest.fixture
def device():
    """Tworzy urządzenie testowe i sprząta po teście."""
    res = requests.post(url("/api/devices"), json=device_body(), headers=user_header("pytest"))
    assert res.status_code == 201, res.text
    created = res.json()
    yield created
    requests.delete(url(f"/api/devices/{created['id']}"), headers=user_header("pytest"))


def history(device_id):
    res = requests.get(url(f"/api/devices/{device_id}/history"))
    assert res.status_code == 200, res.text
    return res.json()


# ---------------- /health ----------------

def test_health_ok():
    res = requests.get(url("/health"))
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok" and body["db"] == "ok"


# ---------------- GET /api/devices (lista) ----------------

def test_list_devices_returns_json_list():
    res = requests.get(url("/api/devices"))
    assert res.status_code == 200
    data = res.json()
    assert isinstance(data, list) and len(data) >= 4  # dane startowe z init.sql
    assert {"id", "name", "serial_number", "category", "location", "status"} <= data[0].keys()


def test_list_shows_related_names(device):
    listed = {d["id"]: d for d in requests.get(url("/api/devices")).json()}
    assert listed[device["id"]]["category"] == "Laptop"     # relacja devices → categories
    assert listed[device["id"]]["location"] == "Pokój 101"  # relacja devices → locations


# ---------------- GET /api/devices/{id} ----------------

def test_get_device_ok(device):
    res = requests.get(url(f"/api/devices/{device['id']}"))
    assert res.status_code == 200
    assert res.json()["serial_number"] == device["serial_number"]


def test_get_device_not_found_404():
    assert requests.get(url(f"/api/devices/{MISSING_ID}")).status_code == 404


def test_get_device_invalid_id_400():
    assert requests.get(url("/api/devices/abc")).status_code == 400


# ---------------- POST /api/devices ----------------

def test_create_device_201():
    body = device_body()
    res = requests.post(url("/api/devices"), json=body)
    assert res.status_code == 201
    created = res.json()
    assert created["id"] > 0
    assert created["name"] == body["name"] and created["status"] == "w_magazynie"
    requests.delete(url(f"/api/devices/{created['id']}"))


@pytest.mark.parametrize("body", [
    {"name": "Bez reszty pól"},                                   # brak wymaganych pól
    device_body(name=""),                                         # pusta nazwa
    device_body(serial_number=""),                                # pusty numer seryjny
    device_body(name="x" * 151),                                  # za długa nazwa
    device_body(status="zgubiony"),                               # niedozwolony status
    device_body(category_id="abc"),                               # zły typ
    device_body(category_id=0),                                   # id musi być > 0
], ids=["brak_pol", "pusta_nazwa", "pusty_serial", "za_dluga_nazwa", "zly_status", "zly_typ", "id_zero"])
def test_create_invalid_data_400(body):
    res = requests.post(url("/api/devices"), json=body)
    assert res.status_code == 400
    assert res.json()["detail"] == "Błędne dane wejściowe"


def test_create_malformed_json_400():
    res = requests.post(url("/api/devices"), data="{to nie jest json", headers={"Content-Type": "application/json"})
    assert res.status_code == 400


def test_create_unknown_category_400():
    assert requests.post(url("/api/devices"), json=device_body(category_id=MISSING_ID)).status_code == 400


def test_create_unknown_location_400():
    assert requests.post(url("/api/devices"), json=device_body(location_id=MISSING_ID)).status_code == 400


def test_create_duplicate_serial_409(device):
    res = requests.post(url("/api/devices"), json=device_body(serial_number=device["serial_number"]))
    assert res.status_code == 409


# ---------------- PUT /api/devices/{id} ----------------

def test_update_device_200(device):
    body = device_body(serial_number=device["serial_number"], name="Nowa nazwa", location_id=3, status="w_uzyciu")
    res = requests.put(url(f"/api/devices/{device['id']}"), json=body)
    assert res.status_code == 200
    updated = res.json()
    assert updated["name"] == "Nowa nazwa" and updated["location"] == "Serwerownia"


def test_update_not_found_404():
    assert requests.put(url(f"/api/devices/{MISSING_ID}"), json=device_body()).status_code == 404


def test_update_invalid_id_400():
    assert requests.put(url("/api/devices/abc"), json=device_body()).status_code == 400


def test_update_invalid_data_400(device):
    res = requests.put(url(f"/api/devices/{device['id']}"), json=device_body(name=""))
    assert res.status_code == 400


def test_update_unknown_category_400(device):
    res = requests.put(url(f"/api/devices/{device['id']}"),
                       json=device_body(serial_number=device["serial_number"], category_id=MISSING_ID))
    assert res.status_code == 400


def test_update_duplicate_serial_409(device):
    other = requests.post(url("/api/devices"), json=device_body()).json()
    res = requests.put(url(f"/api/devices/{device['id']}"), json=device_body(serial_number=other["serial_number"]))
    assert res.status_code == 409
    requests.delete(url(f"/api/devices/{other['id']}"))


# ---------------- DELETE /api/devices/{id} ----------------

def test_delete_device_204(device):
    assert requests.delete(url(f"/api/devices/{device['id']}")).status_code == 204
    assert requests.get(url(f"/api/devices/{device['id']}")).status_code == 404


def test_delete_not_found_404():
    assert requests.delete(url(f"/api/devices/{MISSING_ID}")).status_code == 404


def test_delete_twice_404(device):
    requests.delete(url(f"/api/devices/{device['id']}"))
    assert requests.delete(url(f"/api/devices/{device['id']}")).status_code == 404


def test_delete_invalid_id_400():
    assert requests.delete(url("/api/devices/abc")).status_code == 400


# ---------------- słowniki ----------------

def test_list_categories():
    res = requests.get(url("/api/categories"))
    assert res.status_code == 200
    assert "Laptop" in [c["name"] for c in res.json()]


def test_list_locations():
    res = requests.get(url("/api/locations"))
    assert res.status_code == 200
    assert "Serwerownia" in [l["name"] for l in res.json()]


# ---------------- ZMIANA OD KLIENTA: historia zmian ----------------

def test_history_create_entry_has_who_and_when():
    res = requests.post(url("/api/devices"), json=device_body(name="Historia"), headers=user_header("Wojciech Młynarczyk"))
    dev = res.json()
    entries = history(dev["id"])
    assert len(entries) == 1
    entry = entries[0]
    assert entry["action"] == "CREATE"
    assert entry["changed_by"] == "Wojciech Młynarczyk"   # kto (polskie znaki przechodzą)
    assert entry["changed_at"]                              # kiedy
    assert entry["changes"]["name"] == {"old": None, "new": "Historia"}
    requests.delete(url(f"/api/devices/{dev['id']}"))


def test_history_update_records_old_and_new_values(device):
    body = device_body(serial_number=device["serial_number"], name="Po zmianie", status="w_naprawie")
    requests.put(url(f"/api/devices/{device['id']}"), json=body, headers=user_header("antek"))
    last = history(device["id"])[-1]
    assert last["action"] == "UPDATE" and last["changed_by"] == "antek"
    assert last["changes"]["name"] == {"old": "Laptop testowy", "new": "Po zmianie"}
    assert last["changes"]["status"] == {"old": "w_magazynie", "new": "w_naprawie"}
    assert "serial_number" not in last["changes"]   # zapisywane są tylko zmienione pola


def test_history_delete_entry_and_history_survives_delete(device):
    requests.delete(url(f"/api/devices/{device['id']}"), headers=user_header("antek"))
    entries = history(device["id"])                  # historia usuniętego rekordu nadal dostępna
    assert [e["action"] for e in entries] == ["CREATE", "DELETE"]
    assert entries[-1]["changed_by"] == "antek"


def test_deleted_device_in_archive(device):
    requests.delete(url(f"/api/devices/{device['id']}"))
    active = [d["id"] for d in requests.get(url("/api/devices")).json()]
    archive = {d["id"]: d for d in requests.get(url("/api/devices?include_deleted=true")).json()}
    assert device["id"] not in active
    assert archive[device["id"]]["deleted_at"] is not None


def test_history_default_user_is_anonim():
    dev = requests.post(url("/api/devices"), json=device_body()).json()   # bez nagłówka X-User
    assert history(dev["id"])[0]["changed_by"] == "anonim"
    requests.delete(url(f"/api/devices/{dev['id']}"))


def test_history_not_written_on_failed_update(device):
    before = len(history(device["id"]))
    requests.put(url(f"/api/devices/{device['id']}"), json=device_body(name=""))           # 400
    requests.put(url(f"/api/devices/{device['id']}"), json=device_body(category_id=MISSING_ID))  # 400
    assert len(history(device["id"])) == before


def test_history_not_found_404():
    assert requests.get(url(f"/api/devices/{MISSING_ID}/history")).status_code == 404


def test_history_invalid_id_400():
    assert requests.get(url("/api/devices/abc/history")).status_code == 400


def test_user_name_too_long_400():
    res = requests.post(url("/api/devices"), json=device_body(), headers=user_header("x" * 101))
    assert res.status_code == 400


# ---------------- filtrowanie i sortowanie listy ----------------

@pytest.fixture
def three_devices():
    """Trzy urządzenia z unikalnym znacznikiem w nazwie – do testów filtrów i sortowania."""
    tag = uuid.uuid4().hex[:8]
    specs = [("B-" + tag, 1, 1, "w_uzyciu"), ("A-" + tag, 2, 2, "w_naprawie"), ("C-" + tag, 1, 3, "w_magazynie")]
    created = [requests.post(url("/api/devices"), json=device_body(name=n, category_id=c, location_id=l, status=s)).json()
               for n, c, l, s in specs]
    yield tag, created
    for d in created:
        requests.delete(url(f"/api/devices/{d['id']}"))


def names(params):
    res = requests.get(url("/api/devices"), params=params)
    assert res.status_code == 200, res.text
    return [d["name"] for d in res.json()]


def test_filter_by_text(three_devices):
    tag, _ = three_devices
    assert sorted(names({"q": tag})) == ["A-" + tag, "B-" + tag, "C-" + tag]


def test_filter_by_serial_number(three_devices):
    _, created = three_devices
    assert names({"q": created[0]["serial_number"]}) == [created[0]["name"]]


def test_filter_by_category(three_devices):
    tag, _ = three_devices
    assert sorted(names({"q": tag, "category_id": 1})) == ["B-" + tag, "C-" + tag]


def test_filter_by_location(three_devices):
    tag, _ = three_devices
    assert names({"q": tag, "location_id": 3}) == ["C-" + tag]


def test_filter_by_status(three_devices):
    tag, _ = three_devices
    assert names({"q": tag, "status": "w_naprawie"}) == ["A-" + tag]


def test_sort_by_name_asc(three_devices):
    tag, _ = three_devices
    assert names({"q": tag, "sort": "name", "order": "asc"}) == ["A-" + tag, "B-" + tag, "C-" + tag]


def test_sort_by_name_desc(three_devices):
    tag, _ = three_devices
    assert names({"q": tag, "sort": "name", "order": "desc"}) == ["C-" + tag, "B-" + tag, "A-" + tag]


def test_default_sort_by_id_asc(three_devices):
    tag, created = three_devices
    assert names({"q": tag}) == [d["name"] for d in created]   # w kolejności dodania (id rosnąco)


@pytest.mark.parametrize("params", [{"sort": "password"}, {"order": "up"}, {"status": "zgubiony"},
                                    {"category_id": "abc"}, {"location_id": 0}],
                         ids=["zla_kolumna", "zly_kierunek", "zly_status", "zly_typ", "id_zero"])
def test_list_invalid_params_400(params):
    assert requests.get(url("/api/devices"), params=params).status_code == 400


def test_filter_sql_injection_is_harmless():
    res = requests.get(url("/api/devices"), params={"q": "'; DROP TABLE devices; --"})
    assert res.status_code == 200 and res.json() == []
    assert requests.get(url("/api/devices")).status_code == 200   # tabela nadal istnieje


# ---------------- BONUS 1: cache w Redisie ----------------

def cache_status(path, params=None):
    res = requests.get(url(path), params=params)
    assert res.status_code == 200
    return res.headers.get("X-Cache"), res.json()


def skip_without_redis():
    if requests.get(url("/health")).json().get("cache") != "ok":
        pytest.skip("Redis niedostępny – cache wyłączony (BYPASS)")


def test_cache_miss_then_hit():
    skip_without_redis()
    params = {"q": "cache-" + uuid.uuid4().hex[:8]}      # unikalne zapytanie → na pewno nie ma go w cache
    assert cache_status("/api/devices", params)[0] == "MISS"
    assert cache_status("/api/devices", params)[0] == "HIT"


def test_cache_invalidated_after_create_update_delete():
    skip_without_redis()
    tag = "inval-" + uuid.uuid4().hex[:8]
    params = {"q": tag}
    cache_status("/api/devices", params)
    assert cache_status("/api/devices", params) == ("HIT", [])

    dev = requests.post(url("/api/devices"), json=device_body(name=tag)).json()          # POST czyści cache
    status, data = cache_status("/api/devices", params)
    assert status == "MISS" and [d["id"] for d in data] == [dev["id"]]

    cache_status("/api/devices", params)
    requests.put(url(f"/api/devices/{dev['id']}"),                                        # PUT czyści cache
                 json=device_body(name=tag + "-zm", serial_number=dev["serial_number"]))
    status, data = cache_status("/api/devices", params)
    assert status == "MISS" and data[0]["name"] == tag + "-zm"

    cache_status("/api/devices", params)
    requests.delete(url(f"/api/devices/{dev['id']}"))                                     # DELETE czyści cache
    assert cache_status("/api/devices", params) == ("MISS", [])


def test_cache_dictionaries():
    skip_without_redis()
    cache_status("/api/categories")
    assert cache_status("/api/categories")[0] == "HIT"


# ---------------- BONUS 3: metryki Prometheusa ----------------

def test_metrics_endpoint_prometheus_format():
    requests.get(url("/api/devices"))
    res = requests.get(url("/metrics"))
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/plain")
    body = res.text
    for name in ["http_requests_total", "http_request_duration_seconds_bucket",
                 "cache_requests_total", "device_changes_total", "devices_active"]:
        assert name in body
    assert 'path="/api/devices"' in body           # etykieta = szablon trasy, nie konkretny adres


def test_metrics_count_requests_and_changes():
    def value(metric_line_start):
        for line in requests.get(url("/metrics")).text.splitlines():
            if line.startswith(metric_line_start):
                return float(line.split()[-1])
        return 0.0
    created_before = value('device_changes_total{action="CREATE"}')
    dev = requests.post(url("/api/devices"), json=device_body()).json()
    assert value('device_changes_total{action="CREATE"}') == created_before + 1
    requests.delete(url(f"/api/devices/{dev['id']}"))
