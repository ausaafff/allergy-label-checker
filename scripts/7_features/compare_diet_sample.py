"""Phase 7, step 7: the diet checker vs the AI-checked Jain/halal sample (40 VALIDATION lists).

reference/diet_labels.csv was written blind (before running the checker) and frozen in git (commit def521c).
It is an AI-checked sample, NOT human gold: read it as 'agreement with the written rulebook'.
Run:     .venv/bin/python scripts/7_features/compare_diet_sample.py
Output:  reports/diet_sample_results.md
         (the FIRST run, before the fixes it led to, is kept in reports/diet_sample_results_before_fixes.md:
          that one is the independent measurement; later runs are not, because the fixes were made on this sample)
"""
import pandas as pd

from label_checker.data import ROOT
from label_checker.diets import build_diet, check_diet

RANK = {"SAFE": 0, "CAUTION": 1, "AVOID": 2}
smp = pd.read_csv(ROOT / "reference/diet_sample.csv")
# The frozen file has commas inside some reasons, so read 'id,jain,halal,<reason with commas>' by hand (file unchanged).
rows = [line.split(",", 3) for line in (ROOT / "reference/diet_labels.csv").read_text().splitlines()[1:] if line.strip()]
lab = pd.DataFrame(rows, columns=["id", "jain", "halal", "reason"]).astype({"id": int}).merge(smp, on="id")
lab = lab[lab.jain != "NA"]
L = ["# Diets vs the AI-checked sample (Jain, halal)", "",
     f"{len(lab)} random VALIDATION lists (40-600 characters, so each could be judged carefully; 1 soap excluded).",
     "Labels written blind and frozen before comparing (commit def521c). AI-checked, not human gold.",
     "NOT independent any more: fixes were made after the first comparison on this sample. The independent result is "
     "`reports/diet_sample_results_before_fixes.md`.", ""]
for diet in ["jain", "halal"]:
    d = build_diet(diet)
    got = [check_diet(t, d) for t in lab.text]
    exp = lab[diet].tolist()
    same = sum(g.status == e for g, e in zip(got, exp))
    less = [(i, e, g) for i, e, g in zip(lab.id, exp, got) if RANK[g.status] < RANK[e]]
    more = [(i, e, g) for i, e, g in zip(lab.id, exp, got) if RANK[g.status] > RANK[e]]
    need = sum(e != "SAFE" for e in exp)
    warned = sum(g.status != "SAFE" for g, e in zip(got, exp) if e != "SAFE")
    L += [f"## {diet}", "",
          f"- Same colour: {same}/{len(exp)}.",
          f"- Should warn (red or yellow): {need}; app warned: {warned}/{need}.",
          f"- App LESS careful than the label (dangerous direction): {len(less)}.",
          f"- App MORE careful (false alarm): {len(more)}.", ""]
    for name, rows in [("Less careful", less), ("More careful", more)]:
        for i, e, g in rows:
            L.append(f"  - {name} #{i}: label {e}, app {g.status} ({g.evidence}): {g.reason}")
    L.append("")
(ROOT / "reports" / "diet_sample_results.md").write_text("\n".join(L) + "\n")
print("\n".join(L))
