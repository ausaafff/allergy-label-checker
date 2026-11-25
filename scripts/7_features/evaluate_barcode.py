"""Phase 7, step 3: how well does BARCODE scan work?  (VALIDATION products only; test split stays untouched.)

For 300 random validation products (30 of them sold in India) we look the barcode up in the LIVE Open Food Facts
database, exactly like the app does, and compare with checking the ingredient text from our dataset snapshot.

Questions:
  1. Found?            How often does the database have the product with an English ingredient list?
  2. Changed?          Is the live text still the same as in our snapshot (recipes / entries change)?
  3. Agreement         Per allergen (all 9 core in the profile): barcode result vs text-check result.
                       The dangerous direction is barcode LESS careful than the text check.
  4. vs OFF labels     Any-warning recall against our dataset's labels (= agreement with OFF, not truth).
  5. Safety rules      How often do 'short list', 'old entry' and 'database tag' rules fire?

Live answers are cached in data/raw/barcode_eval/ (git-ignored) so a re-run gives the same numbers offline.
Run:     .venv/bin/python scripts/7_features/evaluate_barcode.py
Output:  reports/barcode_results.md, reports/barcode_results.csv
"""
import json
import re
import time

import duckdb
import pandas as pd

from label_checker import barcode as bc
from label_checker.allergens import CORE_KEYS, build_profile_allergen
from label_checker.data import ROOT
from label_checker.matcher import AVOID, CAUTION, SAFE
from label_checker.pipeline import analyse_text

N, N_INDIA, SEED = 300, 30, 7
CACHE = ROOT / "data" / "raw" / "barcode_eval"
CACHE.mkdir(parents=True, exist_ok=True)
RANK = {SAFE: 0, CAUTION: 1, AVOID: 2}


def pick() -> pd.DataFrame:
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    labels = ", ".join(f"c.contains_{k}, c.may_contain_{k}" for k in CORE_KEYS)
    df = con.sql(f"""
        SELECT c.text_group, c.code, c.is_india, c.ingredients_text, {labels}
        FROM read_parquet('{ROOT / "data/processed/clean.parquet"}') c
        JOIN read_parquet('{ROOT / "data/processed/splits.parquet"}') s USING (text_group)
        WHERE s.split = 'validation' ORDER BY c.text_group
    """).df()
    df = df[df.code.map(bc.valid_barcode)]
    india = df[df.is_india].sample(N_INDIA, random_state=SEED)
    rest = df[~df.is_india].sample(N - N_INDIA, random_state=SEED)
    return pd.concat([india, rest]).reset_index(drop=True)


def lookup(code: str):
    f = CACHE / f"{code}.json"
    if f.exists():
        return json.loads(f.read_text())["product"]
    for attempt in range(3):
        try:
            p = bc.fetch_product(code, timeout=20)
            break
        except ConnectionError:
            time.sleep(5 * (attempt + 1))
    else:
        return "ERROR"
    f.write_text(json.dumps({"product": p, "fetched": time.strftime("%Y-%m-%d")}))
    time.sleep(1.0)                      # be polite to the free server (well under its 100 requests/minute)
    return p


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def main():
    sample = pick()
    profile = [build_profile_allergen(k.replace("_", " ") if k != "wheat_gluten" else "wheat", []) for k in CORE_KEYS]
    keys = [a.key for a in profile]
    assert keys == list(CORE_KEYS), keys
    rows, t0 = [], time.time()
    for i, r in sample.iterrows():
        p = lookup(r.code)
        row = {"code": r.code, "is_india": r.is_india, "error": p == "ERROR", "found": isinstance(p, dict)}
        text = bc.english_ingredients(p) if row["found"] else ""
        row["checkable"] = bool(text)
        if text:
            a_bar, info = bc.analyse_product(r.code, p, profile)
            a_txt = analyse_text(r.ingredients_text, profile, use_extraction=False)
            row.update(same_text=norm(text) == norm(r.ingredients_text), items=info.items,
                       age_years=info.age_years, short=info.items < bc.MIN_ITEMS,
                       old=info.age_years is None or info.age_years > bc.OLD_ENTRY_YEARS)
            for k in keys:
                vb, vt = a_bar.verdicts[k], a_txt.verdicts[k]
                row[f"bar_{k}"], row[f"txt_{k}"], row[f"ev_{k}"] = vb.status, vt.status, vb.evidence
                row[f"off_{k}"] = bool(r[f"contains_{k}"] or r[f"may_contain_{k}"])
        rows.append(row)
        if (i + 1) % 25 == 0:
            print(f"{i + 1}/{len(sample)}  ({time.time() - t0:.0f} s)", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(ROOT / "reports" / "barcode_results.csv", index=False)
    report(df, keys)


def pct(a, b):
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else f"{a}/0"


def report(df, keys):
    ok = df[df.checkable]
    pairs = [(r[f"bar_{k}"], r[f"txt_{k}"], r[f"off_{k}"], r[f"ev_{k}"], k) for _, r in ok.iterrows() for k in keys]
    same = sum(b == t for b, t, *_ in pairs)
    stricter = sum(RANK[b] > RANK[t] for b, t, *_ in pairs)
    looser = [(b, t, k) for b, t, _, _, k in pairs if RANK[b] < RANK[t]]
    pos = [(b, t) for b, t, off, *_ in pairs if off]
    tag_fired = sum(e.startswith("database tag") for *_, e, _ in pairs)
    unsure = sum(e == "not found (database entry unsure)" for *_, e, _ in pairs)
    green_prod = (ok[[f"bar_{k}" for k in keys]] == SAFE).all(axis=1).sum()
    green_txt = (ok[[f"txt_{k}" for k in keys]] == SAFE).all(axis=1).sum()
    india = df[df.is_india]
    ages = ok.age_years.dropna()

    lines = [
        "# Barcode scan: results (VALIDATION products, live Open Food Facts database)", "",
        f"Sample: {len(df)} random validation products ({df.is_india.sum()} sold in India). Profile: all 9 core allergens.",
        f"Live lookups made {pd.Timestamp.now():%Y-%m-%d}; answers cached in `data/raw/barcode_eval/`.",
        "Script: `scripts/7_features/evaluate_barcode.py`.", "",
        "## 1. Can the product be checked by barcode?", "",
        "| | All | India |", "|---|---|---|",
        f"| Found in the database | {pct(df.found.sum(), len(df))} | {pct(india.found.sum(), len(india))} |",
        f"| Found AND has an English ingredient list (checkable) | {pct(df.checkable.sum(), len(df))} | {pct(india.checkable.sum(), len(india))} |",
        f"| Lookup failed (network) | {df.error.sum()} | {india.error.sum()} |", "",
        "Note: every product in our dataset was in the database when the snapshot was taken, so 'not found' here means "
        "removed/merged since then; for products never added to Open Food Facts the found-rate in real life is LOWER.", "",
        "## 2. Has the database text changed since our snapshot?", "",
        f"Live English text identical to the snapshot text (after lower-casing, ignoring punctuation): {pct(int(ok.same_text.sum()), len(ok))}.", "",
        "## 3. Barcode result vs checking the snapshot text (per allergen)", "",
        f"Same result: {pct(same, len(pairs))}. Barcode MORE careful: {pct(stricter, len(pairs))}. "
        f"Barcode LESS careful (dangerous direction): {pct(len(looser), len(pairs))}.", "",
    ]
    if looser:
        lines += ["Less careful cases (barcode -> text check, allergen):", ""]
        lines += [f"- {b} vs {t}: {k}" for b, t, k in looser[:30]] + [""]
    lines += [
        "## 4. Against Open Food Facts' own labels (snapshot; agreement with OFF, not truth)", "",
        f"Allergen-product pairs that OFF labels contains/may-contain: {len(pos)}.",
        f"Any warning (CAUTION or AVOID) by barcode route: {pct(sum(b != SAFE for b, _ in pos), len(pos))}; "
        f"by text route: {pct(sum(t != SAFE for _, t in pos), len(pos))}.", "",
        "## 5. How often the extra safety rules fire", "",
        f"| Rule | Products / pairs |", "|---|---|",
        f"| Short list (< {bc.MIN_ITEMS} ingredients) | {pct(int(ok.short.sum()), len(ok))} products |",
        f"| Old entry (> {bc.OLD_ENTRY_YEARS} years since update; shown as a date only, no longer changes the result) | {pct(int(ok.old.sum()), len(ok))} products |",
        f"| Database tag turned a 'not found' into CAUTION | {pct(tag_fired, len(pairs))} pairs |",
        f"| 'Entry unsure' (short list) turned a 'not found' into CAUTION | {pct(unsure, len(pairs))} pairs |",
        f"| Whole product green (all 9 SAFE): barcode route | {pct(int(green_prod), len(ok))} |",
        f"| Whole product green (all 9 SAFE): text route | {pct(int(green_txt), len(ok))} |", "",
        f"Age of entries (years since last update): median {ages.median():.1f}, "
        f"90th percentile {ages.quantile(.9):.1f}, max {ages.max():.1f}." if len(ages) else "",
    ]
    (ROOT / "reports" / "barcode_results.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
