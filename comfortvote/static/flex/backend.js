// Talks to the FastAPI server. The browser preview swaps this file for one that runs the same Python in the page.
export const mode = "server", ready = () => true, label = () => "Simulated";
let id, token, es, listener;
async function call(path, body, method = "POST") {
  const r = await fetch(path, { method, headers:{ "Content-Type":"application/json", "X-Flex-Token":token || "" }, body:method === "GET" ? undefined : JSON.stringify(body || {}) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof d.detail === "string" ? d.detail : "That did not work. Please try again."), { status:r.status });
  return d;
}
export async function start(scenario) {
  const d = await call("/api/flex", { scenario }); id = d.id; token = d.token;
  const origin = d.lan_ip ? `${location.protocol}//${d.lan_ip}${location.port ? ":" + location.port : ""}` : location.origin;
  es?.close(); es = new EventSource(`/api/flex/${id}/stream`);
  es.onmessage = e => listener?.({ state:JSON.parse(e.data) }); es.onerror = () => listener?.({ lost:true }); es.addEventListener("ended", () => { es.close(); listener?.({ ended:true }); });
  return { state:d.state, id, token, link:r => origin + d.vote[r], code:r => d.vote[r].split("k=")[1] };
}
export const listen = f => { listener = f; };
export const act = async (action, body) => { const d = await call(`/api/flex/${id}/${action}`, body); if (d.state) listener?.({ state:d.state }); return "result" in d ? d.result : d; };
export const validation = () => call("/api/flex/validation", null, "GET");
export const files = () => ({ day:`/api/flex/${id}/day.csv`, runs:"/api/flex/validation.csv" });
export const voteApi = (sid = id) => ({ info:r => call(`/api/flex/${sid}/room/${r}`, null, "GET"), vote:(r, kind, device, k) => call(`/api/flex/${sid}/vote/${r}`, { kind, device, k }), consent:(r, yes, device, k) => call(`/api/flex/${sid}/consent/${r}`, { kind:yes ? "yes" : "no", device, k }) });
