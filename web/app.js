/* Allergy Label Checker: phone front end (plain JavaScript, no build step).
 *
 * - The allergy profile is saved ONLY on this phone (localStorage).
 * - Photos are shrunk on the phone, sent to the checker, processed in memory there, and never saved.
 * - Safety rule (Phase 4): a result that came from a photo is never shown as plain green SAFE until the user
 *   confirms the text matches the label (photo reading can be wrong).
 */
"use strict";

const STORE_KEY = "allergyProfile.v1";
const ORDER = { AVOID: 3, CAUTION: 2, UNCONFIRMED: 1, SAFE: 0 };
const $ = (id) => document.getElementById(id);

let catalogue = { core: [], presets: [] };
let profile = loadProfile();          // { core: ["milk", ...], others: [{name, extra_names, names, level}] }
let current = null;                   // { result, fromPhoto, confirmed }
let photoMode = "server";             // "server" = server reads photos (Mac); "phone" = this phone reads them (Vercel)

// ------------------------------------------------------------ storage (may be blocked: never crash)
function loadProfile() {
  try {
    const p = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (p && Array.isArray(p.core) && Array.isArray(p.others)) return p;
  } catch (e) { /* private mode / blocked storage */ }
  return { core: [], others: [] };
}
function saveProfile() {
  try { localStorage.setItem(STORE_KEY, JSON.stringify(profile)); } catch (e) { /* ignore */ }
  updateCount();
}
function allergyPayload() {
  return [...profile.core.map((k) => ({ name: k })),
          ...profile.others.map((o) => ({ name: o.name, extra_names: o.extra_names || [] }))];
}
function updateCount() {
  const n = profile.core.length + profile.others.length;
  $("allergy-count").textContent = n;
  $("no-allergies").hidden = n > 0;
}

// ------------------------------------------------------------ tabs
function showTab(name) {
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", String(t.dataset.tab === name)));
  $("tab-profile").hidden = name !== "profile";
  $("tab-scan").hidden = name !== "scan";
  window.scrollTo({ top: 0, behavior: "smooth" });
}
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => showTab(t.dataset.tab)));
document.querySelectorAll("[data-goto]").forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); showTab(a.dataset.goto); }));

// ------------------------------------------------------------ API helper
async function api(path, options = {}, timeoutMs = 120000) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const r = await fetch(path, { ...options, signal: ctrl.signal });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(body.detail || `Server error (${r.status})`);
    return body;
  } catch (e) {
    if (e.name === "AbortError") throw new Error("The checker took too long. Please try again.");
    if (e instanceof TypeError) throw new Error("Could not reach the checker. Check your internet connection.");
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

// ------------------------------------------------------------ profile screen
function chip(label, pressed, onClick) {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "chip";
  b.textContent = label;
  b.setAttribute("aria-pressed", String(pressed));
  b.addEventListener("click", onClick);
  return b;
}

function renderProfile() {
  const core = $("core-list");
  core.replaceChildren(...catalogue.core.map((c) =>
    chip(c.name, profile.core.includes(c.key), () => {
      profile.core = profile.core.includes(c.key) ? profile.core.filter((k) => k !== c.key) : [...profile.core, c.key];
      saveProfile(); renderProfile();
    })));

  const has = (name) => profile.others.some((o) => o.name.toLowerCase() === name.toLowerCase());
  $("preset-list").replaceChildren(...catalogue.presets.map((p) =>
    chip(p.name[0].toUpperCase() + p.name.slice(1), has(p.name), async () => {
      if (has(p.name)) { profile.others = profile.others.filter((o) => o.name.toLowerCase() !== p.name.toLowerCase()); saveProfile(); renderProfile(); }
      else { await addOther(p.name); }
    })));

  const box = $("my-other");
  box.replaceChildren();
  profile.others.forEach((o, i) => {
    const card = document.createElement("div");
    card.className = "other";
    const head = document.createElement("header");
    const title = document.createElement("b");
    title.textContent = o.name;
    const remove = document.createElement("button");
    remove.type = "button"; remove.className = "link"; remove.textContent = "Remove";
    remove.addEventListener("click", () => { profile.others.splice(i, 1); saveProfile(); renderProfile(); });
    head.append(title, remove);
    const names = document.createElement("p");
    names.className = "names";
    names.textContent = `We search for: ${(o.names || [o.name]).slice(0, 30).join(", ")}${(o.names || []).length > 30 ? " …" : ""}`;
    const extra = document.createElement("input");
    extra.placeholder = "Add other names you know, separated by commas";
    extra.value = (o.extra_names || []).join(", ");
    extra.setAttribute("aria-label", `Other names for ${o.name}`);
    extra.addEventListener("change", async () => {
      o.extra_names = extra.value.split(",").map((s) => s.trim()).filter(Boolean);
      try {
        const r = await api("/api/allergy-names", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ name: o.name, extra_names: o.extra_names }) }, 30000);
        o.names = r.names; o.level = r.level;
      } catch (e) { /* keep the typed names even if offline */ }
      saveProfile(); renderProfile();
    });
    card.append(head, names, extra);
    box.append(card);
  });
}

async function addOther(name) {
  name = name.trim();
  if (!name) return;
  const core = catalogue.core.find((c) => c.name.toLowerCase() === name.toLowerCase() || c.key === name.toLowerCase());
  if (core) {                                       // typed a core allergen: just tick it
    if (!profile.core.includes(core.key)) profile.core.push(core.key);
    saveProfile(); renderProfile(); return;
  }
  try {
    const r = await api("/api/allergy-names", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }) }, 30000);
    if (r.level === "core") { if (!profile.core.includes(r.key)) profile.core.push(r.key); }
    else profile.others.push({ name, extra_names: [], names: r.names, level: r.level });
  } catch (e) {
    profile.others.push({ name, extra_names: [], names: [name], level: "user" });
  }
  saveProfile(); renderProfile();
}

$("add-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("add-input");
  await addOther(input.value);
  input.value = "";
});

// ------------------------------------------------------------ photo: shrink on the phone, then send
async function shrink(file, maxSide = 2000) {
  let bitmap;
  try { bitmap = await createImageBitmap(file, { imageOrientation: "from-image" }); }
  catch (e) { return file; }                         // unknown format: let the server try
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close && bitmap.close();
  return await new Promise((res) => canvas.toBlob((b) => res(b || file), "image/jpeg", 0.9));
}

function setBusy(on, previewFile) {
  $("busy").hidden = !on;
  if (on) $("scan-start").hidden = true;            // when done, the caller decides what to show
  $("busy-slow").hidden = true;
  const img = $("preview");
  if (img.src) { URL.revokeObjectURL(img.src); img.removeAttribute("src"); }
  if (on && previewFile) img.src = URL.createObjectURL(previewFile);
  img.hidden = !(on && previewFile);
}

async function checkPhoto(file) {
  if (!file) return;
  if (!profile.core.length && !profile.others.length) { showTab("profile"); return; }
  hideError();
  $("review").hidden = true;
  setBusy(true, file);
  const slow = setTimeout(() => { $("busy-slow").hidden = false; }, 5000);
  try {
    let result;
    if (photoMode === "phone") {
      // read the photo HERE on the phone; only the text goes to the checker
      const { text, tips } = await PhoneOCR.read(file, (status) => { $("busy-msg").textContent = `Reading the label… (${status})`; });
      result = await api("/api/check-text", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text, allergies: allergyPayload(), from_photo: true }) }, 60000);
      result.photo_warnings = tips;
      result.ocr_engine = "tesseract.js (on this phone)";
    } else {
      const small = await shrink(file);
      const form = new FormData();
      form.append("photo", small, "label.jpg");
      form.append("allergies", JSON.stringify(allergyPayload()));
      result = await api("/api/check-photo", { method: "POST", body: form }, 240000);
    }
    current = { result, fromPhoto: true, confirmed: false };
    showReview();
  } catch (e) {
    showError(e.message);
    $("scan-start").hidden = false;
  } finally {
    clearTimeout(slow);
    $("busy-msg").textContent = "Reading the label…";
    setBusy(false);
  }
}
$("cam-input").addEventListener("change", (e) => { checkPhoto(e.target.files[0]); e.target.value = ""; });
$("gallery-input").addEventListener("change", (e) => { checkPhoto(e.target.files[0]); e.target.value = ""; });

// ------------------------------------------------------------ text checking (typed or corrected)
async function checkText(confirmPhoto = false) {
  const text = $("ing-text").value.trim();
  if (!text) { showError("Type or paste the ingredient list first."); return; }
  if (!profile.core.length && !profile.others.length) { showTab("profile"); return; }
  hideError();
  const btn = $("recheck-btn");
  btn.disabled = true; btn.textContent = "Checking…";
  try {
    const result = await api("/api/check-text", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, allergies: allergyPayload(), from_photo: false }) }, 60000);
    const ocr = current && current.result ? current.result.ocr_text : "";
    result.ocr_text = ocr;
    current = { result, fromPhoto: false, confirmed: true, confirmedPhoto: confirmPhoto };
    showReview(true);
  } catch (e) {
    showError(e.message);
  } finally {
    btn.disabled = false; btn.textContent = "Check this text";
  }
}
$("recheck-btn").addEventListener("click", () => checkText(false));
$("confirm-btn").addEventListener("click", () => checkText(true));
$("type-btn").addEventListener("click", () => {
  current = null;
  $("scan-start").hidden = true;
  $("review").hidden = false;
  $("result-card").hidden = true;
  $("confirm-box").hidden = true;
  $("notes").replaceChildren();
  $("verdicts").replaceChildren();
  $("all-text-box").hidden = true;
  $("ing-text").value = "";
  $("ing-text").focus();
});
$("again-btn").addEventListener("click", () => {
  current = null;
  $("review").hidden = true;
  $("scan-start").hidden = false;
  hideError();
  window.scrollTo({ top: 0, behavior: "smooth" });
});

// ------------------------------------------------------------ showing a result
const CARD = {
  AVOID: ["⛔ AVOID", "It contains something you are allergic to."],
  CAUTION: ["⚠️ CAUTION", "Possible allergen, or something could not be checked. Read the label."],
  SAFE: ["✅ SAFE", "None of your fully checked allergens were found."],
  UNCONFIRMED: ["🔎 CONFIRM THE TEXT", "Nothing was found in what the camera read. Confirm the text matches the label first."],
};
const PILL = { AVOID: "AVOID", CAUTION: "CAUTION", SAFE: "SAFE", UNCONFIRMED: "CHECK TEXT" };

function showReview(keepText = false) {
  const { result, fromPhoto, confirmed } = current;
  const shown = (s) => (fromPhoto && !confirmed && s === "SAFE" ? "UNCONFIRMED" : s);
  const overall = shown(result.overall);

  const card = $("result-card");
  card.hidden = false;
  card.className = `result ${overall}`;
  card.replaceChildren();
  const big = document.createElement("div"); big.className = "big"; big.textContent = CARD[overall][0];
  const sub = document.createElement("div"); sub.className = "sub"; sub.textContent = CARD[overall][1];
  card.append(big, sub);

  $("confirm-box").hidden = !(fromPhoto && !confirmed);
  const tips = (fromPhoto && result.photo_warnings) || [];
  $("photo-tips").hidden = tips.length === 0;
  $("photo-tips-list").replaceChildren(...tips.map((t) => { const li = document.createElement("li"); li.textContent = t; return li; }));
  $("notes").replaceChildren(...(result.notes || []).map((n) => { const li = document.createElement("li"); li.textContent = n; return li; }));

  const verdicts = [...result.verdicts].sort((a, b) => ORDER[shown(b.status)] - ORDER[shown(a.status)]);
  $("verdicts").replaceChildren(...verdicts.map((v) => {
    const li = document.createElement("li");
    const pill = document.createElement("span"); pill.className = `pill ${shown(v.status)}`; pill.textContent = PILL[shown(v.status)];
    const name = document.createElement("span"); name.className = "name";
    name.textContent = v.name + (v.level === "core" ? "" : " (not fully checked)");
    const why = document.createElement("span"); why.className = "why";
    why.textContent = shown(v.status) === "UNCONFIRMED" ? "Not found in the text the camera read." : v.reasons[0];
    li.append(pill, name, why);
    return li;
  }));

  if (!keepText) $("ing-text").value = result.ingredient_text || result.ocr_text || "";
  $("all-text").textContent = result.ocr_text || "";
  $("all-text-box").hidden = !result.ocr_text;
  $("checked-list").textContent = result.fully_checked && result.fully_checked.length
    ? `Fully checked: ${result.fully_checked.join(", ")}.` : "";
  $("review").hidden = false;
  $("scan-start").hidden = true;
  card.scrollIntoView({ behavior: "smooth", block: "start" });
}

function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = false; }
function hideError() { $("error").hidden = true; }

// ------------------------------------------------------------ start
(async function init() {
  updateCount();
  try {
    const health = await api("/api/health", {}, 90000);
    photoMode = health.photo_ocr || "server";
    catalogue = await api("/api/allergens", {}, 90000);
  } catch (e) {
    showError(`${e.message} (The free server may be waking up: try again in a minute.)`);
  }
  renderProfile();
  showTab(profile.core.length || profile.others.length ? "scan" : "profile");
})();
