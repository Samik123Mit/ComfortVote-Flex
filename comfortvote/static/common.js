const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;" }[c]));
const inr = n => Math.round(n).toLocaleString("en-IN");
const pin = { get:() => sessionStorage.getItem("cv-pin") || "", set:v => sessionStorage.setItem("cv-pin", v), clear:() => sessionStorage.removeItem("cv-pin") };

async function api(url, method = "GET", body) {
  const r = await fetch(url, { method, headers:{ "Content-Type":"application/json", "X-Pin":pin.get() }, body:body && JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(typeof d.detail === "string" ? d.detail : "That did not work. Please try again."), { status:r.status });
  return d;
}

// Phones cannot open "localhost", so links for them use the laptop's Wi-Fi address.
const phoneOrigin = ip => ip ? `${location.protocol}//${ip}${location.port ? ":" + location.port : ""}` : location.origin;

function qrSvg(url) {
  if (typeof qrcode === "undefined") return "";      // library blocked or offline: the page still shows the link
  const q = qrcode(0, "M"); q.addData(url); q.make();
  return q.createSvgTag({ scalable:true, margin:2 });
}

// Resolves true once the manager PIN is accepted, false if the dialog is closed.
function askPin() {
  return new Promise(done => {
    const d = document.createElement("dialog");
    d.innerHTML = `<form><h3>Manager PIN</h3><p class="soft">Anyone can look. Changing the building needs the PIN.</p>
      <label>PIN <input type="password" inputmode="numeric" autocomplete="off" required style="width:100%"></label>
      <p class="error" role="alert" hidden></p>
      <div style="display:flex;gap:10px"><button class="btn primary">Unlock</button><button type="button" class="btn">Cancel</button></div></form>`;
    document.body.append(d);
    let ok = false;
    d.querySelector("[type=button]").onclick = () => d.close();
    d.onclose = () => { d.remove(); done(ok); };
    d.querySelector("form").onsubmit = async e => {
      e.preventDefault();
      pin.set(d.querySelector("input").value);
      try { await api("/api/auth"); ok = true; d.close(); }
      catch (err) { pin.clear(); const p = d.querySelector(".error"); p.textContent = err.message; p.hidden = false; }
    };
    d.showModal();
  });
}
