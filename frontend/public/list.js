// AI: plik przygotowany z pomocą Claude (Anthropic) – logika widoku listy
// Frontend łączy się wyłącznie z backendem (przez /api, proxy w nginx).

const showDeleted = document.getElementById("show-deleted");
const filters = document.getElementById("filters");

// aktualne sortowanie – zmieniane kliknięciem w nagłówek kolumny
let sort = "id";
let order = "asc";

async function loadHealth() {
  const el = document.getElementById("status");
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.status);
    el.textContent = `Backend: ${data.status}, baza: ${data.db}`;
    el.className = "ok";
  } catch (e) {
    el.textContent = `Błąd: ${e.message}`;
    el.className = "err";
  }
}

// listy kategorii i lokalizacji w filtrach – z API
async function loadFilterOptions() {
  for (const [name, url] of [["category_id", "/api/categories"], ["location_id", "/api/locations"]]) {
    const items = await (await fetch(url)).json();
    for (const it of items) filters.elements[name].add(new Option(it.name, it.id));
  }
}

// parametry zapytania z filtrów i sortowania, np. ?q=dell&status=w_uzyciu&sort=name&order=desc
function buildQuery() {
  const params = new URLSearchParams();
  for (const [key, value] of new FormData(filters)) {
    if (value.trim()) params.set(key, value.trim());
  }
  params.set("sort", sort);
  params.set("order", order);
  params.set("include_deleted", showDeleted.checked);
  return params.toString();
}

function link(href, text) {
  const a = document.createElement("a");
  a.href = href;
  a.textContent = text;
  return a;
}

function markSortedHeader() {
  for (const th of document.querySelectorAll("th[data-sort]")) {
    th.classList.toggle("sorted", th.dataset.sort === sort);
    th.classList.toggle("desc", th.dataset.sort === sort && order === "desc");
  }
}

async function loadDevices() {
  const tbody = document.getElementById("devices");
  markSortedHeader();
  try {
    const res = await fetch(`/api/devices?${buildQuery()}`);
    const devices = await res.json();
    tbody.innerHTML = "";
    if (!devices.length) {
      tbody.innerHTML = `<tr><td colspan="7">Brak urządzeń spełniających kryteria</td></tr>`;
      return;
    }
    for (const d of devices) {
      const deleted = d.deleted_at !== null;
      const tr = document.createElement("tr");
      if (deleted) tr.className = "deleted";
      const status = deleted ? "usunięte" : d.status;
      for (const v of [d.id, d.name, d.serial_number, d.category, d.location, status]) {
        const td = document.createElement("td");
        td.textContent = v ?? ""; // textContent – ochrona przed XSS
        tr.appendChild(td);
      }
      const actions = document.createElement("td");
      actions.className = "actions";
      if (!deleted) {
        actions.append(link(`device.html?id=${d.id}`, "Edytuj"));
        const del = document.createElement("button");
        del.textContent = "Usuń";
        del.onclick = () => deleteDevice(d.id);
        actions.append(del);
      }
      actions.append(link(`history.html?id=${d.id}`, "Historia"));
      tr.appendChild(actions);
      tbody.appendChild(tr);
    }
  } catch (e) {
    tbody.innerHTML = `<tr><td colspan="7">Nie udało się pobrać danych</td></tr>`;
  }
}

async function deleteDevice(id) {
  const res = await api(`/api/devices/${id}`, { method: "DELETE" });
  if (res.ok) loadDevices();
}

// klik w nagłówek: ta sama kolumna → odwróć kierunek, inna kolumna → sortuj rosnąco
for (const th of document.querySelectorAll("th[data-sort]")) {
  th.addEventListener("click", () => {
    if (sort === th.dataset.sort) order = order === "asc" ? "desc" : "asc";
    else { sort = th.dataset.sort; order = "asc"; }
    loadDevices();
  });
}

// wyszukiwanie z opóźnieniem 300 ms (nie wysyłamy zapytania po każdej literze)
let typingTimer;
filters.elements.q.addEventListener("input", () => {
  clearTimeout(typingTimer);
  typingTimer = setTimeout(loadDevices, 300);
});
filters.addEventListener("change", loadDevices);
filters.addEventListener("reset", () => setTimeout(loadDevices));
filters.addEventListener("submit", (e) => { e.preventDefault(); loadDevices(); });
showDeleted.addEventListener("change", loadDevices);

loadHealth();
loadFilterOptions();
loadDevices();
