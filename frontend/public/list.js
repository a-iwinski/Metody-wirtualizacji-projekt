// AI: plik przygotowany z pomocą Claude (Anthropic) – logika widoku listy
// Frontend łączy się wyłącznie z backendem (przez /api, proxy w nginx).

const showDeleted = document.getElementById("show-deleted");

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

function link(href, text) {
  const a = document.createElement("a");
  a.href = href;
  a.textContent = text;
  return a;
}

async function loadDevices() {
  const tbody = document.getElementById("devices");
  try {
    const res = await fetch(`/api/devices?include_deleted=${showDeleted.checked}`);
    const devices = await res.json();
    tbody.innerHTML = "";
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

showDeleted.addEventListener("change", loadDevices);
loadHealth();
loadDevices();
