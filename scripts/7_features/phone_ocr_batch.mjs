// Helper for phone_ocr_batch.py: runs the REAL web/phone_ocr.js in headless Chrome on each photo, per setting.
// Usage: node phone_ocr_batch.mjs <cdp-port> <page-url> <jobs.json> <out.json>
const [port, url, jobsFile, outFile] = process.argv.slice(2);
const fs = await import("fs");
const { variants, files } = JSON.parse(fs.readFileSync(jobsFile, "utf8"));
const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(list.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const wait = {};
ws.addEventListener("message", (m) => { const d = JSON.parse(m.data); if (d.id && wait[d.id]) { wait[d.id](d); delete wait[d.id]; } });
const send = (method, params = {}) => new Promise((r) => { const i = ++id; wait[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async (e) => { const r = await send("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send("Page.enable");
await send("Page.navigate", { url });
// wait until the page has loaded web/phone_ocr.js (a fixed 2 s wait was sometimes too short)
for (let t = 0; t < 120 && !(await ev(`typeof PhoneOCR !== "undefined"`)); t++) await new Promise((r) => setTimeout(r, 500));
const out = {};
for (const [name, opts] of Object.entries(variants)) {
  out[name] = {};
  await ev(`(async()=>{const b=await (await fetch("/photos/${files[0]}")).blob(); await PhoneOCR.read(b,null,${JSON.stringify(opts)}); return 1})()`); // warm up (not timed)
  for (const f of files) {
    out[name][f] = await ev(`(async()=>{const b=await (await fetch("/photos/${f}")).blob(); const t0=performance.now();
      const r=await PhoneOCR.read(b,null,${JSON.stringify(opts)}); return {text:r.text, ms:performance.now()-t0}})()`);
  }
  console.log(`${name}: done`);
  fs.writeFileSync(outFile, JSON.stringify(out));
}
ws.close();
