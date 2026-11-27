// Helper for phone_ocr_batch.py: runs the REAL web/phone_ocr.js in headless Chrome on each photo, per setting.
// Usage: node phone_ocr_batch.mjs <cdp-port> <page-url> <jobs.json> <out.json>
const [port, url, jobsFile, outFile] = process.argv.slice(2);
const fs = await import("fs");
const { variants, files } = JSON.parse(fs.readFileSync(jobsFile, "utf8"));
const list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
const ws = new WebSocket(list.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const wait = {};
ws.addEventListener("message", (m) => {
  const d = JSON.parse(m.data);
  if (d.id && wait[d.id]) { wait[d.id][0](d); delete wait[d.id]; }
  // show the page's own errors (helps when something stalls)
  if (d.method === "Runtime.exceptionThrown") console.error("page error:", d.params.exceptionDetails?.exception?.description || d.params.exceptionDetails?.text);
  if (d.method === "Runtime.consoleAPICalled" && ["error", "warning"].includes(d.params.type))
    console.error("page " + d.params.type + ":", d.params.args.map((x) => x.value ?? x.description).join(" "));
  if (d.method === "Log.entryAdded" && d.params.entry.level === "error") console.error("browser:", d.params.entry.text, d.params.entry.url || "");
});
// if the browser dies (e.g. out of memory), fail loudly instead of waiting forever
ws.addEventListener("close", () => { for (const k in wait) wait[k][1](new Error("browser connection closed")); });
const send = (method, params = {}) => new Promise((res, rej) => { const i = ++id; wait[i] = [res, rej]; ws.send(JSON.stringify({ id: i, method, params })); });
// every call has a time limit (10 min) so a frozen page becomes a clear error (a busy Mac made some photos take 35 s)
const withTimeout = (p, ms = 600000) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error("timed out after " + ms / 1000 + " s")), ms).unref())]);   // unref: don't keep Node alive 10 min after the work
const ev = async (e) => { const r = await withTimeout(send("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true }));
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable");
await send("Page.navigate", { url });
// wait until the page has loaded web/phone_ocr.js (a fixed 2 s wait was sometimes too short)
for (let t = 0; t < 120 && !(await ev(`typeof PhoneOCR !== "undefined"`)); t++) await new Promise((r) => setTimeout(r, 500));
const out = {};
for (const [name, opts] of Object.entries(variants)) {
  out[name] = {};
  console.error(`  ${name}: warming up`);
  await ev(`(async()=>{const b=await (await fetch("/photos/${files[0]}")).blob(); await PhoneOCR.read(b,null,${JSON.stringify(opts)}); return 1})()`); // warm up (not timed)
  console.error(`  ${name}: warm-up done`);
  for (const f of files) {
    out[name][f] = await ev(`(async()=>{const b=await (await fetch("/photos/${f}")).blob(); const t0=performance.now();
      const r=await PhoneOCR.read(b,null,${JSON.stringify(opts)}); return {text:r.text, ms:performance.now()-t0}})()`);
    console.error(`  ${name} ${f} ${(out[name][f].ms / 1000).toFixed(1)} s`);
  }
  console.log(`${name}: done`);
  fs.writeFileSync(outFile, JSON.stringify(out));
}
ws.close();
