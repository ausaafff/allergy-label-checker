/* Label Check: phone front end (plain JavaScript, no build step).
 *
 * Flow: first time -> welcome -> pick allergies -> scan.  Every time after -> straight to scan.
 * - The allergy profile is saved ONLY on this phone (localStorage). No account.
 * - Photos are never saved: read on the phone (Vercel) or in the server's memory (Mac).
 * - Safety rule: a photo result is never shown green until the user confirms the text matches the label.
 *   If an allergen is already found (red/amber), the result is shown at once (no extra tap).
 */
"use strict";

const STORE_KEY = "allergyProfile.v2";
const OLD_KEY = "allergyProfile.v1";
const $ = (id) => document.getElementById(id);
const ORDER = { AVOID: 0, CAUTION: 1, NOTFOUND: 2, SAFE: 3 };

let catalogue = { core: [], members: [], presets: [] };
let profile = loadProfile();     // { core: [keys], members: [names], others: [{name, extra_names}], onboarded }
let photoMode = "server";        // "server" (Mac reads photos) or "phone" (this phone reads them)
let current = null;              // { result, fromPhoto, confirmed }

// ------------------------------------------------------------ storage (never crash if blocked)
function loadProfile() {
  const empty = { core: [], members: [], others: [], onboarded: false };
  try {
    const p = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (p && Array.isArray(p.core)) return { ...empty, ...p };
    const old = JSON.parse(localStorage.getItem(OLD_KEY) || "null");      // profile from the first version
    if (old && Array.isArray(old.core)) {
      return { core: old.core, members: [], others: (old.others || []).map((o) => ({ name: o.name, extra_names: o.extra_names || [] })),
               onboarded: old.core.length + (old.others || []).length > 0 };
    }
  } catch (e) { /* private mode / blocked storage */ }
  return empty;
}
function saveProfile() { try { localStorage.setItem(STORE_KEY, JSON.stringify(profile)); } catch (e) { /* ignore */ } }
const count = () => profile.core.length + profile.members.length + profile.others.length;
function payload() {
  return [...profile.core.map((k) => ({ name: k })), ...profile.members.map((m) => ({ name: m })),
          ...profile.others.map((o) => ({ name: o.name, extra_names: o.extra_names || [] }))];
}
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// ------------------------------------------------------------ views
function show(view) {
  ["welcome", "picker", "scan"].forEach((v) => { $(`view-${v}`).hidden = v !== view; });
  $("edit-btn").hidden = view !== "scan";
  window.scrollTo({ top: 0 });
  if (view === "picker") renderPicker();
  if (view === "scan") renderMyChips();
}

// ------------------------------------------------------------ API
async function api(path, options = {}, timeoutMs = 90000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(path, { ...options, signal: ctrl.signal });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || `Server error (${r.status})`);
    return body;
  } catch (e) {
    if (e.name === "AbortError") throw new Error("That took too long. Please try again.");
    if (e instanceof TypeError) throw new Error("No connection to the checker. Check your internet and try again.");
    throw e;
  } finally { clearTimeout(timer); }
}
const postJSON = (path, body, t) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }, t);

// ------------------------------------------------------------ allergy picker
function chip(label, pressed, onClick) {
  const b = document.createElement("button");
  b.type = "button"; b.className = "chip"; b.textContent = label;
  b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", onClick);
  return b;
}
function toggle(list, value) { return list.includes(value) ? list.filter((x) => x !== value) : [...list, value]; }

function renderPicker() {
  $("core-list").replaceChildren(...catalogue.core.map((c) =>
    chip(c.name, profile.core.includes(c.key), () => { profile.core = toggle(profile.core, c.key); saveProfile(); renderPicker(); })));
  $("member-list").replaceChildren(...catalogue.members.map((m) =>
    chip(cap(m.name), profile.members.includes(m.name), () => { profile.members = toggle(profile.members, m.name); saveProfile(); renderPicker(); })));
  const hasOther = (n) => profile.others.some((o) => o.name.toLowerCase() === n.toLowerCase());
  $("preset-list").replaceChildren(...catalogue.presets.map((p) =>
    chip(cap(p.name), hasOther(p.name), () => {
      profile.others = hasOther(p.name) ? profile.others.filter((o) => o.name.toLowerCase() !== p.name) : [...profile.others, { name: p.name, extra_names: [] }];
      saveProfile(); renderPicker();
    })));
  const presetNames = new Set(catalogue.presets.map((p) => p.name));
  $("custom-list").replaceChildren(...profile.others.filter((o) => !presetNames.has(o.name.toLowerCase())).map((o) => {
    const row = document.createElement("div"); row.className = "custom";
    const left = document.createElement("div");
    const name = document.createElement("b"); name.textContent = cap(o.name);
    const names = document.createElement("div"); names.className = "names";
    names.textContent = o.extra_names && o.extra_names.length ? `also: ${o.extra_names.join(", ")}` : "basic check";
    left.append(name, names);
    const rm = document.createElement("button"); rm.type = "button"; rm.className = "link-btn"; rm.textContent = "Remove";
    rm.addEventListener("click", () => { profile.others = profile.others.filter((x) => x !== o); saveProfile(); renderPicker(); });
    row.append(left, rm);
    return row;
  }));
  $("done-btn").textContent = count() ? `Done (${count()})` : "Done";
}

$("add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("add-input");
  const name = input.value.trim().toLowerCase();
  input.value = "";
  if (!name) return;
  const core = catalogue.core.find((c) => c.key === name || c.name.toLowerCase() === name);
  const member = catalogue.members.find((m) => m.name === name || m.name + "s" === name);
  if (core) { if (!profile.core.includes(core.key)) profile.core.push(core.key); }
  else if (member) { if (!profile.members.includes(member.name)) profile.members.push(member.name); }
  else {
    try {                                              // the server knows aliases ("kaju" -> cashew, "prawns" -> shrimp)
      const r = await postJSON("/api/allergy-names", { name }, 30000);
      if (r.level === "core") { if (!profile.core.includes(r.key)) profile.core.push(r.key); }
      else if (r.level === "member") { const m = r.key.replace("_", " "); if (!profile.members.includes(m)) profile.members.push(m); }
      else if (!profile.others.some((o) => o.name === name)) profile.others.push({ name, extra_names: [] });
    } catch (err) {
      if (!profile.others.some((o) => o.name === name)) profile.others.push({ name, extra_names: [] });
    }
  }
  saveProfile(); renderPicker();
});

$("start-btn").addEventListener("click", () => show("picker"));
$("edit-btn").addEventListener("click", () => { $("picker-title").textContent = "Your allergies"; show("picker"); });
$("done-btn").addEventListener("click", () => {
  if (!count()) { $("done-btn").textContent = "Pick at least one"; return; }
  profile.onboarded = true; saveProfile(); show("scan");
});

function renderMyChips() {
  const names = [...profile.core.map((k) => (catalogue.core.find((c) => c.key === k) || { name: k }).name),
                 ...profile.members.map(cap), ...profile.others.map((o) => cap(o.name))];
  $("my-chips").replaceChildren(...names.map((n) => { const s = document.createElement("span"); s.className = "pill"; s.textContent = n; return s; }));
}

// ------------------------------------------------------------ scanning
async function shrink(file, maxSide = 2000) {
  let bitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: "from-image" }); } catch (e) { return file; }
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const c = document.createElement("canvas");
  c.width = Math.round(bitmap.width * scale); c.height = Math.round(bitmap.height * scale);
  c.getContext("2d").drawImage(bitmap, 0, 0, c.width, c.height);
  bitmap.close && bitmap.close();
  return await new Promise((res) => c.toBlob((b) => res(b || file), "image/jpeg", 0.9));
}

function setBusy(on) {
  $("busy").hidden = !on;
  if (on) { $("scan-box").hidden = true; $("result").hidden = true; $("error").hidden = true; }
}

async function scan(file) {
  if (!file) return;
  setBusy(true);
  $("busy-msg").textContent = "Reading the label…";
  const slow = setTimeout(() => { $("busy-slow").hidden = false; }, 4000);
  try {
    let result;
    if (photoMode === "phone") {
      const { text, tips } = await PhoneOCR.read(file, () => {});
      $("busy-msg").textContent = "Checking ingredients…";
      result = await postJSON("/api/check-text", { text, allergies: payload(), from_photo: true }, 60000);
      result.photo_warnings = tips;
    } else {
      const form = new FormData();
      form.append("photo", await shrink(file), "label.jpg");
      form.append("allergies", JSON.stringify(payload()));
      result = await api("/api/check-photo", { method: "POST", body: form }, 240000);
    }
    current = { result, fromPhoto: true, confirmed: false };
    render();
  } catch (e) {
    showError(e.message);
  } finally {
    clearTimeout(slow);
    $("busy-slow").hidden = true;
    setBusy(false);
  }
}
$("cam-input").addEventListener("change", (e) => { scan(e.target.files[0]); e.target.value = ""; });
$("gallery-input").addEventListener("change", (e) => { scan(e.target.files[0]); e.target.value = ""; });
$("tips-btn").addEventListener("click", () => { $("tips").hidden = !$("tips").hidden; });

async function checkText(confirmed) {
  const text = $("ing-text").value.trim();
  if (!text) { showError("Type or paste the ingredient list first."); return; }
  const btn = confirmed ? $("confirm-btn") : $("recheck-btn");
  const label = btn.textContent;
  btn.disabled = true; btn.textContent = "Checking…";
  try {
    const result = await postJSON("/api/check-text", { text, allergies: payload(), from_photo: false }, 60000);
    result.ocr_text = current && current.result ? current.result.ocr_text : text;
    current = { result, fromPhoto: false, confirmed: true };
    render(true);
  } catch (e) { showError(e.message); }
  finally { btn.disabled = false; btn.textContent = label; }
}
$("confirm-btn").addEventListener("click", () => checkText(true));
$("recheck-btn").addEventListener("click", () => checkText(false));
$("type-btn").addEventListener("click", () => {
  current = { result: null, fromPhoto: false, confirmed: true };
  $("scan-box").hidden = true; $("result").hidden = false; $("error").hidden = true;
  $("card").hidden = true; $("rows").hidden = true; $("photo-notes").hidden = true;
  $("text-toggle-label").textContent = "Type or paste the ingredients";
  openText(true); $("confirm-btn").hidden = true; $("recheck-btn").textContent = "Check";
  $("ing-text").value = ""; $("ing-text").focus();
});
$("again-btn").addEventListener("click", () => {
  current = null; $("result").hidden = true; $("scan-box").hidden = false; $("error").hidden = true;
  window.scrollTo({ top: 0, behavior: "smooth" });
});

function openText(open) {
  $("text-panel").hidden = !open;
  $("text-toggle").setAttribute("aria-expanded", String(open));
}
$("text-toggle").addEventListener("click", () => openText($("text-panel").hidden));

// ------------------------------------------------------------ result
function render(keepText = false) {
  const { result, fromPhoto, confirmed } = current;
  const statuses = result.verdicts.map((v) => v.status);
  const needsConfirm = fromPhoto && !confirmed && result.overall === "SAFE";
  const shown = (s) => (fromPhoto && !confirmed && s === "SAFE" ? "NOTFOUND" : s);

  const names = (s) => result.verdicts.filter((v) => v.status === s).map((v) => v.name);
  const card = needsConfirm
    ? ["CONFIRM", "🔍", "Check the text first", "Nothing found yet. Make sure the text below matches the label."]
    : result.overall === "AVOID"
      ? ["AVOID", "⛔", "Don't eat this", `Contains ${names("AVOID").join(", ")}`]
      : result.overall === "CAUTION"
        ? ["CAUTION", "⚠️", "Be careful", (result.notes || []).length
            ? "Couldn't read the label clearly. Retake the photo or fix the text below."
            : `Check: ${names("CAUTION").join(", ")}`]
        : ["SAFE", "✅", "Looks safe", "None of your allergens were found"];
  $("card").className = `card ${card[0]}`;
  $("card").hidden = false;
  $("card-icon").textContent = card[1]; $("card-title").textContent = card[2]; $("card-sub").textContent = card[3];

  const notes = [...(result.notes || []), ...((fromPhoto && result.photo_warnings) || [])];
  $("photo-notes").hidden = notes.length === 0;
  $("photo-notes").replaceChildren(...notes.map((n) => { const p = document.createElement("p"); p.textContent = n; return p; }));

  const rows = [...result.verdicts].sort((a, b) => ORDER[shown(a.status)] - ORDER[shown(b.status)]);
  $("rows").hidden = false;
  $("rows").replaceChildren(...rows.map((v) => {
    const st = shown(v.status);
    const li = document.createElement("li");
    const btn = document.createElement("button"); btn.type = "button"; btn.className = "row-btn";
    const dot = document.createElement("span"); dot.className = `dot ${st}`;
    const mid = document.createElement("span");
    const name = document.createElement("span"); name.className = "row-name"; name.textContent = v.name;
    const ev = document.createElement("span"); ev.className = "row-ev";
    ev.textContent = st === "NOTFOUND" ? "not found in the text read" : (v.evidence || "");
    mid.append(name, ev);
    const pill = document.createElement("span"); pill.className = `row-status ${st}`;
    pill.textContent = { AVOID: "AVOID", CAUTION: "CAREFUL", SAFE: "OK", NOTFOUND: "—" }[st];
    btn.append(dot, mid, pill);
    const why = document.createElement("div"); why.className = "why"; why.hidden = true; why.textContent = v.reasons[0];
    btn.addEventListener("click", () => { why.hidden = !why.hidden; });
    li.append(btn, why);
    return li;
  }));

  if (!keepText) $("ing-text").value = result.ingredient_text || result.ocr_text || "";
  $("text-toggle-label").textContent = needsConfirm ? "Does this match the label?" : "Text read from the label (tap to fix)";
  $("text-box").classList.toggle("attention", needsConfirm);
  $("confirm-btn").hidden = !needsConfirm;
  $("recheck-btn").textContent = "Re-check text";
  openText(needsConfirm);
  $("scan-box").hidden = true;
  $("result").hidden = false;
}

function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = false; $("scan-box").hidden = false; }

$("about-btn").addEventListener("click", () => { const d = $("about"); d.showModal ? d.showModal() : d.setAttribute("open", ""); });

// ------------------------------------------------------------ start
(async function init() {
  try {
    const health = await api("/api/health");
    photoMode = health.photo_ocr || "server";
    catalogue = await api("/api/allergens");
    // move foods saved as "other" by the first version (e.g. cashew) into "specific foods"
    const memberNames = new Set(catalogue.members.map((m) => m.name));
    const moved = profile.others.filter((o) => memberNames.has(o.name.toLowerCase()));
    if (moved.length) {
      profile.members = [...new Set([...profile.members, ...moved.map((o) => o.name.toLowerCase())])];
      profile.others = profile.others.filter((o) => !memberNames.has(o.name.toLowerCase()));
      saveProfile();
    }
  } catch (e) { /* show the app anyway; errors appear when scanning */ }
  if (!profile.onboarded || !count()) show("welcome"); else show("scan");
})();
