"""Phase 7, Part 3: measure PHONE OCR set-ups (Tesseract.js in the browser) on photos.

Runs the real web/phone_ocr.js in headless Google Chrome (helper: phone_ocr_batch.mjs, needs Node 22+), with
each setting in VARIANTS, and scores the text exactly like scripts/4_photos/compare_ocr_engines.py:
  allergen recall vs typed text (full checker, from_photo=True), word recall, false SAFE %, seconds per photo.

Tuning uses ONLY the 40 VALIDATION photos (data/raw/photos_val). `--test` runs the CHOSEN default once on the test
photos (data/raw/photos), at the very end.
Run:     .venv/bin/python scripts/7_features/phone_ocr_batch.py [variant ...]      (default: all variants)
         .venv/bin/python scripts/7_features/phone_ocr_batch.py --test
Output:  reports/phone_ocr_tuning.csv (or reports/phone_ocr_test.csv); texts in data/processed/phone_ocr/
"""
import functools
import http.server
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import duckdb
import pandas as pd

from label_checker.allergens import CORE_KEYS, core_allergens
from label_checker.data import ROOT
from label_checker.parser import normalise
from label_checker.pipeline import analyse_text

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VARIANTS = {   # 'baseline' = the app's setting before Part 3
    "baseline": {"psm": "6"},
    "psm4": {"psm": "4"},
    "psm3": {"psm": "3"},
    "psm11": {"psm": "11"},
    "bigger": {"minWidth": 2400, "maxSide": 4000},
    "sauvola": {"prep": "sauvola"},
    "sharpen": {"prep": "sharpen"},
    "psm6+11": {"extraPsm": "11"},
    "oem3_legacy+lstm": {"oem": 3},   # same result as baseline: the free best_int model has no legacy engine
    # round 2 (only 3 combinations, to avoid fitting to 40 photos): psm4 was best in round 1
    "psm4+sharpen": {"psm": "4", "prep": "sharpen"},
    "psm4+bigger": {"psm": "4", "minWidth": 2400, "maxSide": 4000},
    "psm4+6": {"psm": "4", "extraPsm": "6"},
}
TEST = "--test" in sys.argv
CHUNK = 25          # photos per browser session
PHOTOS = ROOT / "data" / "raw" / ("photos" if TEST else "photos_val")
OUT = ROOT / "data" / "processed" / "phone_ocr"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run_browser(variants: dict, files: list[str], profile: Path) -> dict:
    """One fresh Chrome per call; `profile` is a shared browser folder so the reader is downloaded only once."""
    tmp = Path(tempfile.mkdtemp())
    (tmp / "static").symlink_to(ROOT / "web")
    (tmp / "photos").symlink_to(PHOTOS)
    (tmp / "index.html").write_text('<!doctype html><script src="/static/phone_ocr.js"></script>')
    http_port, cdp_port = free_port(), free_port()
    handler = functools.partial(type("Quiet", (http.server.SimpleHTTPRequestHandler,),
                                     {"log_message": lambda *a: None}), directory=str(tmp))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", http_port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={cdp_port}",
                               f"--user-data-dir={profile}", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                socket.create_connection(("127.0.0.1", cdp_port), timeout=1).close()
                break
            except OSError:
                time.sleep(0.5)
        jobs, out = tmp / "jobs.json", tmp / "out.json"
        jobs.write_text(json.dumps({"variants": variants, "files": files}))
        subprocess.run(["node", str(Path(__file__).with_suffix(".mjs")), str(cdp_port),
                        f"http://127.0.0.1:{http_port}/index.html", str(jobs), str(out)], check=True)
        return json.loads(out.read_text())
    finally:
        chrome.kill()
        server.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)


def score(name: str, man: pd.DataFrame, texts: dict) -> dict:
    """Same definitions as scripts/4_photos/compare_ocr_engines.py."""
    keys, profile = list(CORE_KEYS), list(core_allergens().values())
    W = lambda t: set(re.findall(r"[a-z]{3,}", normalise(t)))          # noqa: E731
    recall, tp, fn_, safe, false_safe, found, ms = [], 0, 0, 0, 0, 0, []
    for f, typed_text in zip(man.file, man.ingredients_text):
        o, t = texts[f]["text"], typed_text
        ms.append(texts[f]["ms"])
        recall.append(len(W(t) & W(o)) / max(len(W(t)), 1))
        tv = analyse_text(t, profile)
        if tv.notes or all(v.reasons[0].startswith("No ingredients") for v in tv.verdicts.values()):
            continue
        pv = analyse_text(o, profile, from_photo=True)
        for k in keys:
            truth, ph = tv.verdicts[k].status != "SAFE", pv.verdicts[k].status
            tp += truth and ph != "SAFE"
            fn_ += truth and ph == "SAFE"
            found += truth and ph != "SAFE" and not pv.verdicts[k].reasons[0].startswith("Not checked")
            safe += ph == "SAFE"
            false_safe += truth and ph == "SAFE"
    return {"setting": name, "photos": len(man), "mean word recall": round(sum(recall) / len(recall), 3),
            "allergen recall vs typed": round(tp / max(tp + fn_, 1), 3), "found in text": found, "missed": fn_,
            "SAFE answers": safe, "false SAFE %": round(100 * false_safe / max(safe, 1), 1),
            "seconds/photo": round(sum(ms) / len(ms) / 1000, 1)}


def main():
    man = pd.read_csv(PHOTOS / "manifest.csv", dtype=str)
    man = man.merge(duckdb.sql(f"SELECT text_group, ingredients_text FROM "
                               f"read_parquet('{ROOT / 'data/processed/clean.parquet'}')").df(), on="text_group")
    man = man[[(PHOTOS / f).exists() for f in man.file]].sort_values("file").reset_index(drop=True)
    if TEST:
        # ONE run on the test photos, chosen on validation BEFORE this run: old setting vs new default
        variants = {"baseline psm6 (test)": {"psm": "6"}, "psm4 (test)": {"psm": "4"}}   # explicit: DEFAULTS went back to psm 6 after this run
    else:
        names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(VARIANTS)
        variants = {n: VARIANTS[n] for n in names}
    texts = {}
    profile = Path(tempfile.mkdtemp())            # shared download cache (a fresh profile per setting re-downloaded
    try:                                          # the 15 MB reader each time, and one download stalled)
        files = list(man.file)
        for name, opts in variants.items():       # a FRESH browser per setting AND per 25 photos: the in-browser
            texts[name] = {}                      # reader keeps growing in memory; one long session ran this
            for i in range(0, len(files), CHUNK):  # 8.6 GB Mac out of memory (2026-11-27)
                texts[name].update(run_browser({name: opts}, files[i:i + CHUNK], profile)[name])
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, t in texts.items():
        (OUT / f"{'test' if TEST else 'val'}_{re.sub(r'[^a-z0-9+]+', '_', name.lower())}.json").write_text(json.dumps(t))
        rows.append(score(name, man, t))
        print(rows[-1], flush=True)
    report = ROOT / "reports" / ("phone_ocr_test.csv" if TEST else "phone_ocr_tuning.csv")
    old = pd.read_csv(report) if report.exists() and not TEST else pd.DataFrame()
    df = pd.concat([old[~old.setting.isin([r["setting"] for r in rows])] if len(old) else old, pd.DataFrame(rows)])
    df.to_csv(report, index=False)
    print(df.to_string(index=False))


if __name__ == "__main__":
    main()
