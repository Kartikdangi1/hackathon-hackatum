const API = "/api/anamnesis";

export async function api(path, { method = "GET", body } = {}) {
  const response = await fetch(API + path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 204) return null;
  const data = await response.json();
  if (response.ok) return data;
  const detail = typeof data.detail === "string" ? data.detail : "Check your entries and try again.";
  throw Object.assign(new Error(detail), { status: response.status });
}

export function html(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

export function icon(id, className = "icon") {
  return `<svg class="${className}" aria-hidden="true"><use href="/static/vendor/lucide/sprite.svg#${id}"/></svg>`;
}

export function brand() {
  return '<a class="product-brand" href="/"><img src="/static/anamnesis-mark.svg" width="32" height="25" alt=""><span>Anamnesis</span></a>';
}

export function duration(seconds) {
  if (seconds == null) return "—";
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}

export function renderTranscript(turns = []) {
  if (!turns.length) return '<p class="empty-state">No conversation has been recorded.</p>';
  return turns.map(({ role, text, timestamp }) => {
    const date = new Date(timestamp);
    const time = Number.isNaN(date.valueOf()) ? "" : date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    return `<article class="transcript-turn ${role === "patient" ? "patient-turn" : "doctor-turn"}">
      <div class="turn-head"><strong>${role === "patient" ? "Patient" : "Doctor"}</strong><time datetime="${html(timestamp)}">${time}</time></div>
      <p>${html(text)}</p>
    </article>`;
  }).join("");
}
