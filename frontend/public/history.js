// AI: plik przygotowany z pomocą Claude (Anthropic) – logika widoku historii zmian
// history.html?id=3 → kto i kiedy dodał, zmienił lub usunął urządzenie 3

const id = new URLSearchParams(location.search).get("id");
const msg = document.getElementById("msg");

const FIELD_LABELS = {
  name: "Nazwa", serial_number: "Nr seryjny", category_id: "Kategoria",
  location_id: "Lokalizacja", status: "Status",
};
const ACTION_LABELS = { CREATE: "dodanie", UPDATE: "zmiana", DELETE: "usunięcie" };

function showError(text) {
  msg.textContent = text;
  msg.className = "err";
}

async function getJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error((await res.json()).detail || res.status);
  return res.json();
}

async function init() {
  if (!id) return showError("Brak id urządzenia w adresie (history.html?id=…)");

  // słowniki – żeby zamiast category_id=2 pokazać „Monitor”
  const [categories, locations, devices] = await Promise.all([
    getJson("/api/categories"), getJson("/api/locations"), getJson("/api/devices?include_deleted=true"),
  ]);
  const names = {
    category_id: Object.fromEntries(categories.map((c) => [c.id, c.name])),
    location_id: Object.fromEntries(locations.map((l) => [l.id, l.name])),
  };
  const fmt = (field, value) => (value === null || value === undefined ? "—" : names[field]?.[value] ?? String(value));

  const device = devices.find((d) => String(d.id) === id);
  document.getElementById("title").textContent =
    `Historia zmian: ${device ? device.name : "#" + id}${device?.deleted_at ? " (usunięte)" : ""}`;

  let entries;
  try {
    entries = await getJson(`/api/devices/${id}/history`);
  } catch (e) {
    return showError(e.message);
  }

  const tbody = document.getElementById("history");
  for (const h of entries) {
    const tr = document.createElement("tr");
    const cells = [
      new Date(h.changed_at).toLocaleString("pl-PL"),
      h.changed_by,
      ACTION_LABELS[h.action] || h.action,
    ];
    for (const v of cells) {
      const td = document.createElement("td");
      td.textContent = v;
      tr.appendChild(td);
    }
    const changes = document.createElement("td");
    for (const field of Object.keys(FIELD_LABELS)) {   // stała kolejność pól
      if (!(field in h.changes)) continue;
      const { old, new: val } = h.changes[field];
      const line = document.createElement("div");
      const label = FIELD_LABELS[field] || field;
      if (h.action === "CREATE") line.textContent = `${label}: ${fmt(field, val)}`;
      else if (h.action === "DELETE") line.textContent = `${label}: ${fmt(field, old)}`;
      else line.textContent = `${label}: ${fmt(field, old)} → ${fmt(field, val)}`;
      changes.appendChild(line);
    }
    if (!changes.childElementCount) changes.textContent = "bez zmian";
    tr.appendChild(changes);
    tbody.appendChild(tr);
  }
}

init().catch((e) => showError(`Nie udało się pobrać danych: ${e.message}`));
