// Small line chart: series = [{ name, color, data:[number|null], dash, area }], x = labels. Hover or focus reads the values.
export function lines(host, { series, x, h = 230, unit = "", min = 0, max, marks = [], digits = 1 }) {
  const w = Math.max(280, host.clientWidth || 600), L = 40, R = 10, Tp = 10, Bm = 26, n = Math.max(2, x.length);
  const top = max ?? Math.max(1, ...series.flatMap(s => s.data.filter(v => v != null))) * 1.08, X = i => L + i * (w - L - R) / (n - 1), Y = v => Tp + (top - v) / (top - min) * (h - Tp - Bm);
  const raw = (top - min) / 4, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= raw), ticks = []; for (let v = Math.ceil(min / step) * step; v <= top + 1e-9; v += step) ticks.push(+v.toFixed(6));
  const path = d => { let p = "", pen = false; d.forEach((v, i) => { if (v == null) { pen = false; return; } p += `${pen ? "L" : "M"}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`; pen = true; }); return p; };
  const every = Math.max(1, Math.ceil(n / Math.floor(w / 90)));
  host.classList.add("chart");
  host.innerHTML = `<div class="keys">${series.map(s => `<span style="--k:${s.color}">${s.name}</span>`).join("")}<strong></strong></div><svg height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${series.map(s => s.name).join(", ")}">${ticks.map(v => `<path d="M${L} ${Y(v)}H${w - R}" stroke="var(--line)"/><text x="${L - 7}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join("")}
    ${marks.map(m => `<rect x="${X(m.from)}" y="${Tp}" width="${Math.max(2, X(m.to) - X(m.from))}" height="${h - Tp - Bm}" fill="var(--amber)" opacity=".13"/>`).join("")}${min < 0 ? `<path d="M${L} ${Y(0)}H${w - R}" stroke="var(--soft)"/>` : ""}
    ${x.map((t, i) => i % every ? "" : `<text x="${X(i)}" y="${h - 6}" text-anchor="${i ? "middle" : "start"}">${t}</text>`).join("")}
    ${series.map(s => { const p = path(s.data); if (!p) return ""; const f = s.data.findIndex(v => v != null), l = s.data.findLastIndex(v => v != null); return (s.area ? `<path d="${p}L${X(l)} ${Y(Math.max(0, min))}L${X(f)} ${Y(Math.max(0, min))}Z" fill="${s.color}" opacity=".16"/>` : "") + `<path d="${p}" fill="none" stroke="${s.color}" stroke-width="2.4" stroke-linejoin="round" ${s.dash ? 'stroke-dasharray="6 5"' : ""}/>`; }).join("")}<path class="cur" stroke="var(--soft)" visibility="hidden"/></svg>`;
  const svg = host.querySelector("svg"), out = host.querySelector("strong"), cur = host.querySelector(".cur");
  svg.onpointermove = e => { const b = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - b.left) / b.width * w - L) / (w - L - R) * (n - 1)))); if (x[i] == null) return; out.textContent = `${x[i]}: ` + series.map(s => s.data[i] == null ? null : `${s.data[i].toFixed(digits)}${unit}`).filter(Boolean).join(" / "); cur.setAttribute("d", `M${X(i)} ${Tp}V${h - Bm}`); cur.setAttribute("visibility", "visible"); };
  svg.onpointerleave = () => { out.textContent = ""; cur.setAttribute("visibility", "hidden"); };
}
