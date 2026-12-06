// Barcode camera check: runs the REAL web/app.js in headless Chrome with a FAKE camera and the iPhone reader (ZXing).
// The fake camera shows 3 s of grey (no barcode) and then a barcode: the blank-camera bug of 2026-11-28 only showed when
// the first frames had NO barcode, so a test that starts with the barcode in view passes even with that bug.
// Checks: (1) opened, closed and reopened at once (reader still downloading) -> still reads the number,
//         (2) no camera left running after the read, (3) a second scan reads again.
// Needs: Node 22+, Google Chrome, internet (ZXing comes from jsdelivr, like on the phone), the project venv.
// Run:   node scripts/7_features/barcode_camera_check.mjs        (exit code 1 = a check failed)
import { spawn } from "child_process";
import fs from "fs";
import os from "os";
import path from "path";
import net from "net";

const ROOT = path.resolve(path.dirname(new URL(import.meta.url).pathname), "../..");
const CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const CODE = "5901234123457";                       // a valid EAN-13 (check digit 7)

// ---- fake camera video (.y4m): 30 grey frames, then 30 frames with the barcode, at 10 frames per second
function ean13Bits(code) {
  const L = ["0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111", "0111011", "0110111", "0001011"];
  const R = L.map((c) => [...c].map((b) => (b === "0" ? "1" : "0")).join(""));
  const G = R.map((c) => [...c].reverse().join(""));
  const parity = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"][+code[0]];
  const left = [...code.slice(1, 7)].map((d, i) => (parity[i] === "L" ? L : G)[+d]).join("");
  const right = [...code.slice(7)].map((d) => R[+d]).join("");
  return "101" + left + "01010" + right + "101";
}
function writeY4m(file) {
  const W = 640, H = 480, bits = ean13Bits(CODE), mod = 4, x0 = (W - bits.length * mod) / 2;
  const grey = Buffer.alloc(W * H, 128), bar = Buffer.alloc(W * H, 255), uv = Buffer.alloc(W * H / 2, 128);
  for (let y = 140; y < 340; y++) for (let x = 0; x < bits.length * mod; x++) if (bits[Math.floor(x / mod)] === "1") bar[y * W + x0 + x] = 0;
  const parts = [Buffer.from(`YUV4MPEG2 W${W} H${H} F10:1 Ip A1:1 C420jpeg\n`)];
  for (let f = 0; f < 60; f++) parts.push(Buffer.from("FRAME\n"), f < 30 ? grey : bar, uv);
  fs.writeFileSync(file, Buffer.concat(parts));
}

const freePort = () => new Promise((res) => { const s = net.createServer().listen(0, () => { const p = s.address().port; s.close(() => res(p)); }); });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms, what) {
  for (const t0 = Date.now(); Date.now() - t0 < ms; await sleep(250)) { try { if (await fn()) return; } catch (e) { /* not up yet */ } }
  throw new Error(`timed out: ${what}`);
}

const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "bccheck-"));
const video = path.join(tmp, "aim.y4m");
writeY4m(video);
const [webPort, cdpPort] = [await freePort(), await freePort()];
const server = spawn(path.join(ROOT, ".venv/bin/uvicorn"), ["label_checker.api:app", "--port", String(webPort), "--no-access-log"],
                     { cwd: ROOT, env: { ...process.env, LABEL_CHECKER_OCR: "none" }, stdio: "ignore" });
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${cdpPort}`, `--user-data-dir=${path.join(tmp, "profile")}`,
  "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${video}`, "about:blank"],
  { stdio: "ignore" });
let failed = 0;
const check = (ok, what) => { console.log(`${ok ? "PASS" : "FAIL"}  ${what}`); if (!ok) failed++; };
try {
  await until(async () => (await fetch(`http://127.0.0.1:${webPort}/api/health`)).ok, 60000, "app server");
  let list;
  await until(async () => (list = await (await fetch(`http://127.0.0.1:${cdpPort}/json/list`)).json()).some((t) => t.type === "page"), 30000, "Chrome");
  const ws = new WebSocket(list.find((t) => t.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener("open", r));
  let id = 0; const wait = {};
  ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.id && wait[d.id]) { wait[d.id](d); delete wait[d.id]; } });
  const send = (method, params = {}) => new Promise((res) => { const i = ++id; wait[i] = res; ws.send(JSON.stringify({ id: i, method, params })); });
  const ev = async (e) => (await send("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true })).result?.result?.value;

  await send("Page.enable");             // needed BEFORE adding the script below, or Chrome silently skips it
  await send("Page.addScriptToEvaluateOnNewDocument", { source: "delete window.BarcodeDetector" });   // act like iPhone Safari
  await send("Page.navigate", { url: `http://127.0.0.1:${webPort}/` });
  await until(() => ev(`typeof openBarcode === "function"`), 20000, "page");
  await ev(`window.checkBarcode = (c) => { window.__read = c; }`);     // catch the number; don't ask the database

  let t0 = Date.now();
  await ev(`openBarcode(); closeBarcode(); openBarcode(); 1`);         // second start while the reader is still downloading
  await until(() => ev(`window.__read`), 30000, "first read").catch(() => {});
  const first = await ev(`window.__read`);
  check(first === CODE, `opened, closed, reopened: read ${first} after ${((Date.now() - t0) / 1000).toFixed(1)} s (grey first)`);
  check(await ev(`$("bc-view").hidden && !document.querySelector("video").srcObject`), "camera released after the read");

  await ev(`window.__read = null; 1`);
  t0 = Date.now();
  await ev(`openBarcode(); 1`);
  await until(() => ev(`window.__read`), 30000, "second read").catch(() => {});
  const second = await ev(`window.__read`);
  check(second === CODE, `second scan: read ${second} after ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  ws.close();
} catch (e) {
  check(false, e.message);
} finally {
  chrome.kill(); server.kill();
  await sleep(500);
  fs.rmSync(tmp, { recursive: true, force: true });
}
process.exit(failed ? 1 : 0);
