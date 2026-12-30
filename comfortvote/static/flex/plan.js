// The clinic's floor plan. Same numbers as comfortvote/flex/plant.py. Used by the 3D twin, the 2D fallback and the schematic.
export const SIZE = { w:15.5, d:12 };
export const ROOMS = [
  { id:"reception", name:"Reception", x:10, z:0, w:5.5, d:5.2, ac:2, win:["e", 2.6] },
  { id:"waiting", name:"Waiting area", x:4, z:0, w:6, d:5.2, ac:2, win:["n", 1.6] },
  { id:"consult1", name:"Consult 1", x:11, z:6.8, w:4.5, d:5.2, ac:1, win:["e", 2] },
  { id:"consult2", name:"Consult 2", x:6.5, z:6.8, w:4.5, d:5.2, ac:1, win:["s", .9] },
  { id:"meeting", name:"Meeting room", x:0, z:6.8, w:6.5, d:5.2, ac:1, win:["w", 2.6] },
  { id:"pharmacy", name:"Pharmacy", x:0, z:0, w:4, d:5.2, ac:1, win:["n", .8] }];

const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
const ramp = (stops, v) => { v = Math.max(stops[0][0], Math.min(stops.at(-1)[0], v)); let i = 1; while (v > stops[i][0]) i++; const [a, ca] = stops[i-1], [b, cb] = stops[i]; return mix(ca, cb, (v - a) / (b - a || 1)); };
const GREY = [74, 96, 88], COOL = [58, 134, 240], MINT = [61, 205, 88], AMBER = [255, 181, 71], RED = [240, 92, 70], CYAN = [66, 217, 245];
const one = (v, d = 1) => v == null ? "No data" : v.toFixed(d);

// Every layer: how to colour a room, what to print on it, and the legend.
export const LAYERS = {
  comfort: { name:"Thermal comfort", legend:"Feels cooler or warmer than this room seems to like", ends:["3°C too cold", "Right", "3°C too warm"], stops:[COOL, MINT, RED],
    color:r => r.feels == null || r.temp == null ? GREY : ramp([[-3, COOL], [-1, [70, 190, 170]], [0, MINT], [1, [190, 200, 80]], [3, RED]], r.feels - r.prefers), text:r => r.temp == null ? "No sensor" : `${one(r.temp)}°C` },
  power: { name:"Electricity", legend:"Power used by AC, fan and lights now", ends:["0 kW", "", "3.5 kW"], stops:[[28, 70, 58], AMBER, RED],
    color:r => ramp([[0, [28, 70, 58]], [1.2, [200, 170, 70]], [2, AMBER], [3.5, RED]], r.kw), text:r => `${r.kw.toFixed(2)} kW` },
  air: { name:"Airflow", legend:"Cooling and moving air", ends:["Still", "", "Strong"], stops:[[28, 70, 58], [40, 140, 160], CYAN],
    color:r => ramp([[0, [28, 70, 58]], [3, CYAN]], (r.ac ? r.ac_kw : 0) + (r.fan ? 1 : 0)), text:r => [r.ac ? `AC ${r.setpoint}°` : "AC off", r.fan ? "fan on" : ""].filter(Boolean).join(", ") },
  people: { name:"Occupancy", legend:"People in the room, from the simulation", ends:["Empty", "", "8 or more"], stops:[[28, 70, 58], [90, 170, 130], MINT],
    color:r => r.occupied == null ? GREY : ramp([[0, [28, 70, 58]], [8, MINT]], r.people), text:r => r.occupied == null ? "Unknown" : r.people ? `${r.people} ${r.people === 1 ? "person" : "people"}` : "Empty" },
  co2: { name:"Air quality", legend:"CO₂. Above 1,000 ppm the room asks for fresh air", ends:["420 ppm", "1,000", "1,600"], stops:[MINT, AMBER, RED],
    color:r => r.co2 == null ? GREY : ramp([[420, MINT], [850, [150, 200, 90]], [1000, AMBER], [1600, RED]], r.co2), text:r => r.co2 == null ? "No sensor" : `${r.co2} ppm` },
  health: { name:"Equipment health", legend:"AC power against its own reference", ends:["Normal", "+20% alert", "+50%"], stops:[MINT, AMBER, RED],
    color:r => r.learning ? GREY : ramp([[1, MINT], [1.2, AMBER], [1.5, RED]], r.health), text:r => r.learning ? "Learning" : r.health > 1.2 ? `+${Math.round((r.health - 1) * 100)}% power` : "Normal" },
  grid: { name:"Grid flexibility", legend:"Power this room is giving up, or whether it may", ends:["Not taking part", "Ready", "Giving 2 kW"], stops:[GREY, [40, 140, 160], MINT],
    color:r => r.protected || !r.opt_in || r.grid?.released ? GREY : r.grid ? ramp([[0, [40, 140, 160]], [2, MINT]], Math.max(0, r.grid.kw)) : r.ac ? [40, 140, 160] : GREY,
    text:r => r.protected ? "Protected" : !r.opt_in ? "Opted out" : r.grid?.released ? "Released" : r.grid?.offset ? r.grid.kw >= .05 ? `−${r.grid.kw.toFixed(1)} kW` : "Eased off" : r.ac ? "Ready" : "Off" },
  sun: { name:"Solar exposure", legend:"Sun heat entering through the windows", ends:["None", "", "1 kW"], stops:[[28, 70, 58], [220, 170, 70], [255, 215, 110]],
    color:r => ramp([[0, [28, 70, 58]], [.4, [220, 170, 70]], [1, [255, 215, 110]]], r.sun_kw), text:r => `${Math.round(r.sun_kw * 1000)} W` } };
export const css = c => `rgb(${c.join(" ")})`;
export const gradient = l => `linear-gradient(90deg, ${LAYERS[l].stops.map(css).join(",")})`;

// 2D plan. `rooms` = room states; opts.layer, opts.sel, opts.devices, opts.label
export function plan(rooms, { layer = "comfort", sel, devices, label = "Floor plan", buttons = true } = {}) {
  const L = LAYERS[layer], S = 40, p = 14, by = Object.fromEntries((rooms || []).map(r => [r.id, r]));
  const g = ROOMS.map(a => {
    const r = by[a.id], x = p + a.x * S, y = p + a.z * S, w = a.w * S, h = a.d * S, cx = x + w / 2, fill = r && !devices ? css(L.color(r)) : "var(--panel-2)";
    const [side, len] = a.win, win = side === "n" ? [cx - len * S / 2, y - 3, len * S, 6] : side === "s" ? [cx - len * S / 2, y + h - 3, len * S, 6] : side === "e" ? [x + w - 3, y + h / 2 - len * S / 2, 6, len * S] : [x - 3, y + h / 2 - len * S / 2, 6, len * S];
    const acs = Array.from({ length:a.ac }, (_, i) => `<rect x="${x + w * (i + 1) / (a.ac + 1) - 18}" y="${y + 5}" width="36" height="9" rx="3" fill="var(--text)" opacity="${!r || r.ac !== false ? .95 : .3}"/>`).join("");
    const dev = devices ? `<g font-size="11" font-weight="700" text-anchor="middle"><circle cx="${x + 22}" cy="${y + 40}" r="11" fill="var(--air)"/><text x="${x + 22}" y="${y + 44}" fill="var(--bg)">S</text><circle cx="${x + 22}" cy="${y + 70}" r="11" fill="var(--amber)"/><text x="${x + 22}" y="${y + 74}" fill="var(--bg)">IR</text><circle cx="${x + 22}" cy="${y + 100}" r="11" fill="var(--mint)"/><text x="${x + 22}" y="${y + 104}" fill="var(--bg)">QR</text><circle cx="${cx}" cy="${y + h / 2 + 20}" r="11" fill="var(--green)"/><text x="${cx}" y="${y + h / 2 + 24}" fill="var(--bg)">F</text></g>` : "";
    const fan = !devices && r ? `<g transform="translate(${cx} ${y + h * .74})"><g class="${r.fan ? "spin2" : ""}" opacity="${r.fan ? .95 : .35}" fill="var(--text)">${[0, 120, 240].map(d => `<ellipse cx="11" rx="9" ry="3.6" transform="rotate(${d})"/>`).join("")}</g></g>` : "";
    return `<g ${buttons && !devices ? `data-room="${a.id}" tabindex="0" role="button" aria-label="${a.name}${r ? ", " + L.text(r) : ""}"` : ""} class="proom ${sel === a.id ? "on" : ""}"><rect x="${x + 1.5}" y="${y + 1.5}" width="${w - 3}" height="${h - 3}" rx="4" fill="${fill}" fill-opacity="${devices ? 1 : .62}"/>
      <rect x="${win[0]}" y="${win[1]}" width="${win[2]}" height="${win[3]}" fill="var(--air)"/>${acs}${dev}${fan}
      <text x="${cx + (devices ? 14 : 0)}" y="${y + h * .42}" text-anchor="middle" font-size="16" font-weight="700" fill="var(--text)">${a.name}</text>${r && !devices ? `<text x="${cx}" y="${y + h * .42 + 21}" text-anchor="middle" font-size="15" fill="var(--text)">${L.text(r)}</text>` : ""}</g>`;
  }).join("");
  const panel = devices ? `<rect x="${p + 7 * S}" y="${p + 5.45 * S}" width="${2.6 * S}" height="${.9 * S}" rx="4" fill="var(--amber)"/><text x="${p + 8.3 * S}" y="${p + 6.02 * S}" text-anchor="middle" font-size="13" font-weight="700" fill="var(--bg)">Meter + gateway</text>` : "";
  return `<svg class="plan" viewBox="0 0 ${SIZE.w * S + 2 * p} ${SIZE.d * S + 2 * p}" role="${buttons && !devices ? "group" : "img"}" aria-label="${label}"><rect x="${p}" y="${p}" width="${SIZE.w * S}" height="${SIZE.d * S}" fill="var(--panel)" stroke="var(--line-2)" stroke-width="3"/>${g}${panel}</svg>`;
}
