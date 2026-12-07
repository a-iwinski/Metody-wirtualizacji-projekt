// AI: plik przygotowany z pomocą Claude (Anthropic) – wspólne funkcje frontendu
// Zmiana od klienta: każda zmiana ma autora. Nazwa użytkownika jest wpisywana
// w nagłówku strony, pamiętana w przeglądarce (localStorage) i wysyłana do API
// w nagłówku X-User (zakodowana, żeby przeszły polskie znaki).

function getUser() {
  try { return localStorage.getItem("user") || ""; } catch { return ""; }
}

function setUser(value) {
  try { localStorage.setItem("user", value); } catch { /* brak localStorage – trudno */ }
}

// fetch z dołączonym nagłówkiem X-User – używany przy POST, PUT i DELETE
function api(url, options = {}) {
  const headers = { ...(options.headers || {}), "X-User": encodeURIComponent(getUser()) };
  return fetch(url, { ...options, headers });
}

(function initUserField() {
  const input = document.getElementById("user");
  if (!input) return;
  input.value = getUser();
  input.addEventListener("input", () => setUser(input.value.trim()));
})();
