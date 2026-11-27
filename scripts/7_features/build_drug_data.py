"""Phase 7, Part 4: download drug names + drug families ONCE, so the app needs no live lookups.

Source: U.S. National Library of Medicine RxNav API (free, no key):
  * all RxNorm ingredient names (term type IN)          /REST/allconcepts.json?tty=IN
  * the FDA "Established Pharmacologic Class" (EPC) members of the ALLERGY FAMILIES below
                                                          /REST/rxclass/classMembers.json?...&relaSource=FDASPL&rela=has_epc
    Members listed as salt forms ("amoxicillin anhydrous") are mapped to the plain ingredient ("amoxicillin"):
    first by dropping salt words if the rest is an ingredient name, otherwise via /REST/rxcui/<id>/related.json?tty=IN.
Only chemical families matter for allergy cross-reactions (rulebook Changes 2026-11-27): e.g. aspirin is also a
"Platelet Aggregation Inhibitor", but that must NOT make clopidogrel red.
Credit (required wording, shown in the app): "This product uses publicly available data from the U.S. National
Library of Medicine (NLM), National Institutes of Health; NLM is not responsible for the product and does not
endorse it."

Run:     .venv/bin/python scripts/7_features/build_drug_data.py
Output:  data/processed/drugs.json   {"built": date, "ingredients": [names], "classes": {drug: [EPC classes]}}
Hand-made tables (Indian/British spellings, side-chain groups, guideline lists) are in src/label_checker/medicines.py.
"""
import json
import time
import urllib.parse
import urllib.request

from label_checker.data import ROOT

API = "https://rxnav.nlm.nih.gov/REST"
OUT = ROOT / "data" / "processed" / "drugs.json"
FAMILIES = ["Penicillin-class Antibacterial", "Cephalosporin Antibacterial", "Penem Antibacterial", "Monobactam Antibacterial",
            "Sulfonamide Antibacterial", "Sulfonamide Antimicrobial", "Methylated Sulfonamide Antibacterial",
            "Quinolone Antimicrobial", "Fluoroquinolone Antibacterial", "Macrolide Antimicrobial", "Macrolide Antibacterial",
            "Tetracycline-class Antibacterial", "Tetracycline-class Antimicrobial", "Tetracycline-class Drug",
            "Aminoglycoside Antibacterial", "Lincosamide Antibacterial", "Nonsteroidal Anti-inflammatory Drug"]
SALT_WORDS = {"anhydrous", "monohydrate", "dihydrate", "trihydrate", "pentahydrate", "sesquihydrate", "hydrate",
              "sodium", "potassium", "calcium", "magnesium", "benzathine", "procaine", "hydrochloride", "hcl",
              "sulfate", "phosphate", "acetate", "lysine", "arginine", "tromethamine", "meglumine", "mesylate",
              "pivoxil", "axetil", "proxetil", "disodium", "hyclate", "citrate", "succinate", "ethylsuccinate",
              "stearate", "estolate", "lactobionate", "maleate", "tartrate", "bromide", "chloride"}


def get(path: str, tries: int = 4) -> dict:
    for i in range(tries):
        try:
            req = urllib.request.Request(API + path, headers={"User-Agent": "AllergyLabelChecker/1.0 (student project)"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            time.sleep(2 * (i + 1))
    raise ConnectionError(path)


def main():
    t0 = time.time()
    ins = get("/allconcepts.json?tty=IN")["minConceptGroup"]["minConcept"]
    names = sorted({c["name"].lower() for c in ins})
    print(f"{len(names):,} ingredient names", flush=True)
    known = set(names)
    epc = get("/rxclass/allClasses.json?classTypes=EPC")["rxclassMinConceptList"]["rxclassMinConcept"]
    epc = [c for c in epc if c["className"] in FAMILIES]
    missing = set(FAMILIES) - {c["className"] for c in epc}
    print(f"{len(epc)} family classes found; not in RxClass: {sorted(missing) or 'none'}", flush=True)
    classes: dict[str, set[str]] = {}
    for c in epc:
        q = urllib.parse.urlencode({"classId": c["classId"], "relaSource": "FDASPL", "rela": "has_epc",
                                    "ttys": "IN PIN"})
        members = (get(f"/rxclass/classMembers.json?{q}").get("drugMemberGroup") or {}).get("drugMember", [])
        for m in members:
            name, tty, cui = m["minConcept"]["name"].lower(), m["minConcept"]["tty"], m["minConcept"]["rxcui"]
            if tty == "PIN":
                base = " ".join(w for w in name.split() if w not in SALT_WORDS)
                if base in known:
                    name = base
                else:
                    rel = get(f"/rxcui/{cui}/related.json?tty=IN")["relatedGroup"].get("conceptGroup", [])
                    ins_ = [p["name"].lower() for g in rel for p in g.get("conceptProperties", [])]
                    name = ins_[0] if ins_ else name
            classes.setdefault(name, set()).add(c["className"])
        print(f"  {c['className']}: {len(members)} members ({time.time() - t0:.0f} s)", flush=True)
    OUT.write_text(json.dumps({"built": time.strftime("%Y-%m-%d"), "source": "NLM RxNav (RxNorm, RxClass FDASPL EPC)",
                               "ingredients": names,
                               "classes": {k: sorted(v) for k, v in sorted(classes.items())}}))
    print(f"saved {OUT} ({OUT.stat().st_size / 1e6:.1f} MB): {len(classes):,} drugs with a family, "
          f"{time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
