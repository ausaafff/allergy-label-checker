/* Label Check: phone front end (plain JavaScript, no build step).
 *
 * Flow: first time -> welcome -> pick allergies -> scan.  Every time after -> straight to scan.
 * - The allergy profile is saved ONLY on this phone (localStorage). No account.
 * - Photos are never saved: read on the phone (Vercel) or in the server's memory (Mac).
 * - A clear photo with none of the allergens is shown green at once (student's decision, 2026-11-25).
 *   A photo that could not be read well gives "Couldn't read the label" + Retake, never a guess.
 * - Diets (vegan, vegetarian = no egg, eggetarian, Jain, halal) can be checked next to allergies; each diet shows
 *   its one-line meaning in the picker, because a diet means different things to different people.
 * - Medicine mode: drug allergies (+ food allergies and diets in the fillers), rules from the 2022 drug allergy
 *   guideline (server: /api/check-medicine). Stricter wording: never "safe to take".
 * - Barcode: the camera reads the barcode (built-in BarcodeDetector where the browser has it, otherwise the free
 *   ZXing library, loaded only when needed: iPhone Safari has no built-in reader). Only the NUMBER goes to the server,
 *   which looks the product up in Open Food Facts.
 */
"use strict";

const STORE_KEY = "allergyProfile.v2";
const OLD_KEY = "allergyProfile.v1";
const $ = (id) => document.getElementById(id);
const ORDER = { AVOID: 0, CAUTION: 1, SAFE: 2 };

let catalogue = { core: [], members: [], presets: [], diets: [], drug_presets: [] };
let profile = loadProfile();     // { core, members, others, diets, drugs: [{name, note}], kind: "food"|"medicine", onboarded }
let photoMode = "server";        // "server" (Mac reads photos) or "phone" (this phone reads them)
let current = null;              // { result, fromPhoto, fromBarcode }
let ready = Promise.resolve();   // resolves when the server's health + catalogue have been loaded

// ------------------------------------------------------------ storage (never crash if blocked)
function loadProfile() {
  const empty = { core: [], members: [], others: [], diets: [], drugs: [], kind: "food", onboarded: false };
  try {
    const p = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (p && Array.isArray(p.core)) return { ...empty, ...p };
    const old = JSON.parse(localStorage.getItem(OLD_KEY) || "null");      // profile from the first version
    if (old && Array.isArray(old.core)) {
      return { core: old.core, members: [], diets: [], drugs: [], kind: "food", others: (old.others || []).map((o) => ({ name: o.name, extra_names: o.extra_names || [] })),
               onboarded: old.core.length + (old.others || []).length > 0 };
    }
  } catch (e) { /* private mode / blocked storage */ }
  return empty;
}
function saveProfile() { try { localStorage.setItem(STORE_KEY, JSON.stringify(profile)); } catch (e) { /* ignore */ } }
const count = () => profile.core.length + profile.members.length + profile.others.length + profile.diets.length +
                    profile.drugs.length;
const drugNames = () => profile.drugs.map((d) => d.name);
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
  if (view === "scan") { renderMyChips(); renderKind(); }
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
  if (!catalogue.core.length) {                     // catalogue still loading (server waking up)
    const msg = document.createElement("p"); msg.className = "muted"; msg.textContent = "Loading…";
    $("core-list").replaceChildren(msg); return;
  }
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
  $("diet-list").replaceChildren(...(catalogue.diets || []).map((d) =>
    chip(d.name, profile.diets.includes(d.key), () => { profile.diets = toggle(profile.diets, d.key); saveProfile(); renderPicker(); })));
  $("diet-desc").replaceChildren(...(catalogue.diets || []).filter((d) => profile.diets.includes(d.key)).map((d) => {
    const li = document.createElement("li");
    const b = document.createElement("b"); b.textContent = `${d.name}: `;
    li.append(b, d.description);
    return li;
  }));
  const hasDrug = (n) => profile.drugs.some((d) => d.name.toLowerCase() === n.toLowerCase());
  $("drug-list").replaceChildren(...(catalogue.drug_presets || []).map((p) => {
    const c = chip(p.name, hasDrug(p.key), () => {
      profile.drugs = hasDrug(p.key) ? profile.drugs.filter((d) => d.name.toLowerCase() !== p.key)
                                     : [...profile.drugs, { name: p.key, label: p.name, note: p.examples }];
      saveProfile(); renderPicker();
    });
    c.title = p.examples;
    return c;
  }));
  const presetKeys = new Set((catalogue.drug_presets || []).map((p) => p.key));
  $("drug-custom").replaceChildren(...profile.drugs.filter((d) => !presetKeys.has(d.name.toLowerCase())).map((d) => {
    const row = document.createElement("div"); row.className = "custom";
    const left = document.createElement("div");
    const name = document.createElement("b"); name.textContent = cap(d.name);
    const note = document.createElement("div"); note.className = "names"; note.textContent = d.note || "";
    left.append(name, note);
    const rm = document.createElement("button"); rm.type = "button"; rm.className = "link-btn"; rm.textContent = "Remove";
    rm.addEventListener("click", () => { profile.drugs = profile.drugs.filter((x) => x !== d); saveProfile(); renderPicker(); });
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

$("drug-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("drug-input");
  const name = input.value.trim();
  input.value = "";
  if (!name || profile.drugs.some((d) => d.name.toLowerCase() === name.toLowerCase())) return;
  let note = "";
  try { note = (await postJSON("/api/drug-allergy", { name }, 30000)).note; } catch (err) { /* offline: plain name */ }
  profile.drugs.push({ name, note });
  saveProfile(); renderPicker();
});

$("start-btn").addEventListener("click", () => show("picker"));
$("edit-btn").addEventListener("click", () => { $("picker-title").textContent = "Your allergies & diet"; show("picker"); });
$("done-btn").addEventListener("click", () => {
  if (!count()) { $("done-btn").textContent = "Pick at least one"; return; }
  profile.onboarded = true; saveProfile(); show("scan");
});

function renderMyChips() {
  const names = [...profile.core.map((k) => (catalogue.core.find((c) => c.key === k) || { name: k }).name),
                 ...profile.members.map(cap), ...profile.others.map((o) => cap(o.name)),
                 ...profile.diets.map((k) => (catalogue.diets.find((d) => d.key === k) || { name: cap(k) }).name),
                 ...profile.drugs.map((d) => d.label || cap(d.name))];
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
  if (on) { $("scan-box").hidden = true; $("result").hidden = true; $("error").hidden = true; $("type-box").hidden = true; }
}

async function scan(file) {
  if (!file) return;
  setBusy(true);
  await ready.catch(() => {});                     // know whether the phone or the server reads photos
  $("busy-msg").textContent = "Reading the label…";
  const slow = setTimeout(() => { $("busy-slow").hidden = false; }, 4000);
  try {
    let result;
    if (photoMode === "phone") {
      const { text, tips } = await PhoneOCR.read(file, () => {});
      $("busy-msg").textContent = "Checking ingredients…";
      result = await postJSON(isMed() ? "/api/check-medicine" : "/api/check-text",
        { text, allergies: payload(), diets: profile.diets, drug_allergies: drugNames(), from_photo: true }, 60000);
      result.photo_warnings = tips;
    } else {
      const form = new FormData();
      form.append("photo", await shrink(file), "label.jpg");
      form.append("allergies", JSON.stringify(payload()));
      form.append("diets", JSON.stringify(profile.diets));
      form.append("drug_allergies", JSON.stringify(drugNames()));
      form.append("kind", isMed() ? "medicine" : "food");
      result = await api("/api/check-photo", { method: "POST", body: form }, 240000);
    }
    current = { result, fromPhoto: true };
    render();
    if (share.code && !isMed()) showShare(file, result);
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

async function checkTyped() {
  const text = $("ing-text").value.trim();
  if (!text) { $("ing-text").focus(); return; }
  const btn = $("type-check");
  btn.disabled = true; btn.textContent = "Checking…";
  try {
    const result = await postJSON(isMed() ? "/api/check-medicine" : "/api/check-text",
      { text, allergies: payload(), diets: profile.diets, drug_allergies: drugNames(), from_photo: false }, 60000);
    current = { result, fromPhoto: false };
    $("type-box").hidden = true;
    render();
  } catch (e) { showError(e.message); }
  finally { btn.disabled = false; btn.textContent = "Check"; }
}
$("type-check").addEventListener("click", checkTyped);
$("type-btn").addEventListener("click", () => {
  $("scan-box").hidden = true; $("result").hidden = true; $("error").hidden = true;
  $("type-box").hidden = false; $("ing-text").value = ""; $("ing-text").focus();
});
$("type-cancel").addEventListener("click", () => { $("type-box").hidden = true; $("scan-box").hidden = false; });
$("again-btn").addEventListener("click", () => {
  endShare();
  current = null; $("result").hidden = true; $("scan-box").hidden = false; $("error").hidden = true;
  window.scrollTo({ top: 0, behavior: "smooth" });
});
$("retake-btn").addEventListener("click", () => $("cam-input").click());
$("label-instead-btn").addEventListener("click", () => {
  const r = current && current.result;
  if (SHARE_ON && r && r.barcode) share = { code: r.barcode, found: !!r.found, file: null };   // offer to add it after the photo
  $("cam-input").click();
});

// ------------------------------------------------------------ giving back to Open Food Facts (student's choice B)
// Photo + checked text go from the PHONE straight to Open Food Facts with the user's own login (typed each time,
// never saved). Our server never sees them. OFF requires apps to test on the staging server first.
const OFF_WRITE = "https://world.openfoodfacts.net";   // STAGING (test copy). Real database only after the student says so.
// shown to everyone only once uploads go to the real database; until then only with ?offtest in the address
const SHARE_ON = OFF_WRITE.endsWith(".org") || new URLSearchParams(location.search).has("offtest");
let share = { code: null, found: false, file: null };

function endShare() {
  share = { code: null, found: false, file: null };
  $("share").hidden = true; $("share-pass").value = "";
}

function showShare(file, result) {
  share.file = file;
  $("share-code").textContent = share.code;
  $("share-text").value = (result.ingredient_text || result.ocr_text || "").trim();
  $("share-ok").checked = false; $("share-pass").value = ""; $("share-msg").textContent = "";
  $("share-send").disabled = false;
  $("share-signup").href = OFF_WRITE + "/cgi/user.pl";
  $("share").hidden = false;
}

function appUuid() {        // random id per phone, as OFF asks (lets moderators block one bad user, not the whole app)
  try {
    let id = localStorage.getItem("offAppUuid");
    if (!id) { id = crypto.randomUUID(); localStorage.setItem("offAppUuid", id); }
    return id;
  } catch (e) { return "no-storage"; }
}

async function offPost(path, fields) {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, ...(Array.isArray(v) ? v : [v]));
  const headers = OFF_WRITE.endsWith(".net") ? { Authorization: "Basic " + btoa("off:off") } : {};   // staging gate
  const r = await fetch(OFF_WRITE + path, { method: "POST", body: form, headers, credentials: "omit" });
  if (!r.ok) throw new Error(`Open Food Facts answered ${r.status}. Try again later.`);
  return r.json();
}

async function sendShare() {
  const text = $("share-text").value.trim(), user = $("share-user").value.trim(), pass = $("share-pass").value;
  const msg = (t) => { $("share-msg").textContent = t; };
  if (text.length < 3) return msg("Add the ingredient text first.");
  if (!$("share-ok").checked) return msg("Please tick the box to agree that the photo and text become public.");
  if (!user || !pass) return msg("Enter your Open Food Facts username and password.");
  const login = { code: share.code, user_id: user, password: pass, app_name: "AllergyLabelChecker",
                  app_version: "1.0", app_uuid: appUuid() };
  $("share-send").disabled = true;
  try {
    msg("Sending the photo…");
    const img = await offPost("/cgi/product_image_upload.pl", { ...login, imagefield: "ingredients_en",
      imgupload_ingredients_en: [await shrink(share.file), "ingredients.jpg"] });
    if (img.status !== "status ok" && !/already/i.test(JSON.stringify(img))) {
      throw new Error("Open Food Facts did not accept the photo" + (img.error ? `: ${img.error}` : "") +
                      ". Check your username and password.");
    }
    msg("Sending the ingredient text…");
    const txt = await offPost("/cgi/product_jqm2.pl", { ...login, ingredients_text_en: text,
                                                         ...(share.found ? {} : { lang: "en" }) });
    if (txt.status !== 1) throw new Error("Open Food Facts did not save the text" +
                                          (txt.status_verbose ? `: ${txt.status_verbose}` : "") + ".");
    const link = document.createElement("a");
    link.href = `${OFF_WRITE}/product/${share.code}`; link.target = "_blank"; link.rel = "noopener"; link.textContent = "See it";
    $("share-msg").replaceChildren("Thank you! Sent to Open Food Facts. Volunteers may check it before everyone sees it. ", link);
    share.file = null;                             // photo no longer kept by the page
  } catch (e) {
    msg(e.message || "Sending failed. Check your internet connection.");
    $("share-send").disabled = false;
  } finally {
    $("share-pass").value = "";                    // password never kept
  }
}
$("share-send").addEventListener("click", sendShare);

// ------------------------------------------------------------ food / medicine switch
const isMed = () => profile.kind === "medicine";
function renderKind() {
  $("kind-food").setAttribute("aria-pressed", String(!isMed()));
  $("kind-med").setAttribute("aria-pressed", String(isMed()));
  $("scan-label").textContent = isMed() ? "Scan medicine label" : "Scan ingredients";
  $("barcode-btn").hidden = isMed();                     // the food database has no medicines
  $("tip-3").textContent = isMed() ? 'Include "Each tablet contains" and the excipients (fillers) list'
                                   : 'Include the "may contain" line';
  $("ing-text").placeholder = isMed() ? "e.g. Each tablet contains: Paracetamol IP 650 mg. Excipients: ..." : "";
}
$("kind-food").addEventListener("click", () => { profile.kind = "food"; saveProfile(); renderKind(); });
$("kind-med").addEventListener("click", () => { profile.kind = "medicine"; saveProfile(); renderKind(); });

// ------------------------------------------------------------ barcode
const ZXING_URL = "https://cdn.jsdelivr.net/npm/@zxing/browser@0.2.1/umd/zxing-browser.min.js";
const ZXING_SRI = "sha384-HRtzk9lZgkbSgvUyQrnfC/GxiXZgwaNyD7hC9wcXlsBpDhkS80ISl73juef2FRuf";   // refuse a changed CDN copy
let bcStop = null;                 // stops the camera
// default camera size is often 640x480: too small for a barcode on a pack (student's iPhone could not scan)
const CAMERA = { facingMode: "environment", width: { ideal: 1920 }, height: { ideal: 1080 } };

// Same check as the server: right length and correct last (check) digit, so camera misreads are skipped.
function validBarcode(code) {
  if (!/^(\d{8}|\d{12,14})$/.test(code) || /^0+$/.test(code)) return false;
  const d = [...code].map(Number), check = d.pop();
  const total = d.reverse().reduce((s, x, i) => s + x * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (total % 10)) % 10 === check;
}

function loadScript(src, integrity) {
  return new Promise((res, rej) => {
    if ([...document.scripts].some((s) => s.src === src)) return res();
    const s = document.createElement("script");
    s.src = src; s.integrity = integrity; s.crossOrigin = "anonymous"; s.onload = res; s.onerror = () => rej(new Error("load"));
    document.head.append(s);
  });
}

let bcSession = 0;                 // each opening of the scanner; an older one that finishes starting late stops itself

// ?camdebug in the address: show what the camera does, on screen (to debug real iPhones we can't test here)
const CAM_DEBUG = new URLSearchParams(location.search).has("camdebug");
const camT0 = Date.now();
function camLog(m) {
  if (!CAM_DEBUG) return;
  let box = $("bc-debug");
  if (!box) {
    box = document.createElement("pre"); box.id = "bc-debug";
    box.style.cssText = "position:absolute;left:8px;right:8px;top:8px;max-height:40%;overflow:auto;z-index:9;margin:0;" +
      "background:rgba(0,0,0,.7);color:#9f9;font:11px/1.3 monospace;padding:6px;border-radius:8px;white-space:pre-wrap";
    $("bc-view").append(box);
  }
  box.textContent = `${((Date.now() - camT0) / 1000).toFixed(1)}s ${m}\n` + box.textContent;
}
// A NEW <video> for every camera start: the old ZXing reader cleans up its element a moment AFTER stop(), and on a
// shared element that blanked the new camera ("picture for a second, then blank" on the student's iPhone).
function freshVideo() {
  const old = $("bc-video"), v = old.cloneNode(false);
  v.muted = true; v.playsInline = true;
  old.replaceWith(v);
  if (CAM_DEBUG) ["loadedmetadata", "playing", "pause", "emptied", "suspend", "stalled", "ended", "waiting"].forEach((e) =>
    v.addEventListener(e, () => camLog(`video ${e} ${v.videoWidth}x${v.videoHeight}`)));
  return v;
}
if (CAM_DEBUG) {
  document.addEventListener("visibilitychange", () => camLog(`visibility ${document.visibilityState}`));
  window.addEventListener("pagehide", () => camLog("pagehide"));
}
function watchTracks(video, session) {
  const st = video.srcObject;
  if (!CAM_DEBUG || !st) return;
  st.getVideoTracks().forEach((t) => {
    const s = t.getSettings ? t.getSettings() : {};
    camLog(`session ${session} track ${t.readyState} ${s.width}x${s.height} muted=${t.muted}`);
    t.addEventListener("mute", () => camLog(`track MUTED (session ${session})`));
    t.addEventListener("unmute", () => camLog(`track unmuted (session ${session})`));
    t.addEventListener("ended", () => camLog(`track ENDED (session ${session})`));
  });
}

async function startCamera(video, constraints, found, session) {   // video: a freshVideo()
  camLog(`start session ${session} ${JSON.stringify(constraints)}`);
  let stop;
  const formats = "BarcodeDetector" in window ? await BarcodeDetector.getSupportedFormats() : [];
  if (formats.includes("ean_13")) {                           // built-in reader (e.g. Chrome on Android)
    const stream = await navigator.mediaDevices.getUserMedia({ video: constraints, audio: false });
    video.srcObject = stream; await video.play();
    const det = new BarcodeDetector({ formats: ["ean_13", "ean_8", "upc_a", "upc_e"].filter((f) => formats.includes(f)) });
    const timer = setInterval(async () => {
      try { (await det.detect(video)).forEach((b) => found(b.rawValue)); } catch (e) { /* frame not ready */ }
    }, 250);
    stop = () => { clearInterval(timer); stream.getTracks().forEach((t) => t.stop()); };
  } else {                                                    // iPhone Safari etc.: ZXing library
    await loadScript(ZXING_URL, ZXING_SRI);
    if (session !== bcSession) return;                        // closed while loading
    // food barcodes are 1D (EAN/UPC): the 1D-only reader. NO hints map: passing Map([[3, true]]) made ZXing throw on the
    // first frame WITHOUT a barcode and stop the camera (student's iPhone: picture for a second, then blank).
    const reader = new ZXingBrowser.BrowserMultiFormatOneDReader(undefined, { delayBetweenScanAttempts: 100 });
    const controls = await reader.decodeFromConstraints({ video: constraints, audio: false }, video,
      (result) => { if (result) found(result.getText()); });
    stop = () => controls.stop();
  }
  watchTracks(video, session);
  if (session !== bcSession) { camLog(`late start ${session} stopped`); stop(); return; }   // release only THIS camera
  bcStop = () => { stop(); video.srcObject = null; };
}

async function openBarcode() {
  closeCamera();                                              // never two camera streams (iPhone shows black)
  let session = ++bcSession;
  $("bc-view").hidden = false; $("bc-input").value = "";
  $("bc-msg").textContent = "Starting the camera…";
  let video = freshVideo();
  let done = false;
  const found = (code) => {
    if (done || !validBarcode(code)) return;     // misread: keep scanning
    done = true; closeBarcode(); checkBarcode(code);
  };
  const live = () => session === bcSession && !done && !$("bc-view").hidden;
  const fail = (e) => {
    if (session !== bcSession) return;
    $("bc-msg").textContent = e && e.message === "load"
      ? "Could not load the barcode reader. Type the number below."
      : "Camera not available. Type the number printed under the barcode.";
  };
  // black screen guard (runs even if starting hangs): no picture after 4 s -> restart once with default size
  setTimeout(() => {
    if (!live() || video.videoWidth > 0) return;
    camLog("no picture after 4 s: restart");
    closeCamera();
    if (video.srcObject) { video.srcObject.getTracks().forEach((t) => t.stop()); video.srcObject = null; }
    session = ++bcSession;                                    // the hung start stops itself if it ever finishes
    video = freshVideo();
    startCamera(video, { facingMode: "environment" }, found, session).catch(fail);
    setTimeout(() => { if (live() && !video.videoWidth) $("bc-msg").textContent =
      "The camera didn't start. Close the scanner and try again, or type the number below."; }, 4000);
  }, 4000);
  setTimeout(() => { if (live() && video.videoWidth) $("bc-msg").textContent =
    "Hold the barcode flat, about a hand's length away, in good light. Or type the number below."; }, 9000);
  try {
    await startCamera(video, CAMERA, found, session);
    if (live()) $("bc-msg").textContent = "Point the camera at the barcode";
  } catch (e) { fail(e); }
}

function closeCamera() {
  if (bcStop) camLog("closeCamera");
  if (bcStop) { try { bcStop(); } catch (e) { /* already stopped */ } bcStop = null; }
}

function closeBarcode() {
  camLog("closeBarcode");
  bcSession++;                                                // a camera still starting will stop itself
  closeCamera();
  $("bc-view").hidden = true;
}

// iPhone pauses the camera when you switch tab/app and shows black on return: start it fresh when you come BACK.
// (Closing it on 'hidden' was wrong: the student's iPhone showed the picture for a second, then blank.)
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !$("bc-view").hidden) { camLog("back on page: restart camera"); openBarcode(); }
});

async function checkBarcode(code) {
  endShare();
  setBusy(true);
  $("busy-msg").textContent = "Looking up the product…";
  await ready.catch(() => {});
  try {
    const result = await postJSON("/api/check-barcode", { barcode: code, allergies: payload(), diets: profile.diets }, 60000);
    current = { result, fromPhoto: false, fromBarcode: true };
    render();
  } catch (e) { showError(e.message); }
  finally { setBusy(false); }
}

$("barcode-btn").addEventListener("click", openBarcode);
$("bc-cancel").addEventListener("click", closeBarcode);
$("bc-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const code = $("bc-input").value.replace(/\D/g, "");
  if (!validBarcode(code)) { $("bc-msg").textContent = "That number doesn't look right. Check the digits under the barcode."; return; }
  closeBarcode(); checkBarcode(code);
});

// ------------------------------------------------------------ result
function render() {
  $("share").hidden = true;
  const { result, fromPhoto, fromBarcode } = current;
  const unreadable = fromPhoto && (result.notes || []).length > 0 && result.overall !== "AVOID";
  const notChecked = fromBarcode && result.checkable === false;
  const verdicts = result.verdicts || [];
  const names = (s) => verdicts.filter((v) => v.status === s).map((v) => v.name);
  // red card: "Contains Peanut · Not vegan" (allergies are 'contained', diets are 'not followed')
  const avoidText = () => {
    const al = verdicts.filter((v) => v.status === "AVOID" && v.level !== "diet").map((v) => v.name);
    const di = verdicts.filter((v) => v.status === "AVOID" && v.level === "diet").map((v) => `Not ${v.name === "Jain" || v.name === "Halal" ? v.name : v.name.toLowerCase()}`);
    return [al.length ? `Contains ${al.join(", ")}` : "", ...di].filter(Boolean).join(" · ");
  };
  const medicine = result.kind === "medicine";
  const hasDiet = verdicts.some((v) => v.level === "diet");
  const hasAllergy = verdicts.some((v) => v.level !== "diet");

  // product name + where the data came from (barcode), or what the medicine contains
  $("product").hidden = !((fromBarcode && result.product) || (medicine && result.medicine));
  if (medicine && result.medicine) {
    const m = result.medicine;
    $("product-name").textContent = m.actives.length ? `Contains: ${m.actives.map(cap).join(", ")}` : "Medicine not recognised";
    $("product-src").textContent = m.fillers_listed ? "Fillers (excipients) listed on the label" : "Fillers (excipients) not listed";
  }
  if (fromBarcode && result.product) {
    const pr = result.product;
    $("product-name").textContent = [pr.name, pr.brand].filter(Boolean).join(" · ") || `Barcode ${pr.barcode}`;
    const link = document.createElement("a");
    link.href = pr.url; link.target = "_blank"; link.rel = "noopener"; link.textContent = "View";
    $("product-src").replaceChildren(
      `From the Open Food Facts database${pr.last_modified ? `, updated ${pr.last_modified}` : ""} · `, link);
  }

  // green ONLY when the server explicitly said SAFE; anything unexpected is treated as CAUTION
  if (!["AVOID", "CAUTION", "SAFE"].includes(result.overall)) result.overall = "CAUTION";
  const medCard = medicine && !unreadable && {
    AVOID: ["AVOID", "⛔", "Don't take this", "Ask your doctor first · " + names("AVOID").join(", ")],
    CAUTION: ["CAUTION", "⚠️", "Ask first", `Check with your doctor or pharmacist: ${names("CAUTION").join(", ")}`],
    SAFE: ["SAFE", "✅", "None of your allergies found", "Still ask your pharmacist if you are unsure"],
  }[result.overall];
  const card = medCard ? medCard : notChecked
    ? ["UNREAD", "📦", result.found ? "Can't check this one" : "Product not found", result.message]
    : unreadable
    ? ["UNREAD", "📷", "Couldn't read the label", "Take the photo again: closer, straight and without glare."]
    : result.overall === "AVOID"
      ? ["AVOID", "⛔", "Don't eat this", avoidText()]
      : result.overall === "CAUTION"
        ? ["CAUTION", "⚠️", "Be careful", `Check: ${names("CAUTION").join(", ")}`]
        : ["SAFE", "✅", "Looks safe", (hasDiet && hasAllergy ? "Nothing against your allergies or diet"
                                       : hasDiet ? "Nothing against your diet" : "None of your allergens")
                                      + (fromBarcode ? " in the database list" : " was found").replace("allergens was", "allergens were")];
  $("card").className = `card ${card[0]}`;
  $("card-icon").textContent = card[1]; $("card-title").textContent = card[2]; $("card-sub").textContent = card[3];

  // photo tips only when the photo was hard to read
  const tips = unreadable ? ((fromPhoto && result.photo_warnings) || []) : fromBarcode ? (result.notes || []) : [];
  $("photo-notes").hidden = tips.length === 0;
  $("photo-notes").replaceChildren(...tips.map((n) => { const p = document.createElement("p"); p.textContent = n; return p; }));

  $("rows").hidden = unreadable || notChecked;
  const rows = [...(result.verdicts || [])].sort((a, b) => ORDER[a.status] - ORDER[b.status]);
  $("rows").replaceChildren(...rows.map((v) => {
    const li = document.createElement("li");
    const btn = document.createElement("button"); btn.type = "button"; btn.className = "row-btn";
    const dot = document.createElement("span"); dot.className = `dot ${v.status}`;
    const mid = document.createElement("span");
    const name = document.createElement("span"); name.className = "row-name"; name.textContent = v.name;
    const ev = document.createElement("span"); ev.className = "row-ev"; ev.textContent = v.evidence || "";
    mid.append(name, ev);
    const pill = document.createElement("span"); pill.className = `row-status ${v.status}`;
    pill.textContent = medicine ? { AVOID: "Don't take", CAUTION: "Ask first", SAFE: "OK" }[v.status]
                                : { AVOID: "Avoid", CAUTION: "Careful", SAFE: "OK" }[v.status];
    btn.append(dot, mid, pill);
    const why = document.createElement("div"); why.className = "why"; why.hidden = true; why.textContent = v.reasons[0];
    btn.addEventListener("click", () => { why.hidden = !why.hidden; });
    li.append(btn, why);
    return li;
  }));

  $("retake-btn").hidden = !(unreadable && fromPhoto);
  $("med-note").hidden = !medicine;
  $("med-note").textContent = medicine ? result.disclaimer : "";
  $("label-instead-btn").hidden = !notChecked;
  $("again-btn").hidden = unreadable && fromPhoto;
  $("again-btn").textContent = fromBarcode ? "Scan another product" : "📷 Scan another label";
  $("scan-box").hidden = true;
  $("result").hidden = false;
}

function showError(msg) { const e = $("error"); e.textContent = msg; e.hidden = false; $("scan-box").hidden = false; }

$("about-btn").addEventListener("click", () => { const d = $("about"); d.showModal ? d.showModal() : d.setAttribute("open", ""); });

// ------------------------------------------------------------ start
(async function init() {
  // Show the right screen IMMEDIATELY from what is saved on the phone (the server may need a few seconds to wake up),
  // then load the allergy catalogue in the background.
  show(!profile.onboarded || !count() ? "welcome" : "scan");
  try {
    ready = Promise.all([api("/api/health"), api("/api/allergens")]);
    const [health, cat] = await ready;
    photoMode = health.photo_ocr || "server";
    catalogue = cat;
    // move foods saved as "other" by the first version (e.g. cashew) into "specific foods"
    const memberNames = new Set(catalogue.members.map((m) => m.name));
    const moved = profile.others.filter((o) => memberNames.has(o.name.toLowerCase()));
    if (moved.length) {
      profile.members = [...new Set([...profile.members, ...moved.map((o) => o.name.toLowerCase())])];
      profile.others = profile.others.filter((o) => !memberNames.has(o.name.toLowerCase()));
      saveProfile();
    }
    if (!$("view-picker").hidden) renderPicker();
    if (!$("view-scan").hidden) renderMyChips();
  } catch (e) { /* the app still works; a scan will show the connection error */ }
})();
