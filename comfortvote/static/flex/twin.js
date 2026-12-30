// The 3D clinic. It only draws what the simulation reports: fans turn when fans are on, air moves when an AC is cooling,
// light falls through the real windows from the calculated sun position, and power lines move with the calculated kW.
import * as T from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";
import { RoundedBoxGeometry } from "./vendor/RoundedBoxGeometry.js";
import { RoomEnvironment } from "./vendor/RoomEnvironment.js";
import { LAYERS, ROOMS, SIZE } from "./plan.js";

const H = 2.7, LOW = .95, W = .1, CX = SIZE.w / 2, CZ = SIZE.d / 2;
const calm = matchMedia("(prefers-reduced-motion: reduce)");

export function createTwin(host, { onPick, onSlow }) {
  const renderer = new T.WebGLRenderer({ antialias:true, powerPreference:"high-performance" });
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFSoftShadowMap;
  renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  host.prepend(renderer.domElement); renderer.domElement.setAttribute("aria-hidden", "true");
  let ratio = Math.min(devicePixelRatio || 1, 2); renderer.setPixelRatio(ratio);
  const scene = new T.Scene(); scene.background = new T.Color("#081512"); scene.fog = new T.Fog("#081512", 38, 78);
  const pm = new T.PMREMGenerator(renderer); scene.environment = pm.fromScene(new RoomEnvironment(), .04).texture; scene.environmentIntensity = .42;
  const camera = new T.PerspectiveCamera(30, 1, .5, 160);
  const controls = new OrbitControls(camera, renderer.domElement);
  Object.assign(controls, { enableDamping:true, dampingFactor:.08, minDistance:7, maxDistance:44, minPolarAngle:.25, maxPolarAngle:1.28, minAzimuthAngle:-1.25, maxAzimuthAngle:1.25, enablePan:false });
  controls.touches = { ONE:T.TOUCH.ROTATE, TWO:T.TOUCH.DOLLY_ROTATE };

  const std = (color, roughness = .8, o = {}) => new T.MeshStandardMaterial({ color, roughness, ...o });
  const M = { wall:std("#e9e6dd", .92), cap:std("#33423c", .7), frame:std("#26332e", .5), white:std("#f4f5f1", .45), dark:std("#24302b", .6), wood:std("#a9794c", .62), oak:std("#c69c6d", .6), cloth:std("#3d6f63", .95), sand:std("#cdbb9b", .9),
    steel:std("#aab5b0", .35, { metalness:.7 }), skin:std("#9a6a4a", .8), leaf:std("#3f7d4c", .9), leaf2:std("#2f6440", .9), pot:std("#b9643f", .85), screen:std("#0d1a17", .25), bed:std("#bcd8d4", .9), amber:std("#ffb547", .5, { emissive:"#ffb547", emissiveIntensity:.35 }), sensor:std("#42d9f5", .4, { emissive:"#42d9f5", emissiveIntensity:.8 }),
    glass:new T.MeshPhysicalMaterial({ color:"#bfeaf0", roughness:.06, transparent:true, opacity:.2, side:T.DoubleSide }), unseen:new T.MeshBasicMaterial({ colorWrite:false, depthWrite:false }) };
  const tops = ["#5f8f84", "#c98f4e", "#7a86a8", "#a8635a", "#8a9b62"].map(c => std(c, .9));

  function canvasTexture(size, draw, rx = 1, ry = 1) { const c = document.createElement("canvas"); c.width = c.height = size; draw(c.getContext("2d"), size); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.wrapS = t.wrapT = T.RepeatWrapping; t.repeat.set(rx, ry); t.anisotropy = 8; return t; }
  let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const planks = canvasTexture(512, (g, s) => { for (let r = 0; r < 8; r++) for (let c = -1; c < 3; c++) { const l = 60 + rnd() * 9, x = c * 256 + (r % 2) * 128; g.fillStyle = `hsl(31 30% ${l}%)`; g.fillRect(x, r * 64, 255, 63); g.strokeStyle = "rgb(90 60 30 / .10)"; for (let i = 0; i < 5; i++) { g.beginPath(); const y = r * 64 + 8 + rnd() * 48; g.moveTo(x, y); g.lineTo(x + 255, y + rnd() * 5); g.stroke(); } } });
  const tiles = canvasTexture(256, (g, s) => { g.fillStyle = "#a9b2ab"; g.fillRect(0, 0, s, s); for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) { g.fillStyle = `hsl(96 6% ${80 + rnd() * 5}%)`; g.fillRect(i * 64 + 1, j * 64 + 1, 62, 62); } });
  const edge = canvasTexture(256, (g, s) => { g.clearRect(0, 0, s, s); for (const [x0, y0, x1, y1] of [[0, 0, 26, 0], [s, 0, s - 26, 0], [0, 0, 0, 26], [0, s, 0, s - 26]]) { const k = g.createLinearGradient(x0, y0, x1, y1); k.addColorStop(0, "rgb(0 0 0 / .38)"); k.addColorStop(1, "rgb(0 0 0 / 0)"); g.fillStyle = k; g.fillRect(0, 0, s, s); } });

  const add = (p, geo, mat, x, y, z, cast = true, receive = true) => { const m = new T.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = cast; m.receiveShadow = receive; p.add(m); return m; };
  const box = (p, w, h, d, mat, x, y, z, r = 0) => add(p, r ? new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2.01, h / 2.01, d / 2.01)) : new T.BoxGeometry(w, h, d), mat, x, y, z);
  const cyl = (p, r1, r2, h, mat, x, y, z, n = 20) => add(p, new T.CylinderGeometry(r1, r2, h, n), mat, x, y, z);

  // ---- ground ----
  const site = new T.Group(); scene.add(site);
  add(site, new T.CircleGeometry(70, 48), std("#0d1f1a", 1), 0, -.32, 0, false).rotation.x = -Math.PI / 2;
  box(site, SIZE.w + 5, .16, SIZE.d + 5, std("#1b3029", .95), 0, -.24, 0, .06);
  box(site, SIZE.w + .7, .2, SIZE.d + .7, std("#51625b", .9), 0, -.12, 0);
  const lawn = std("#1f4a30", 1); box(site, 3.2, .1, SIZE.d + 4, lawn, -CX - 3.6, -.2, 0, .04); box(site, SIZE.w + 9, .1, 2.6, lawn, 0, -.2, -CZ - 3.4, .04);
  const crown = new T.IcosahedronGeometry(1, 2), trunk = new T.CylinderGeometry(.07, .11, 1.2, 8), spots = [[-CX - 3.7, -4.5, 1.15], [-CX - 3.4, -1, .9], [-CX - 3.9, 6.4, 1], [-5, -CZ - 3.6, 1], [0, -CZ - 3.3, 1.25], [5.4, -CZ - 3.7, .95], [9.6, -CZ - 3.2, 1.1]];
  const crowns = new T.InstancedMesh(crown, M.leaf2, spots.length * 3), trunks = new T.InstancedMesh(trunk, M.wood, spots.length), mt = new T.Matrix4(), q0 = new T.Quaternion();
  spots.forEach(([x, z, s], i) => { trunks.setMatrixAt(i, mt.compose(new T.Vector3(x, .4, z), q0, new T.Vector3(s, s, s))); for (let j = 0; j < 3; j++) crowns.setMatrixAt(i * 3 + j, mt.compose(new T.Vector3(x + (rnd() - .5) * .9 * s, 1.35 * s + j * .42 * s, z + (rnd() - .5) * .9 * s), q0, new T.Vector3(1, .85, 1).multiplyScalar(s * (.95 - j * .2)))); });
  crowns.castShadow = trunks.castShadow = true; site.add(crowns, trunks);
  box(site, 1.6, .06, 2.6, std("#6e7c75", .95), CX + 1.7, -.13, -1.9);

  // ---- hidden shell: casts the shadow a closed building would, so sun enters only through the windows ----
  const shell = new T.Group(); scene.add(shell);
  const block = (w, h, d, x, y, z) => { const m = add(shell, new T.BoxGeometry(w, h, d), M.unseen, x, y, z, true, false); m.renderOrder = -1; };
  block(SIZE.w + .3, .1, SIZE.d + .3, 0, H + .1, 0);
  for (const side of ["n", "s", "e", "w"]) {
    const long = side === "n" || side === "s", len = long ? SIZE.w : SIZE.d, off = (side === "n" ? -CZ : side === "s" ? CZ : side === "e" ? CX : -CX), at = (a, w, y, h) => w > .01 && (long ? block(w, h, .14, a + w / 2 - len / 2, y, off) : block(.14, h, w, off, y, a + w / 2 - len / 2));
    const holes = ROOMS.filter(r => r.win[0] === side).map(r => { const c = long ? r.x + r.w / 2 : r.z + r.d / 2; return [c - r.win[1] / 2, r.win[1]]; }).sort((a, b) => a[0] - b[0]);
    let from = 0; for (const [a, w] of holes) { at(from, a - from, H / 2, H); at(a, w, .45, .9); at(a, w, (2.25 + H) / 2, H - 2.25); from = a + w; } at(from, len - from, H / 2, H);
  }

  // ---- rooms ----
  const rooms = {}, pickables = [], fanGeo = (() => { const s = new T.Shape(); s.moveTo(.1, -.05); s.bezierCurveTo(.3, -.13, .6, -.1, .72, -.06); s.quadraticCurveTo(.77, 0, .72, .05); s.bezierCurveTo(.5, .08, .3, .07, .1, .05); const g = new T.ExtrudeGeometry(s, { depth:.014, bevelEnabled:false }); g.rotateX(-Math.PI / 2 + .16); return g; })();
  const person = (p, x, z, ry, i, sit = true) => { const g = new T.Group(); g.position.set(x, 0, z); g.rotation.y = ry; const y = sit ? .46 : .8;
    add(g, new T.CapsuleGeometry(.155, .34, 6, 14), tops[i % 5], 0, y + .32, 0); add(g, new T.SphereGeometry(.125, 18, 14), M.skin, 0, y + .76, .02); add(g, new T.SphereGeometry(.132, 18, 10, 0, 6.3, 0, 1.5), M.dark, 0, y + .78, -.012);
    if (sit) for (const s of [-.08, .08]) { const l = add(g, new T.CapsuleGeometry(.066, .3, 4, 8), M.dark, s, y + .07, .2); l.rotation.x = Math.PI / 2; add(g, new T.CapsuleGeometry(.056, .3, 4, 8), M.dark, s, y - .2, .38); } else add(g, new T.CapsuleGeometry(.13, .5, 4, 10), M.dark, 0, .42, 0);
    g.visible = false; p.add(g); return g; };
  const chair = (p, x, z, ry, mat = M.cloth) => { const g = new T.Group(); g.position.set(x, 0, z); g.rotation.y = ry; box(g, .46, .07, .44, mat, 0, .44, 0, .03); box(g, .46, .46, .06, mat, 0, .72, -.2, .03); for (const [a, b] of [[-.19, -.17], [.19, -.17], [-.19, .17], [.19, .17]]) cyl(g, .016, .016, .42, M.steel, a, .21, b, 8); p.add(g); };
  const plant = (p, x, z, s = 1) => { cyl(p, .17 * s, .13 * s, .32 * s, M.pot, x, .16 * s, z); for (let i = 0; i < 7; i++) { const l = add(p, new T.SphereGeometry(.17 * s, 8, 6), i % 2 ? M.leaf : M.leaf2, x + Math.cos(i * .9) * .13 * s, (.5 + i * .065) * s, z + Math.sin(i * .9) * .13 * s); l.scale.set(.75, 1.35, .75); } };

  const FURNISH = {
    reception(g, w, d) { box(g, 2.5, 1, .55, M.oak, 1.7, .5, 2.1, .05); box(g, 2.64, .06, .72, M.white, 1.7, 1.03, 2.1, .02); box(g, .5, .32, .03, M.screen, 1.4, 1.28, 2.0); box(g, .5, .32, .03, M.screen, 2.2, 1.28, 2.0); chair(g, 1.3, 1.4, 0, M.dark); chair(g, 2.2, 1.4, 0, M.dark); box(g, 1.7, .36, .7, M.cloth, w - 1.3, .24, d - 1, .08); box(g, 1.7, .4, .2, M.cloth, w - 1.3, .55, d - .72, .08); plant(g, w - .5, .6, 1.3); plant(g, .5, d - .6, 1.1);
      return [[1.3, 1.42, 0], [2.2, 1.42, 0], [w - 1.65, d - 1.02, Math.PI], [w - .95, d - 1.02, Math.PI], [3.6, 3, -1.2, 0]]; },
    waiting(g, w, d) { const s = []; for (let r = 0; r < 2; r++) for (let i = 0; i < 6; i++) { const x = 1 + i * .8, z = r ? 3.5 : 1.35, ry = r ? Math.PI : 0; chair(g, x, z, ry); s.push([x, z + (r ? -.02 : .02), ry]); } box(g, 1.7, .06, .6, M.oak, 3, .38, 2.45, .03); for (const x of [2.3, 3.7]) box(g, .06, .36, .5, M.steel, x, .18, 2.45); plant(g, w - .5, .6, 1.4); box(g, .05, .7, 1.1, M.screen, .1, 1.5, 2.5);
      return [2, 8, 4, 9, 1, 7, 3, 10, 0, 11, 5, 6].map(i => s[i]).concat([[5.4, 2.5, -1.5, 0], [5.5, 3.6, -2, 0]]); },
    consult(g, w, d) { box(g, 1.6, .06, .75, M.oak, 1.7, .74, 2, .02); for (const x of [.98, 2.42]) box(g, .05, .72, .68, M.dark, x, .37, 2); box(g, .46, .3, .03, M.screen, 1.5, 1.0, 2.05); chair(g, 1.7, 1.3, 0, M.dark); chair(g, 1.5, 2.85, Math.PI); chair(g, 2.2, 2.85, Math.PI); box(g, .75, .55, 1.95, M.white, w - .75, .29, 2.9, .04); box(g, .78, .12, 1.98, M.bed, w - .75, .62, 2.9, .05); box(g, .5, .1, .32, M.white, w - .75, .72, 2.2, .05); box(g, 1, 1.5, .35, M.white, w - 1, .75, .45, .02);
      return [[1.7, 1.34, 0], [1.5, 2.8, Math.PI], [2.2, 2.8, Math.PI], [2.9, 3.8, 2.6, 0]]; },
    meeting(g, w, d) { box(g, 3.1, .07, 1.25, M.wood, 3.1, .74, 2.8, .03); for (const x of [2, 4.2]) box(g, .08, .72, .8, M.dark, x, .37, 2.8); const s = []; for (let i = 0; i < 3; i++) for (const k of [0, 1]) { const x = 2.1 + i, z = k ? 3.75 : 1.85, ry = k ? Math.PI : 0; chair(g, x, z, ry); s.push([x, z, ry]); } box(g, 1.5, .85, .05, M.screen, w - 1.2, 1.55, .1); plant(g, .55, d - .6, 1.3); box(g, .3, .02, .22, M.dark, 2.4, .79, 2.5); box(g, .3, .02, .22, M.dark, 3.7, .79, 3.1);
      return [s[0], s[3], s[4], s[1], s[2], s[5]]; },
    pharmacy(g, w, d) { for (const [x, z, l, ry] of [[1.5, .4, 2.3, 0], [.4, 2.8, 2.6, Math.PI / 2]]) { const u = new T.Group(); u.position.set(x, 0, z); u.rotation.y = ry; box(u, l, 2, .04, M.white, 0, 1, -.16); for (let s = 0; s < 5; s++) { box(u, l, .03, .36, M.oak, 0, .2 + s * .42, 0); for (let i = 0; i < l / .17; i++) if (rnd() > .18) box(u, .13, .14 + rnd() * .16, .2, tops[Math.floor(rnd() * 5)], -l / 2 + .12 + i * .17, .33 + s * .42, 0); } g.add(u); } box(g, 1.9, .95, .5, M.oak, 2.5, .48, 3.4, .04); box(g, 2, .05, .62, M.white, 2.5, .98, 3.4, .02); box(g, .7, 1.75, .65, M.steel, w - .5, .88, .5, .04);
      return [[2.4, 2.6, 0, 0], [1.5, 2.6, .8, 0], [3, 2.5, -.6, 0]]; } };

  const windowSet = (g, side, len, w, d) => { const long = side === "n" || side === "s", f = new T.Group(), y = 1.6, h = 1.35;
    const b = (l, hh, x, yy) => box(f, l, hh, .09, M.frame, x, yy, 0); b(len, .06, 0, y - h / 2); b(len, .06, 0, y + h / 2); for (let i = 0, n = Math.max(1, Math.round(len / .9)); i <= n; i++) b(.05, h, -len / 2 + i * len / n, y);
    const p = add(f, new T.PlaneGeometry(len, h), M.glass, 0, y, 0, false, false); p.renderOrder = 3; f.traverse(o => o.castShadow = false);
    f.position.set(long ? w / 2 : side === "e" ? w : 0, 0, long ? side === "s" ? d : 0 : d / 2); if (!long) f.rotation.y = Math.PI / 2; g.add(f); };

  for (const r of ROOMS) {
    const g = new T.Group(), up = new T.Group(), north = r.z === 0, { w, d } = r, home = new T.Vector3(r.x - CX, 0, r.z - CZ);
    g.position.copy(home); scene.add(g); g.add(up);
    const clinical = /consult|pharmacy/.test(r.id), tex = (clinical ? tiles : planks).clone(); tex.repeat.set(w / (clinical ? 2 : 2.6), d / (clinical ? 2 : 2.6));
    const floor = box(g, w, .08, d, std("#ffffff", .75, { map:tex }), w / 2, -.02, d / 2); floor.castShadow = false; floor.userData.room = r.id; pickables.push(floor);
    const ao = add(g, new T.PlaneGeometry(w, d), new T.MeshBasicMaterial({ map:edge, transparent:true, depthWrite:false }), w / 2, .025, d / 2, false, false); ao.rotation.x = -Math.PI / 2;
    const tint = add(g, new T.PlaneGeometry(w - .16, d - .16), new T.MeshBasicMaterial({ transparent:true, opacity:.5, depthWrite:false, toneMapped:false }), w / 2, .035, d / 2, false, false); tint.rotation.x = -Math.PI / 2; tint.renderOrder = 1;
    // walls: the far (north) wall stands full height and carries the AC; the others are cut low so you can see in
    const wall = (len, h, x, z, turn) => { const m = box(g, len, h, W, M.wall, 0, 0, 0), c = box(g, len, .035, W + .01, M.cap, 0, 0, 0); for (const [o, y] of [[m, h / 2], [c, h + .017]]) { o.position.set(x, y, z); if (turn) o.rotation.y = Math.PI / 2; } m.castShadow = c.castShadow = false; m.userData.room = r.id; pickables.push(m); };
    const door = 1.0, dx = r.id === "meeting" ? w - 1 : r.id === "pharmacy" ? w - 1 : w / 2 + (north ? 1.2 : -1.2), inner = W / 2;
    const split = (h, z) => { wall(dx - door / 2, h, (dx - door / 2) / 2, z); wall(w - dx - door / 2, h, w - (w - dx - door / 2) / 2, z); };
    if (north) { wall(w, H, w / 2, inner); split(LOW, d - inner); } else { split(H, inner); wall(w, LOW, w / 2, d - inner); box(g, door, H - 2.1, W, M.wall, dx, 2.1 + (H - 2.1) / 2, inner).castShadow = false; }
    wall(d, LOW, inner, d / 2, true); wall(d, LOW, w - inner, d / 2, true);
    const leaf = new T.Group(); leaf.position.set(dx - door / 2, 0, north ? d - inner : inner); leaf.rotation.y = north ? .95 : -.95; box(leaf, door - .06, north ? LOW : 2.05, .045, M.oak, door / 2, (north ? LOW : 2.05) / 2, 0).castShadow = false; g.add(leaf);
    windowSet(g, r.win[0], r.win[1], w, d);
    const seats = FURNISH[r.id.startsWith("consult") ? "consult" : r.id](g, w, d), people = seats.map(([x, z, ry, sit], i) => person(g, x, z, ry, i + r.id.length, sit !== 0));
    // services
    const acs = [], lamps = [], leds = [];
    for (let i = 0; i < r.ac; i++) { const x = north ? w * (i + 1) / (r.ac + 1) : dx > w / 2 ? w * .36 : w * .68, u = new T.Group(); u.position.set(x, 2.28, W + .13);
      box(u, 1.02, .31, .24, M.white, 0, 0, 0, .06); box(u, .9, .035, .1, M.dark, 0, -.13, .08); const led = box(u, .05, .018, .01, std("#111", .4, { emissive:"#3dcd58", emissiveIntensity:2 }), .4, .03, .122); led.castShadow = false; leds.push(led.material); up.add(u); acs.push(u.position); }
    const fan = new T.Group(); fan.position.set(w / 2, 2.32, d / 2 + .2); cyl(up, .012, .012, .36, M.steel, w / 2, 2.52, d / 2 + .2, 8); cyl(fan, .1, .1, .09, M.white, 0, 0, 0); for (let i = 0; i < 3; i++) { const b = add(fan, fanGeo, M.white, 0, .01, 0); b.rotation.y = i * Math.PI * 2 / 3; } up.add(fan);
    const lampMat = std("#e8efe9", .5, { emissive:"#fff1cf", emissiveIntensity:0 }); for (const x of w > 5 ? [.25, .75] : [.5]) { const l = box(up, .95, .035, .26, lampMat, w * x, 2.6, d * (w > 5 ? .5 : .8)); l.castShadow = false; lamps.push(l); }
    const bulb = new T.PointLight("#ffe2ad", 0, 7, 1.6); bulb.position.set(w / 2, 2.2, d / 2); up.add(bulb);
    const sx = north ? w - .35 : (dx > w / 2 ? .35 : w - .35), puck = cyl(up, .075, .075, .04, M.white, sx, 1.75, W + .03); puck.rotation.x = Math.PI / 2; puck.castShadow = false; const dot = cyl(up, .025, .025, .05, M.sensor, sx, 1.75, W + .035, 12); dot.rotation.x = Math.PI / 2; dot.castShadow = false;
    const sticker = add(up, new T.PlaneGeometry(.26, .26), new T.MeshBasicMaterial({ map:canvasTexture(64, (c, s) => { c.fillStyle = "#fff"; c.fillRect(0, 0, s, s); c.fillStyle = "#081512"; for (let i = 1; i < 7; i++) for (let j = 1; j < 7; j++) if (rnd() > .45 || (i < 3 && j < 3)) c.fillRect(i * 8, j * 8, 8, 8); }) }), sx, 1.4, W + .012, false, false);
    sticker.renderOrder = 0;
    const ring = new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(w - .05, .02, d - .05)), new T.LineBasicMaterial({ color:"#3dcd58", toneMapped:false })); ring.position.set(w / 2, .06, d / 2); ring.visible = false; g.add(ring);
    rooms[r.id] = { r, g, up, home, tint, fan, acs, leds, lampMat, bulb, people, ring, spin:0, state:null, center:new T.Vector3(w / 2, 0, d / 2), away:new T.Vector3(r.x + w / 2 - CX, 0, r.z + d / 2 - CZ).multiplyScalar(.34) };
  }

  // ---- corridor, electrical panel, power lines ----
  const hall = new T.Group(); hall.position.set(-CX, 0, 5.2 - CZ); scene.add(hall); const ht = tiles.clone(); ht.repeat.set(8, .8); box(hall, SIZE.w, .08, 1.6, std("#ffffff", .75, { map:ht }), CX, -.02, .8).castShadow = false;
  const PX = 6.1; box(hall, .7, 1, .18, M.steel, PX, 1.5, 1.5, .02); box(hall, .56, .8, .02, M.dark, PX, 1.5, 1.4); for (let i = 0; i < 6; i++) box(hall, .055, .12, .03, i ? M.white : M.amber, PX - .2 + i * .08, 1.6, 1.385).castShadow = false;
  const wires = new T.Group(); scene.add(wires); const flows = {}, dash = canvasTexture(64, (g, s) => { g.fillStyle = "#fff"; g.fillRect(0, 0, s * .45, s); g.fillStyle = "#333"; g.fillRect(s * .45, 0, s, s); });
  for (const r of ROOMS) { const a = new T.Vector3(PX - CX, 2.05, 6.6 - CZ), m = r.x + r.w / 2 - CX, e = r.z === 0 ? r.z + r.d - .7 - CZ : r.z + .75 - CZ, t = dash.clone(), pts = [a, new T.Vector3(PX - CX, 2.85, 6 - CZ), new T.Vector3(m, 2.85, 6 - CZ), new T.Vector3(m, 2.85, e), new T.Vector3(m, 2.45, e)], path = new T.CurvePath(); for (let i = 1; i < pts.length; i++) path.add(new T.LineCurve3(pts[i-1], pts[i]));
    t.repeat.set(path.getLength() * 2.2, 1); const mesh = new T.Mesh(new T.TubeGeometry(path, 60, .035, 6), new T.MeshBasicMaterial({ map:t, color:"#ffb547", transparent:true, opacity:.9, toneMapped:false })); wires.add(mesh); flows[r.id] = mesh; }

  // ---- roof ----
  const roof = new T.Group(); scene.add(roof); const roofMat = std("#7f8d86", .9, { transparent:true }); box(roof, SIZE.w + .5, .16, SIZE.d + .5, roofMat, 0, H + .12, 0, .04); for (const [x, z, w, d] of [[0, CZ + .2, SIZE.w + .5, .12], [0, -CZ - .2, SIZE.w + .5, .12], [CX + .2, 0, .12, SIZE.d + .5], [-CX - .2, 0, .12, SIZE.d + .5]]) box(roof, w, .4, d, roofMat, x, H + .35, z);
  for (let i = 0; i < 8; i++) { const x = -5.6 + (i % 4) * 3.6, z = i < 4 ? -2.4 : 2.4; box(roof, .85, .62, .36, M.white, x, H + .52, z, .04); const f = cyl(roof, .23, .23, .02, M.dark, x - .14, H + .52, z + .19); f.rotation.x = Math.PI / 2; } roof.traverse(o => o.castShadow = false);

  // ---- moving air: thin streaks that follow a curve out of each AC, plus a slow swirl under a running fan ----
  const N = 20, NF = 14, jets = []; for (const k in rooms) { rooms[k].acs.forEach(a => { for (let i = 0; i < N; i++) jets.push({ k, a, u:rnd(), s:(rnd() - .5), v:rnd() }); }); for (let i = 0; i < NF; i++) jets.push({ k, fan:true, u:rnd(), s:rnd(), v:rnd() * 6.28 }); }
  const streak = new T.BoxGeometry(.018, .018, .26), air = new T.InstancedMesh(streak, new T.MeshBasicMaterial({ color:"#42d9f5", transparent:true, opacity:.75, depthWrite:false, toneMapped:false }), jets.length); air.frustumCulled = false; air.renderOrder = 4; scene.add(air);
  const A = new T.Vector3(), B = new T.Vector3(), Q = new T.Quaternion(), Z = new T.Vector3(0, 0, 1), S1 = new T.Vector3(), HIDE = new T.Matrix4().makeScale(0, 0, 0);
  const jet = (j, u, o) => { const m = rooms[j.k], { w, d } = m.r; if (j.fan) { const a = j.v + u * 4.5, q = .25 + j.s * .75; return o.set(m.fan.position.x + Math.cos(a) * q, 2.2 - u * 1.5, m.fan.position.z + Math.sin(a) * q); } return o.set(j.a.x + j.s * (.8 + u * 1.7), 2.12 - Math.pow(u, 1.7) * (1.45 + j.v * .3) , W + .28 + u * (d * .72)); };

  // ---- light ----
  const sun = new T.DirectionalLight("#fff0d2", 3); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left:-14, right:14, top:14, bottom:-14, near:1, far:80 }); sun.shadow.bias = -.0004; sun.shadow.normalBias = .03; sun.shadow.radius = 3; scene.add(sun, sun.target);
  const sky = new T.HemisphereLight("#cfe9ee", "#2c3a33", .75); scene.add(sky);
  const setSun = f => { const alt = Math.max(3, f.sun[0]) * Math.PI / 180, az = (f.sun[1] - (f.rotate || 0)) * Math.PI / 180; sun.position.set(Math.sin(az) * Math.cos(alt), Math.sin(alt), -Math.cos(az) * Math.cos(alt)).multiplyScalar(40); const k = Math.min(1, f.ghi / 700); sun.intensity = .3 + 4 * k; sun.color.set(f.sun[0] < 18 ? "#ffc27d" : "#fff0d2"); sky.intensity = .45 + .4 * k; };

  // ---- state ----
  let layer = "comfort", sel = null, live = [], other = null, explode = 0, wantExplode = 0, roofOn = 0, wantRoof = 0, fly = null, running = true, last = performance.now(), slow = 0, frames = 0, split = false, eventOn = false;
  const col = new T.Color(), labels = document.createElement("div"); labels.className = "labels"; host.append(labels);
  labels.innerHTML = ROOMS.map(r => `<button class="tag" data-room="${r.id}"><b>${r.name}</b><span></span></button>`).join("") + `<div class="splitname l">Conventional, fixed setpoint</div><div class="splitname r">ComfortVote Flex</div>`;
  const tags = Object.fromEntries([...labels.querySelectorAll(".tag")].map(b => [b.dataset.room, b]));
  labels.addEventListener("click", e => { const b = e.target.closest(".tag"); if (b) onPick(b.dataset.room); });

  function pose(states) { // set everything a room shows from its data
    for (const s of states) { const m = rooms[s.id]; if (!m) continue; m.state = s;
      const c = LAYERS[layer].color(s); m.tint.material.color.setRGB(c[0] / 255, c[1] / 255, c[2] / 255, T.SRGBColorSpace);
      m.lampMat.emissiveIntensity = s.lights ? 1.5 : 0; m.bulb.intensity = s.lights && ratio >= 1 ? 7 : 0;
      m.leds.forEach(l => l.emissive.set(!s.ac ? "#331111" : s.grid?.offset ? "#ffb547" : "#3dcd58"));
      m.people.forEach((p, i) => p.visible = i < s.people);
      const f = flows[s.id]; f.scale.setScalar(1); f.material.opacity = layer === "power" || layer === "grid" ? .95 : .28; f.material.color.set(s.grid?.offset ? "#3dcd58" : "#ffb547"); } }

  function moveAir(dt, states) { const by = {}; states.forEach(s => by[s.id] = s); const strong = layer === "air";
    air.material.opacity = strong ? .95 : .5;
    jets.forEach((j, i) => { const s = by[j.k], m = rooms[j.k], on = s && (j.fan ? s.fan : s.ac && s.ac_kw > .08), power = !on ? 0 : j.fan ? .8 : Math.min(1, .35 + s.ac_kw / m.r.ac / 2);
      if (!on || (!strong && i % 2)) return air.setMatrixAt(i, HIDE);
      if (dt) j.u = (j.u + dt * (.16 + .3 * power)) % 1;
      jet(j, j.u, A); jet(j, Math.min(1, j.u + .02), B); Q.setFromUnitVectors(Z, B.sub(A).normalize()); const k = Math.sin(j.u * Math.PI); S1.set(1 + k * .6, 1 + k * .6, k * (j.fan ? .55 : 1)); A.add(m.g.position); A.y += m.up.position.y; air.setMatrixAt(i, mt.compose(A, Q, S1)); });
    air.instanceMatrix.needsUpdate = true; }

  const VIEW = { home:[[10.5, 15.5, 21.5], [0, .2, .4]], wide:[[13, 20, 27], [0, 0, 0]] };
  function go(to, target, ms = 1300) { if (calm.matches) ms = 1; fly = { a:camera.position.clone(), b:new T.Vector3(...to), c:controls.target.clone(), d:new T.Vector3(...target), t:0, ms }; }
  const fit = v => { const k = Math.max(1, 1.5 / camera.aspect) * (camera.aspect < 1 ? .92 : 1); const [p, t] = VIEW[v]; return [p.map((x, i) => t[i] + (x - t[i]) * k), t]; };
  let lift = 0; const shift = (w, h) => lift ? camera.setViewOffset(w, h, 0, lift * h, w, h) : camera.clearViewOffset();
  function resize() { const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); camera.aspect = w / h; shift(w, h); camera.updateProjectionMatrix(); }
  const ro = new ResizeObserver(() => { resize(); if (!sel && !fly) { const [p, t] = fit("home"); camera.position.set(...p); controls.target.set(...t); } }); ro.observe(host);

  // click to select, ignoring drags
  let down; const ray = new T.Raycaster();
  renderer.domElement.addEventListener("pointerdown", e => down = [e.clientX, e.clientY]);
  renderer.domElement.addEventListener("pointerup", e => { if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return; const b = renderer.domElement.getBoundingClientRect(); let x = (e.clientX - b.left) / b.width; if (split) x = x < .5 ? x * 2 : x * 2 - 1; ray.setFromCamera(new T.Vector2(x * 2 - 1, -(e.clientY - b.top) / b.height * 2 + 1), camera); const hit = ray.intersectObjects(pickables)[0]; onPick(hit ? hit.object.userData.room : null); });

  const P = new T.Vector3();
  function tick(now) {
    if (!running) return; requestAnimationFrame(tick);
    const dt = Math.min(.1, (now - last) / 1000); last = now; if (!host.clientWidth) return;
    if (fly) { fly.t = Math.min(1, fly.t + dt * 1000 / fly.ms); const e = fly.t < .5 ? 4 * fly.t ** 3 : 1 - (-2 * fly.t + 2) ** 3 / 2; camera.position.lerpVectors(fly.a, fly.b, e); controls.target.lerpVectors(fly.c, fly.d, e); if (fly.t >= 1) fly = null; }
    controls.update();
    explode += (wantExplode - explode) * Math.min(1, dt * 4); roofOn += (wantRoof - roofOn) * Math.min(1, dt * 4);
    for (const k in rooms) { const m = rooms[k]; m.g.position.copy(m.home).addScaledVector(m.away, explode); m.up.position.y = explode * 1.5; m.ring.visible = sel === k; }
    roof.visible = roofOn > .02 || explode > .3; roof.position.y = (1 - roofOn) * 3 * (explode > .3 ? 0 : 1) + explode * 4.2; roofMat.opacity = Math.max(roofOn, explode * .9); wires.visible = explode < .15 && (layer === "power" || layer === "grid" || eventOn); shell.visible = explode < .1;
    const spin = (states, move) => { for (const s of states) { const m = rooms[s.id]; m.spin += ((s.fan ? 9 : 0) - m.spin) * Math.min(1, dt * 2.5); if (move) m.fan.rotation.y -= m.spin * dt * (calm.matches ? 0 : 1); } };
    if (!calm.matches) for (const s of live) flows[s.id].material.map.offset.x -= dt * Math.min(2.2, s.kw) * .9;
    const w = host.clientWidth, h = host.clientHeight;
    if (split && other) { renderer.setScissorTest(true); const half = Math.floor(w / 2); camera.aspect = half / h; camera.updateProjectionMatrix();
      for (const [st, x] of [[other, 0], [live, half]]) { pose(st); const f = st === live; for (const s of st) rooms[s.id].fan.visible = true; moveAir(f && !calm.matches ? dt : 0, st); spin(st, f || false); renderer.setViewport(x, 0, half, h); renderer.setScissor(x, 0, half, h); renderer.render(scene, camera); }
      renderer.setScissorTest(false); renderer.setViewport(0, 0, w, h); }
    else { moveAir(calm.matches ? 0 : dt, live); spin(live, true); renderer.render(scene, camera); }
    for (const k in tags) { const m = rooms[k]; P.copy(m.center).add(m.g.position); P.y = .1; P.project(camera); const x = split ? w / 2 + (P.x * .5 + .5) * w / 2 : (P.x * .5 + .5) * w; tags[k].style.transform = `translate(${x.toFixed(1)}px,${((-P.y * .5 + .5) * h).toFixed(1)}px) translate(-50%,-50%)`; tags[k].style.visibility = P.z < 1 && Math.abs(P.x) < 1.05 ? "" : "hidden"; }
    // adaptive quality: if frames take too long, lower the resolution, then the shadows
    frames++; slow += dt > .036 ? 1 : 0; if (frames >= 45) { if (slow > 30) { if (ratio > .75) { ratio = Math.max(.75, ratio - .4); renderer.setPixelRatio(ratio); resize(); } else if (sun.shadow.mapSize.x > 1024) { sun.shadow.mapSize.set(1024, 1024); sun.shadow.map?.dispose(); sun.shadow.map = null; for (const k in rooms) rooms[k].bulb.visible = false; onSlow?.(); } } frames = slow = 0; }
  }

  resize(); { const [p, t] = fit("home"); camera.position.set(...p); controls.target.set(...t); }
  requestAnimationFrame(tick);
  function relabel() { for (const s of live) { const t = tags[s.id]; t.querySelector("span").textContent = LAYERS[layer].text(s); t.setAttribute("aria-pressed", sel === s.id); t.style.setProperty("--c", `rgb(${LAYERS[layer].color(s).join(" ")})`); } }
  return {
    update(frame, params, ev) { live = frame.rooms; eventOn = ev; other = frame.base_rooms.map(b => ({ ...frame.rooms.find(r => r.id === b.id), ...b, ac:true, fan:false, lights:true, ac_kw:Math.max(.1, b.kw - .4), feels:b.temp + .04 * ((frame.rooms.find(r => r.id === b.id).rh ?? 50) - 50), grid:null })); setSun({ ...frame, rotate:params.rotate }); if (!split) pose(live); relabel(); },
    layer(l) { layer = l; pose(live); relabel(); }, get split() { return split; },
    select(id, move = true) { sel = id; relabel(); if (!move) return; if (id) { const m = rooms[id], c = m.center.clone().add(m.g.position); go([c.x + 3.4, 7.4, c.z + 10.4], [c.x, .7, c.z + .3]); } else go(...fit("home")); },
    home() { go(...fit("home")); }, wide() { go(...fit("wide")); },
    explode(v) { wantExplode = +v; if (v) go(...fit("wide")); }, roof(v) { wantRoof = +v; }, compare(v) { split = v; lift = 0; labels.classList.toggle("split", v); resize(); if (v) camera.aspect /= 2; go(...fit(v ? "wide" : "home")); if (!v) pose(live); },
    lift(v) { lift = v; resize(); },
    pause(v) { if (v) running = false; else if (!running) { running = true; last = performance.now(); requestAnimationFrame(tick); } }, info:() => ({ ratio, calls:renderer.info.render.calls, tris:renderer.info.render.triangles }),
    dispose() { running = false; ro.disconnect(); renderer.dispose(); labels.remove(); renderer.domElement.remove(); } };
}
