# AI: plik przygotowany z pomocą Claude (Anthropic) – BONUS 3: metryki dla Prometheusa
#
# Jak to działa:
#   1. Backend liczy metryki w pamięci (liczniki, histogramy) przy każdym zapytaniu.
#   2. Endpoint GET /metrics wystawia je w formacie tekstowym Prometheusa.
#   3. Kontener prometheus co 5 s pobiera /metrics ("scrape") i zapisuje historię wartości.
#   4. Grafana rysuje z tego wykresy (dashboard w monitoring/grafana/dashboards/).
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

# Counter – wartość tylko rośnie (Prometheus liczy z niej tempo: rate())
REQUESTS = Counter("http_requests_total", "Liczba zapytań HTTP", ["method", "path", "status"])
CACHE = Counter("cache_requests_total", "Odpowiedzi cache (BONUS 1)", ["result"])
CHANGES = Counter("device_changes_total", "Zmiany w ewidencji (wpisy historii)", ["action"])

# Histogram – rozkład czasu odpowiedzi w przedziałach (do liczenia np. 95. percentyla)
LATENCY = Histogram(
    "http_request_duration_seconds", "Czas obsługi zapytania HTTP", ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)

# Gauge – wartość może rosnąć i maleć (aktualizowana przy każdym pobraniu /metrics)
DEVICES = Gauge("devices_active", "Liczba aktywnych (nieusuniętych) urządzeń")


def render():
    """Treść odpowiedzi /metrics i jej typ."""
    return generate_latest(), CONTENT_TYPE_LATEST
