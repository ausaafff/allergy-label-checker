/* Reading a photo ON THE PHONE (used when the server cannot read photos, e.g. on Vercel).
 *
 * Mirrors the Python version (src/label_checker/ocr.py + quality.py):
 *   1. turn the photo the right way up (camera rotation info) and resize (width >= 1600, longest side <= 3200),
 *   2. "soft grey" clean-up: grey + stretch contrast (ignore 1% darkest/brightest) + flip white-on-dark text,
 *   3. Tesseract.js (the same Tesseract engine, compiled to run in the browser), page mode 6,
 *   4. if few common food words were read: try 90/270/180 degrees on a SMALL copy, re-read once at the best angle,
 *   5. photo-quality tips (blur, dark, glare, small) with the same cut-offs as the Python version.
 * The photo never leaves the phone; only the text is sent to the checker.
 *
 * read(file, onProgress, options) takes optional settings so different set-ups can be MEASURED on the validation
 * photos (scripts/7_features/phone_ocr_batch.py). DEFAULTS below are what the app uses.
 */
"use strict";

const PhoneOCR = (() => {
  // Tesseract.js 5.1.1 code is hosted with the page (web/vendor/tesseract/): no CDN code ever sees the photo
  const VENDOR = new URL("/static/vendor/tesseract/", location.href).href;
  const TESSERACT_URL = VENDOR + "tesseract.min.js";
  const READABLE_FOOD_WORDS = 15;
  // psm "6" (one block of text) is kept. Phase 7, Part 3: psm "4" looked better on the 40 VALIDATION photos
  // (allergen recall 65.4% -> 76.9%) but NOT on the 200 TEST photos (85.9% vs 85.4%, false SAFE 6.7% vs 7.9%;
  // only faster). Student chose safety: back to psm 6 (reports/phone_ocr_tuning.csv, reports/phone_ocr_test.csv).
  const DEFAULTS = { psm: "6", extraPsm: null, prep: "soft", minWidth: 1600, maxSide: 3200, oem: 1 };
  const workers = {};            // one Tesseract worker per engine mode (oem)
  let foodWords = null;

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      if (window.Tesseract) return resolve();
      const s = document.createElement("script");
      s.src = src; s.onload = resolve; s.onerror = () => reject(new Error("Could not load the text reader. Check your internet connection."));
      document.head.appendChild(s);
    });
  }

  async function getWorker(onProgress, oem = 1) {
    if (!workers[oem]) {
      workers[oem] = (async () => {
        await loadScript(TESSERACT_URL);
        return await Tesseract.createWorker("eng", oem, {
          workerPath: VENDOR + "worker.min.js", corePath: VENDOR,     // corePath folder: picks the SIMD engine if supported
          logger: (m) => onProgress && m.status && onProgress(m.status, m.progress || 0),
        });
      })().catch((e) => { delete workers[oem]; throw e; });
    }
    return workers[oem];
  }

  async function recognize(worker, canvas, psm) {
    await worker.setParameters({ tessedit_pageseg_mode: String(psm) });
    return (await worker.recognize(canvas)).data.text;
  }

  async function getFoodWords() {
    if (!foodWords) {
      const r = await fetch("/static/food_words.json");
      if (!r.ok) throw new Error("Could not load the word list. Check your internet connection.");
      foodWords = new Set(await r.json());
    }
    return foodWords;
  }

  function foodWordScore(text, words) {
    return (text.toLowerCase().match(/[a-z]{3,}/g) || []).filter((w) => words.has(w)).length;
  }

  // ---------- image helpers (canvas) ----------
  function toCanvas(source, w, h, angle = 0) {
    const c = document.createElement("canvas");
    const turned = angle === 90 || angle === 270;
    c.width = turned ? h : w; c.height = turned ? w : h;
    const g = c.getContext("2d", { willReadFrequently: true });
    g.translate(c.width / 2, c.height / 2);
    g.rotate((angle * Math.PI) / 180);
    g.drawImage(source, -w / 2, -h / 2, w, h);
    return c;
  }

  function softGray(canvas) {
    // grey + contrast stretch (1% cut-off) + invert dark backgrounds, in place
    const g = canvas.getContext("2d", { willReadFrequently: true });
    const img = g.getImageData(0, 0, canvas.width, canvas.height);
    const d = img.data, n = d.length / 4, gray = new Uint8ClampedArray(n), hist = new Uint32Array(256);
    for (let i = 0; i < n; i++) {
      const v = Math.round(0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2]);
      gray[i] = v; hist[v]++;
    }
    let lo = 0, hi = 255, acc = 0;
    while (lo < 255 && (acc += hist[lo]) < n * 0.01) lo++;
    acc = 0;
    while (hi > 0 && (acc += hist[hi]) < n * 0.01) hi--;
    const span = Math.max(hi - lo, 1);
    let below = 0, median = 0;
    for (let v = 0; v < 256; v++) { below += hist[v]; if (below >= n / 2) { median = Math.min(255, Math.max(0, Math.round(((v - lo) * 255) / span))); break; } }
    const invert = median < 110;
    for (let i = 0; i < n; i++) {
      let v = ((gray[i] - lo) * 255) / span;
      v = Math.min(255, Math.max(0, v));
      if (invert) v = 255 - v;
      d[4 * i] = d[4 * i + 1] = d[4 * i + 2] = v;
    }
    g.putImageData(img, 0, 0);
    return canvas;
  }

  function sizeFor(w, h, minWidth = 1600, maxSide = 3200) {      // same rule as Python _resize
    let scale = 1;
    if (w < minWidth) scale = minWidth / w;
    if (Math.max(w, h) * scale > maxSide) scale = maxSide / Math.max(w, h);
    return [Math.round(w * scale), Math.round(h * scale)];
  }

  // Black-and-white with a LOCAL threshold (Sauvola): each pixel is compared with the brightness of its
  // neighbourhood, so shadows and uneven light do not wipe out text. Runs after softGray. (Measured: worse.)
  function sauvola(canvas, k = 0.2, win = 31) {
    const g = canvas.getContext("2d", { willReadFrequently: true });
    const W = canvas.width, H = canvas.height, img = g.getImageData(0, 0, W, H), d = img.data;
    const S = new Float64Array((W + 1) * (H + 1)), S2 = new Float64Array((W + 1) * (H + 1));
    for (let y = 0; y < H; y++) {
      let row = 0, row2 = 0;
      for (let x = 0; x < W; x++) {
        const v = d[4 * (y * W + x)]; row += v; row2 += v * v;
        S[(y + 1) * (W + 1) + x + 1] = S[y * (W + 1) + x + 1] + row;
        S2[(y + 1) * (W + 1) + x + 1] = S2[y * (W + 1) + x + 1] + row2;
      }
    }
    const r = win >> 1;
    for (let y = 0; y < H; y++) {
      const y0 = Math.max(0, y - r), y1 = Math.min(H, y + r + 1);
      for (let x = 0; x < W; x++) {
        const x0 = Math.max(0, x - r), x1 = Math.min(W, x + r + 1), n = (x1 - x0) * (y1 - y0);
        const a = y1 * (W + 1), b = y0 * (W + 1);
        const sum = S[a + x1] - S[b + x1] - S[a + x0] + S[b + x0];
        const sum2 = S2[a + x1] - S2[b + x1] - S2[a + x0] + S2[b + x0];
        const mean = sum / n, sd = Math.sqrt(Math.max(0, sum2 / n - mean * mean));
        const i = 4 * (y * W + x), v = d[i] > mean * (1 + k * (sd / 128 - 1)) ? 255 : 0;
        d[i] = d[i + 1] = d[i + 2] = v;
      }
    }
    g.putImageData(img, 0, 0);
    return canvas;
  }

  // Unsharp mask: makes letter edges crisper (amount 0.6, 3x3 blur).
  function sharpen(canvas, amount = 0.6) {
    const g = canvas.getContext("2d", { willReadFrequently: true });
    const W = canvas.width, H = canvas.height, img = g.getImageData(0, 0, W, H), d = img.data;
    const src = new Float32Array(W * H);
    for (let i = 0; i < W * H; i++) src[i] = d[4 * i];
    for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
      const i = y * W + x;
      const blur = (src[i - W - 1] + src[i - W] + src[i - W + 1] + src[i - 1] + src[i] + src[i + 1] +
                    src[i + W - 1] + src[i + W] + src[i + W + 1]) / 9;
      const v = Math.min(255, Math.max(0, src[i] + amount * (src[i] - blur)));
      d[4 * i] = d[4 * i + 1] = d[4 * i + 2] = v;
    }
    g.putImageData(img, 0, 0);
    return canvas;
  }

  // iPhone Safari has a fixed total canvas memory: give each canvas back as soon as it is read
  function free(canvas) { canvas.width = canvas.height = 0; }

  function prepare(canvas, prep) {
    softGray(canvas);
    if (prep === "sauvola") sauvola(canvas);
    if (prep === "sharpen") sharpen(canvas);
    return canvas;
  }

  // ---------- photo-quality tips (same cut-offs as src/label_checker/quality.py) ----------
  function qualityTips(bitmap) {
    const scale = Math.min(1, 1000 / Math.max(bitmap.width, bitmap.height));
    const w = Math.max(3, Math.round(bitmap.width * scale)), h = Math.max(3, Math.round(bitmap.height * scale));
    const c = toCanvas(bitmap, w, h), d = c.getContext("2d").getImageData(0, 0, w, h).data;
    free(c);
    const a = new Float32Array(w * h);
    let sum = 0, white = 0;
    for (let i = 0; i < w * h; i++) {
      const v = 0.299 * d[4 * i] + 0.587 * d[4 * i + 1] + 0.114 * d[4 * i + 2];
      a[i] = v; sum += v; if (v >= 250) white++;
    }
    let ls = 0, ls2 = 0, cnt = 0;
    for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) {
      const i = y * w + x;
      const lap = -4 * a[i] + a[i - w] + a[i + w] + a[i - 1] + a[i + 1];
      ls += lap; ls2 += lap * lap; cnt++;
    }
    const sharpness = ls2 / cnt - (ls / cnt) ** 2, brightness = sum / (w * h), glare = white / (w * h);
    const tips = [];
    if (Math.min(bitmap.width, bitmap.height) < 400) tips.push("The image is very small (low resolution). Use the camera instead of a screenshot or web image.");
    if (sharpness < 10) tips.push("The photo looks blurry. Hold the phone still and tap the screen to focus on the text.");
    if (brightness < 80) tips.push("The photo is too dark. Move to better light.");
    if (glare > 0.05) tips.push("Possible glare or a very bright white area. If light reflects on the pack, tilt it or move away from direct light.");
    return tips;
  }

  // ---------- main ----------
  async function read(file, onProgress, options = {}) {
    const o = { ...DEFAULTS, ...options };
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    try {
      const tips = qualityTips(bitmap);
      const [words, worker] = await Promise.all([getFoodWords(), getWorker(onProgress, o.oem)]);
      const [W, H] = sizeFor(bitmap.width, bitmap.height, o.minWidth, o.maxSide);
      onProgress && onProgress("reading the label", 0);
      const readAt = async (angle) => {
        const canvas = prepare(toCanvas(bitmap, W, H, angle), o.prep);
        try {
          let t = await recognize(worker, canvas, o.psm);
          if (o.extraPsm) t += "\n" + (await recognize(worker, canvas, o.extraPsm));   // 2nd reading, joined
          return t;
        } finally { free(canvas); }
      };
      let text = await readAt(0);
      let score = foodWordScore(text, words);
      if (score < READABLE_FOOD_WORDS) {               // maybe sideways or upside down: choose angle on a small copy
        onProgress && onProgress("checking if the photo is sideways", 0);
        const s = Math.min(1, 1200 / Math.max(bitmap.width, bitmap.height));
        const sw = Math.round(bitmap.width * s), sh = Math.round(bitmap.height * s);
        const smallScore = async (angle) => {
          const c = softGray(toCanvas(bitmap, sw, sh, angle));
          try { return foodWordScore(await recognize(worker, c, o.psm), words); } finally { free(c); }
        };
        let bestAngle = 0, bestSmall = await smallScore(0);
        for (const angle of [90, 270, 180]) {
          const sc = await smallScore(angle);
          if (sc > bestSmall) { bestAngle = angle; bestSmall = sc; }
        }
        if (bestAngle) {
          const t2 = await readAt(bestAngle);
          if (foodWordScore(t2, words) > score) { text = t2; score = foodWordScore(t2, words); }
        }
      }
      return { text, tips };
    } finally { bitmap.close && bitmap.close(); }
  }

  return { read, DEFAULTS };
})();
