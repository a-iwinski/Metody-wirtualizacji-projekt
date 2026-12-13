# AI: plik przygotowany z pomocą Claude (Anthropic) – BONUS 1: cache w Redisie
#
# Jak to działa:
#   1. GET listy urządzeń / kategorii / lokalizacji najpierw pyta Redisa o gotową odpowiedź.
#   2. Jest (HIT)  → zwracamy ją od razu, baza w ogóle nie jest pytana.
#      Brak (MISS) → pytamy bazę, wynik zapisujemy w Redisie na CACHE_TTL sekund.
#   3. Każdy POST/PUT/DELETE kasuje wszystkie klucze "devices:*" – następny GET pobierze świeże dane.
#   4. Gdy Redis nie działa (BYPASS) – aplikacja działa dalej, tylko bez cache.
# Wynik widać w nagłówku odpowiedzi X-Cache: HIT / MISS / BYPASS.
import json
import os

import redis

CACHE_TTL = int(os.environ.get("CACHE_TTL", "60"))

_client = redis.Redis.from_url(
    os.environ.get("REDIS_URL", "redis://redis:6379/0"),
    socket_timeout=0.5,
    socket_connect_timeout=0.5,
    decode_responses=True,
)


def get(key: str):
    """Zwraca (dane, status): status to HIT, MISS albo BYPASS (Redis niedostępny)."""
    try:
        raw = _client.get(key)
    except redis.RedisError:
        return None, "BYPASS"
    if raw is None:
        return None, "MISS"
    return json.loads(raw), "HIT"


def put(key: str, data, ttl: int = CACHE_TTL):
    """Zapis odpowiedzi w Redisie z czasem wygaśnięcia (TTL)."""
    try:
        _client.setex(key, ttl, json.dumps(data))
    except redis.RedisError:
        pass


def invalidate(prefix: str):
    """Usunięcie wszystkich kluczy zaczynających się od prefiksu, np. 'devices:'."""
    try:
        for key in _client.scan_iter(f"{prefix}*"):
            _client.delete(key)
    except redis.RedisError:
        pass


def ping() -> bool:
    try:
        return bool(_client.ping())
    except redis.RedisError:
        return False
