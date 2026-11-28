// Backend base URL. Empty = same origin (local Docker / uvicorn). On GitHub Pages the deploy workflow
// writes the real URL here; anyone can override it with ?api=https://host once (kept in localStorage).
window.VIP_API = "";
try {
  const q = new URLSearchParams(location.search).get("api");
  if (q) localStorage.setItem("vip_api", q.replace(/\/$/, ""));
  window.VIP_API = localStorage.getItem("vip_api") || window.VIP_API;
} catch {}
