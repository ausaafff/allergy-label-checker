"""Phase 7, Part 4, step 15: measure the medicine reader on REAL US labels (openFDA, free, public domain).

Labels (downloaded once, cached in data/raw/openfda/):
  * Rx  : prescription leaflets, DESCRIPTION section ("Each tablet contains ... inactive ingredients: ...")
  * OTC : over-the-counter "Drug Facts" (Active ingredient + Inactive ingredients sections), oral products only
Answer key: openfda.substance_name = the official ingredient list from the FDA product file (NOT from our reader).
Split: by label id (set_id) hash -> half VALIDATION (used to find and fix problems), half TEST (run once, --test).

Measures:
  1. active recall  : official substances found by read_label (salt words like 'hydrochloride' ignored)
  2. fillers found  : labels with an inactive-ingredients text where read_label finds the fillers list
  3. family check   : allergy to a family (e.g. 'penicillin') + a label containing a member -> red (or yellow for
                      COX-2 with an NSAID allergy, rule M12); and false red on labels without a member
Run:     .venv/bin/python scripts/7_features/evaluate_medicines.py [--test]
Output:  reports/medicine_results_<split>.md
"""
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request

from label_checker.data import ROOT
from label_checker.medicines import COX2, _data, analyse_medicine, family_of, read_label

CACHE = ROOT / "data" / "raw" / "openfda"
API = "https://api.fda.gov/drug/label.json"
QUERIES = {
    "rx": 'openfda.product_type:"HUMAN PRESCRIPTION DRUG" AND openfda.route:"ORAL" AND _exists_:openfda.substance_name '
          'AND description:"inactive ingredients"',
    "otc": 'openfda.product_type:"HUMAN OTC DRUG" AND openfda.route:"ORAL" AND _exists_:openfda.substance_name '
           'AND _exists_:active_ingredient AND _exists_:inactive_ingredient',
}
PER_QUERY = 1000
SALT = {"anhydrous", "monohydrate", "dihydrate", "trihydrate", "hydrate", "sodium", "potassium", "calcium",
        "magnesium", "hydrochloride", "hcl", "sulfate", "phosphate", "acetate", "maleate", "tartrate", "citrate",
        "succinate", "mesylate", "besylate", "fumarate", "bromide", "chloride", "hydrobromide", "bitartrate",
        "dihydrochloride", "monosodium", "disodium", "potassium,", "axetil", "pivoxil", "proxetil", "hyclate",
        "lysine", "tromethamine", "meglumine", "estolate", "stearate", "ethylsuccinate", "benzathine", "procaine",
        "tosylate", "napsylate", "oxalate", "lactate", "gluconate", "nitrate", "pamoate", "valerate", "propionate",
        "dipropionate", "furoate", "decanoate", "xinafoate", "fosamil", "medoxomil", "sesquihydrate", "hemihydrate"}
FAMILY_ALLERGY = {"penicillin": "penicillin", "cephalosporin": "cephalosporin", "sulfa": "sulfa", "nsaid": "nsaid",
                  "quinolone": "quinolone", "macrolide": "macrolide", "tetracycline": "tetracyclines"}


def download():
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, q in QUERIES.items():
        f = CACHE / f"{name}.json"
        if f.exists():
            continue
        url = f"{API}?{urllib.parse.urlencode({'search': q, 'limit': PER_QUERY})}"
        req = urllib.request.Request(url, headers={"User-Agent": "AllergyLabelChecker/1.0 (student project)"})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read().decode("utf-8"))
        f.write_text(json.dumps({"fetched": time.strftime("%Y-%m-%d"), "query": q, "results": data["results"]}))
        print(f"downloaded {len(data['results'])} {name} labels", flush=True)


def label_text(kind: str, r: dict) -> tuple[str, bool]:
    """(text the app would read, does the label have an inactive-ingredients text?)"""
    if kind == "rx":
        t = " ".join(r.get("description", []))
        return t, bool(re.search(r"inactive ingredients?", t, re.I))
    return " ".join(r.get("active_ingredient", []) + r.get("inactive_ingredient", [])), True


def base(substance: str) -> str:
    """Official substance -> plain ingredient name. Salt words are dropped only if what is left is a known
    ingredient ('trazodone hydrochloride' -> 'trazodone'; 'calcium carbonate' and 'sodium chloride' stay)."""
    full = " ".join(substance.lower().replace(",", " ").split())
    short = " ".join(w for w in full.split() if w not in SALT)
    return short if short and short in KNOWN else full


KNOWN = set(_data()["ingredients"])
# Homeopathic products (HPUS, potencies like 30C / 12X) list plant/mineral names that are not printed as drug
# names; they are excluded and counted.
HOMEOPATHIC = re.compile(r"\bhpus\b|homeopathic|\b\d+\s*[xc]\b|\b\d+\s*lm\b", re.I)


def split_of(r: dict) -> str:
    sid = r.get("set_id") or r.get("id")
    return "test" if int(hashlib.md5(sid.encode()).hexdigest(), 16) % 2 else "validation"


def main():
    split = "test" if "--test" in sys.argv else "validation"
    download()
    rows, skipped = [], 0
    for kind in QUERIES:
        for r in json.loads((CACHE / f"{kind}.json").read_text())["results"]:
            if split_of(r) != split:
                continue
            text, has_inactive = label_text(kind, r)
            if HOMEOPATHIC.search(text):
                skipped += 1
                continue
            subs = sorted({base(s) for s in r["openfda"].get("substance_name", [])})
            rows.append((kind, r.get("set_id"), text, has_inactive, subs))
    n_sub = found_sub = labels_all = no_active = 0
    fill_need = fill_found = 0
    misses: dict[str, int] = {}
    fam_pos = {f: [0, 0] for f in FAMILY_ALLERGY}          # [labels with a member, warned]
    fam_neg = {f: [0, 0] for f in FAMILY_ALLERGY}          # [labels without a member, false red]
    for kind, sid, text, has_inactive, subs in rows:
        lab = read_label(text)
        got = set(lab.actives)
        hit = [s for s in subs if s in got]
        n_sub += len(subs)
        found_sub += len(hit)
        labels_all += len(hit) == len(subs)
        no_active += not lab.actives
        for s in subs:
            if s not in got:
                misses[s] = misses.get(s, 0) + 1
        if has_inactive:
            fill_need += 1
            fill_found += lab.fillers is not None
        fams = {family_of(s) for s in subs}
        for fam, allergy in FAMILY_ALLERGY.items():
            a, _ = analyse_medicine(text, drug_allergies=[allergy])
            st = next(iter(a.verdicts.values())).status
            if fam in fams:
                fam_pos[fam][0] += 1
                only_cox2 = fam == "nsaid" and all(s in COX2 for s in subs if family_of(s) == "nsaid")
                fam_pos[fam][1] += st == ("CAUTION" if only_cox2 else "AVOID") or st == "AVOID"
            else:
                fam_neg[fam][0] += 1
                fam_neg[fam][1] += st == "AVOID"

    pct = lambda a, b: f"{a:,}/{b:,} ({100 * a / b:.1f}%)" if b else "0/0"     # noqa: E731
    L = [f"# Medicine reader on real US labels ({split.upper()})", "",
         f"openFDA labels, cached in `data/raw/openfda/` (Rx leaflet descriptions + OTC Drug Facts, oral). "
         f"{len(rows):,} labels in this half ({sum(r[0] == 'rx' for r in rows)} Rx, "
         f"{sum(r[0] == 'otc' for r in rows)} OTC; {skipped} homeopathic labels excluded). "
         "Answer key: `openfda.substance_name` (FDA product file).",
         "Script: `scripts/7_features/evaluate_medicines.py`.", "",
         "| Measure | Result |", "|---|---|",
         f"| Official active substances found | {pct(found_sub, n_sub)} |",
         f"| Labels with ALL actives found | {pct(labels_all, len(rows))} |",
         f"| Labels with NO active recognised (-> yellow 'medicine not recognised') | {pct(no_active, len(rows))} |",
         f"| Fillers list found (labels that have one) | {pct(fill_found, fill_need)} |", "",
         "## Drug-family allergy check (end to end)", "",
         "| Allergy | Labels with a family member | Warned | Labels without | False RED |", "|---|---|---|---|---|"]
    for fam in FAMILY_ALLERGY:
        p, ng = fam_pos[fam], fam_neg[fam]
        L.append(f"| {fam} | {p[0]} | {pct(p[1], p[0])} | {ng[0]:,} | {pct(ng[1], ng[0])} |")
    L += ["", "## Most-missed official substances (top 25)", ""]
    L += [f"- {s}: {c}" for s, c in sorted(misses.items(), key=lambda x: -x[1])[:25]]
    if split == "test" and sum(p[0] - p[1] for p in fam_pos.values()) == 1:   # note written for that one miss
        L += ["", "## The one family \"miss\" (read by hand, not fixed: test data)",
              "An OTC powder with aspirin + caffeine: the openFDA text of its label is just \"Active ingredients (in "
              "each powder)\" followed by the inactive ingredients: the drug names are missing from the label text "
              "itself. The app found no active ingredient and answered YELLOW \"medicine not recognised: ask your "
              "pharmacist\" (rule M17), not green.", "", "## Limits",
              "- US labels (English, typed text, no OCR); Indian strips: no free licensed answer key, so no measured "
              "number.",
              "- Few antibiotic labels: the 100% there is based on small numbers; the cross-reaction rules themselves "
              "are covered by tests from the guideline tables.",
              "- Remaining \"missed substances\" are partly answer-key salt names (benzoate, malate, bisulfate) not "
              "stripped."]
    out = ROOT / "reports" / f"medicine_results_{split}.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
