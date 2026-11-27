"""Medicine labels: follows reference/MEDICINE_RULEBOOK.md (written first from the 2022 drug allergy practice
parameter, Khan et al., J Allergy Clin Immunol 2022;150:1333-93; "CBS n" = its consensus statements).

  label text --> active ingredients (drug names anywhere outside the fillers section)
             --> fillers ("Excipients", "Inactive ingredients", ...)
  then for each DRUG allergy rules M1-M13, food allergies + diets in the text (M14, M15; lactose -> CAUTION),
  and the green rule (M16/M17): green only if the fillers are listed AND an active ingredient was recognised.

Drug names + families: data/processed/drugs.json (scripts/7_features/build_drug_data.py, NLM RxNav).
"This product uses publicly available data from the U.S. National Library of Medicine (NLM), National Institutes of
Health; NLM is not responsible for the product and does not endorse it."
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from .allergens import ROOT, Allergen
from .diets import build_diet, check_diet
from .extract import Extraction
from .matcher import AVOID, CAUTION, SAFE, _edit_distance, _word_counts, check
from .pipeline import Analysis, AllergyVerdict, MIN_LETTERS

DRUGS_FILE = ROOT / "data" / "processed" / "drugs.json"

# ------------------------------------------------------------------ families
# FDA EPC class -> our allergy family (only CHEMICAL families: rulebook Changes 2026-11-27)
FAMILY_OF_CLASS = {
    "Penicillin-class Antibacterial": "penicillin", "Cephalosporin Antibacterial": "cephalosporin",
    "Penem Antibacterial": "carbapenem", "Monobactam Antibacterial": "monobactam",
    "Sulfonamide Antibacterial": "sulfa", "Sulfonamide Antimicrobial": "sulfa",
    "Methylated Sulfonamide Antibacterial": "sulfa", "Quinolone Antimicrobial": "quinolone",
    "Fluoroquinolone Antibacterial": "quinolone", "Macrolide Antimicrobial": "macrolide",
    "Macrolide Antibacterial": "macrolide", "Tetracycline-class Antibacterial": "tetracycline",
    "Tetracycline-class Antimicrobial": "tetracycline", "Tetracycline-class Drug": "tetracycline",
    "Aminoglycoside Antibacterial": "aminoglycoside", "Lincosamide Antibacterial": "lincosamide",
    "Nonsteroidal Anti-inflammatory Drug": "nsaid",
}
FAMILY_NAMES = {"penicillin": "Penicillins", "cephalosporin": "Cephalosporins", "carbapenem": "Carbapenems",
                "monobactam": "Monobactams", "sulfa": "Sulfa antibiotics", "quinolone": "Quinolones",
                "macrolide": "Macrolides", "tetracycline": "Tetracyclines", "aminoglycoside": "Aminoglycosides",
                "lincosamide": "Lincosamides", "nsaid": "Aspirin / NSAIDs"}
# Official WHO INN name stems (WHO, "The use of stems in the selection of INN"): catch family members the FDA list
# lacks (older or non-US drugs, e.g. cephradine, cefatrizine, flucloxacillin).
STEMS = [(re.compile(r"^[a-z]+cillin$"), "penicillin"), (re.compile(r"^cef[a-z]+$"), "cephalosporin"),
         (re.compile(r"^[a-z]+penem$"), "carbapenem"), (re.compile(r"^[a-z]+floxacin$"), "quinolone")]
CEPH_OLD = {"cephalexin", "cephalothin", "cephaloridine", "cephapirin", "cephradine", "cephaloglycin", "cephacetrile"}
# Common in India, not in the US data; family from the WHO ATC code given.
HAND_FAMILY = {"nimesulide": "nsaid",      # ATC M01AX17
               "aceclofenac": "nsaid",     # ATC M01AB16
               "etoricoxib": "nsaid",      # ATC M01AH05 (coxib)
               "lornoxicam": "nsaid"}      # ATC M01AC05
# Selective COX-2 inhibitors: CBS 22 -> CAUTION (not RED) for an aspirin/NSAID allergy.
COX2 = {"celecoxib", "etoricoxib", "parecoxib", "valdecoxib", "rofecoxib"}
PARACETAMOL = "acetaminophen"              # M13 -> CAUTION for aspirin/NSAID allergy (student, 2026-11-27)
# Table XII: beta-lactams with IDENTICAL R1 side chains (cross-reactivity mostly follows R1).
R1_GROUPS = [
    {"amoxicillin", "ampicillin", "cefadroxil", "cefaclor", "cephalexin", "cefprozil", "cephradine", "cefatrizine",
     "cephaloglycin"},
    {"ceftriaxone", "cefotaxime", "cefpodoxime", "cefditoren", "cefepime", "ceftizoxime", "cefmenoxime"},
    {"cefoxitin", "cephaloridine", "cephalothin"},
    {"cefamandole", "cefonicid"},
    {"ceftazidime", "aztreonam"},
]
AMINOPENICILLINS = {"amoxicillin", "ampicillin"}
# Table XIV: non-antibiotic sulfonamides: "Cross-reactivity is unlikely" -> not flagged for a sulfa allergy.
NON_ANTIBIOTIC_SULFONAMIDES = {"tamsulosin", "ibutilide", "sotalol", "topiramate", "acetazolamide", "methazolamide",
                               "dorzolamide", "brinzolamide", "celecoxib", "furosemide", "bumetanide", "glimepiride",
                               "glyburide", "gliclazide", "hydrochlorothiazide", "chlorthalidone", "indapamide",
                               "metolazone", "diazoxide", "sumatriptan", "naratriptan"}

# Indian / British (INN, BAN) spellings -> RxNorm names; combination names -> their ingredients.
SPELLINGS = {
    "paracetamol": ["acetaminophen"], "acetylsalicylic acid": ["aspirin"], "amoxycillin": ["amoxicillin"],
    "cefalexin": ["cephalexin"], "cefradine": ["cephradine"], "cefalotin": ["cephalothin"],
    "cefaloridine": ["cephaloridine"], "flucloxacillin": ["floxacillin"], "salbutamol": ["albuterol"],
    "frusemide": ["furosemide"], "glibenclamide": ["glyburide"], "lignocaine": ["lidocaine"],
    "adrenaline": ["epinephrine"], "noradrenaline": ["norepinephrine"], "rifampicin": ["rifampin"],
    "aciclovir": ["acyclovir"], "sulphamethoxazole": ["sulfamethoxazole"], "sulphadiazine": ["sulfadiazine"],
    "sulfadiazine": ["sulfadiazine"], "mesalazine": ["mesalamine"], "ciclosporin": ["cyclosporine"],
    "chlorphenamine": ["chlorpheniramine"], "pethidine": ["meperidine"], "hyoscine": ["scopolamine"],
    "glyceryl trinitrate": ["nitroglycerin"], "phenobarbitone": ["phenobarbital"],
    "colecalciferol": ["cholecalciferol"], "beclometasone": ["beclomethasone"], "clavulanic acid": ["clavulanate"],
    "co-trimoxazole": ["sulfamethoxazole", "trimethoprim"], "cotrimoxazole": ["sulfamethoxazole", "trimethoprim"],
    "co-amoxiclav": ["amoxicillin", "clavulanate"], "diclofenac sodium": ["diclofenac"],
}
# What users type for a whole family.
FAMILY_ALIASES = {
    "penicillin": ["penicillin"], "penicillins": ["penicillin"], "cephalosporin": ["cephalosporin"],
    "cephalosporins": ["cephalosporin"], "carbapenem": ["carbapenem"], "carbapenems": ["carbapenem"],
    "sulfa": ["sulfa"], "sulpha": ["sulfa"], "sulfa drugs": ["sulfa"], "sulpha drugs": ["sulfa"],
    "sulfonamide": ["sulfa"], "sulfonamides": ["sulfa"], "sulphonamide": ["sulfa"], "sulphonamides": ["sulfa"],
    "sulfa antibiotics": ["sulfa"], "nsaid": ["nsaid"], "nsaids": ["nsaid"], "quinolone": ["quinolone"],
    "quinolones": ["quinolone"], "fluoroquinolone": ["quinolone"], "fluoroquinolones": ["quinolone"],
    "macrolide": ["macrolide"], "macrolides": ["macrolide"], "tetracyclines": ["tetracycline"],
    "aminoglycoside": ["aminoglycoside"], "aminoglycosides": ["aminoglycoside"],
    "beta-lactam": ["penicillin", "cephalosporin", "carbapenem", "monobactam"],
    "beta lactam": ["penicillin", "cephalosporin", "carbapenem", "monobactam"],
    "beta-lactams": ["penicillin", "cephalosporin", "carbapenem", "monobactam"],
}
# Words on Indian/US labels after a drug name that are not part of it.
_GRADE = re.compile(r"\b(ip|bp|usp|ph\.?\s*eur|nf)\b")
FILLER_HEAD = re.compile(r"\b(excipients?|inactive ingredients?|other ingredients|also contains|in a base of)\b\s*:?")
STOP_HEAD = re.compile(r"\b(dosage|directions|indications|storage|store\b|warnings?|keep out|keep this|caution|uses\b|"
                       r"manufactured|mfd|mfg|batch|b\. ?no|exp\b|expiry|schedule [hg]|rx only|dose\b)")
# Everyday words that RxNorm also lists as ingredients but that are never "the medicine" on a label. (A first
# version dropped every common food word, which also hid real actives like caffeine, menthol and zinc:
# found on openFDA VALIDATION labels, 2026-11-27.)
NOT_ACTIVE = {"water", "sugar", "salt", "starch", "lactose", "sucrose", "glucose", "dextrose", "fructose", "alcohol",
              "ethanol", "glycerin", "glycerol", "gelatin", "talc", "cellulose", "oxygen", "nitrogen", "air", "corn",
              "wheat", "rice", "milk", "egg", "honey", "oil", "wax", "flavor", "color", "colour", "mannitol",
              "sorbitol", "xylitol", "maltodextrin", "povidone", "silica", "titanium", "iron oxide", "carbon",
              "acid", "base", "sodium", "potassium", "calcium", "magnesium", "chloride", "citric acid",
              "edible", "purified water", "vitamin", "vitamins", "mineral", "minerals"}
QS_ONLY = re.compile(r"^\W*(q\.?\s*s\.?|quantity sufficient)\b")


@lru_cache(maxsize=1)
def _data() -> dict:
    if not DRUGS_FILE.exists():
        return {"ingredients": [], "classes": {}}
    return json.loads(DRUGS_FILE.read_text())


def family_of(drug: str) -> str | None:
    if drug in HAND_FAMILY:
        return HAND_FAMILY[drug]
    for cls in _data()["classes"].get(drug, []):
        if cls in FAMILY_OF_CLASS:
            return FAMILY_OF_CLASS[cls]
    if drug in CEPH_OLD:
        return "cephalosporin"
    for rx, fam in STEMS:
        if " " not in drug and rx.match(drug):
            return fam
    return None


@lru_cache(maxsize=1)
def _vocabulary() -> tuple[dict[str, list[str]], int]:
    """Printed name -> RxNorm ingredient(s). Common food/filler words ('water', 'lactose') are not drugs here."""
    vocab: dict[str, list[str]] = {}
    for name in _data()["ingredients"]:
        if len(name) < 4 or not re.fullmatch(r"[a-z][a-z \-]*[a-z]", name) or name in NOT_ACTIVE:
            continue
        vocab[name] = [name]
    for k in HAND_FAMILY:
        vocab[k] = [k]
    vocab.update(SPELLINGS)
    # one dictionary lookup per group of 1..N words (a 14,000-name regex took minutes to build)
    return vocab, max(len(n.split()) for n in vocab)


def _find_names(text: str) -> list[str]:
    """Printed drug names in `text`, longest first at each position ('acetylsalicylic acid' before 'acid')."""
    vocab, longest = _vocabulary()
    words = re.findall(r"[a-z][a-z\-]*", text)
    out, i = [], 0
    while i < len(words):
        for n in range(min(longest, len(words) - i), 0, -1):
            phrase = " ".join(words[i:i + n])
            if phrase in vocab:
                out.append(phrase)
                i += n
                break
        else:
            i += 1
    return out


def _norm(text: str) -> str:
    t = text.lower().replace(" ", " ")
    t = _GRADE.sub(" ", t)
    return re.sub(r"[ \t]+", " ", t)


@dataclass
class MedicineLabel:
    actives: list[str]                  # RxNorm names found outside the fillers part
    fillers: str | None                 # the fillers text, None if not listed (or only "q.s.")
    printed: dict[str, str] = field(default_factory=dict)   # RxNorm name -> the word on the label


def read_label(text: str) -> MedicineLabel:
    t = _norm(text)
    fillers, rest = None, t
    m = FILLER_HEAD.search(t)
    if m:
        after = t[m.end():]
        stop = STOP_HEAD.search(after)
        body = after[:stop.start()] if stop else after
        rest = t[:m.start()] + " " + (after[stop.start():] if stop else "")
        if not QS_ONLY.match(body) and re.search(r"[a-z]{4,}", body):
            fillers = body.strip(" .,;:")
    vocab, _ = _vocabulary()
    actives, printed = [], {}
    for word in _find_names(rest):
        for d in vocab[word]:
            if d not in actives:
                actives.append(d)
                printed[d] = word
    return MedicineLabel(actives, fillers, printed)


# ------------------------------------------------------------------ drug allergies
@dataclass(frozen=True)
class DrugAllergy:
    key: str
    display_name: str
    drugs: frozenset[str]               # specific drugs (RxNorm names); empty for a family allergy
    families: frozenset[str]            # families the allergy covers


def build_drug_allergy(name: str) -> DrugAllergy:
    n = " ".join(_norm(name).split())
    if n in FAMILY_ALIASES:
        fams = frozenset(FAMILY_ALIASES[n])
        shown = FAMILY_NAMES[FAMILY_ALIASES[n][0]] if len(fams) == 1 else "Beta-lactams"
        return DrugAllergy("drug_" + re.sub(r"\W+", "_", n), shown, frozenset(), fams)
    drugs = frozenset(SPELLINGS.get(n, [n]))
    fams = frozenset(f for d in drugs if (f := family_of(d)))
    return DrugAllergy("drug_" + re.sub(r"\W+", "_", n), name.strip().capitalize(), drugs, fams)


def is_known(al: DrugAllergy) -> bool:
    """True if we know what the allergy covers (a family, or a drug in our list). Brands like 'Augmentin' are not."""
    names = set(_data()["ingredients"]) | set(HAND_FAMILY)
    return bool(al.families) or any(d in names for d in al.drugs)


@lru_cache(maxsize=64)
def _members(drugs: frozenset[str], families: frozenset[str]) -> frozenset[str]:
    """Every printed name of the allergy's own drugs and of drugs in its families (for misspelling checks)."""
    vocab, _ = _vocabulary()
    return frozenset(n for n, rx in vocab.items() if " " not in n and any(
        d in drugs or family_of(d) in families for d in rx)) | frozenset(d for d in drugs if " " not in d)


def _same_r1(a: str, b: str) -> bool:
    return any(a in g and b in g for g in R1_GROUPS)


def _drug_verdict(al: DrugAllergy, label: MedicineLabel, text: str) -> tuple[str, str, str]:
    """(status, reason, evidence) for one drug allergy. Worst finding wins."""
    found: list[tuple[str, str, str]] = []            # (status, reason, evidence)
    shown = lambda d: label.printed.get(d, d)          # noqa: E731
    penicillin_side = "penicillin" in al.families and (not al.drugs or al.drugs & AMINOPENICILLINS)
    for d in label.actives:
        fam = family_of(d)
        if d in al.drugs:                                                          # M1
            found.append((AVOID, f"Contains {shown(d)}, which you are allergic to.", shown(d)))
        elif fam and fam in al.families:
            if fam == "nsaid" and d in COX2:                                        # M12
                found.append((CAUTION, f"{shown(d).capitalize()} is a COX-2 inhibitor: usually tolerated by people "
                              "with an aspirin/NSAID allergy (guideline CBS 22). Ask your doctor first.", shown(d)))
            else:                                                                   # M2 / M9 / M11
                found.append((AVOID, f"{shown(d).capitalize()} belongs to the same drug family as your allergy "
                              f"({FAMILY_NAMES[fam].lower()}).", shown(d)))
        elif fam == "cephalosporin" and penicillin_side and any(d in g for g in R1_GROUPS[:1]):   # M3
            found.append((CAUTION, f"{shown(d).capitalize()} has the same side chain as amoxicillin/ampicillin; "
                          "about 16% of people with a proven penicillin allergy reacted on skin tests (guideline "
                          "Table XII). Ask your doctor first.", shown(d)))
        elif fam == "penicillin" and "cephalosporin" in al.families:              # M5 / M6
            same = any(_same_r1(x, d) for x in al.drugs)
            found.append((CAUTION, f"{shown(d).capitalize()} is a penicillin" + (" with the same side chain as your "
                          "allergy (guideline Table XII)" if same else "") + ". If your reaction was severe, the "
                          "guideline advises a test first (CBS 15). Ask your doctor.", shown(d)))
        elif d == "aztreonam" and "ceftazidime" in al.drugs:                       # M8
            found.append((CAUTION, "Aztreonam shares a side chain with ceftazidime (guideline CBS 18, Table XII). "
                          "Ask your doctor first.", shown(d)))
        elif d == PARACETAMOL and "nsaid" in al.families:                          # M13
            found.append((CAUTION, "Paracetamol is usually tolerated with an aspirin/NSAID allergy, but very "
                          "sensitive people can react at 650-1000 mg (guideline). Ask your doctor first.", shown(d)))
    # a typed name not in our drug list (e.g. a brand like "Augmentin") is searched exactly as typed -> RED
    for d in al.drugs if not found else []:
        if re.search(rf"(?<![a-z]){re.escape(d)}(?![a-z])", _norm(text)):
            found.append((AVOID, f"Contains {d}, which you are allergic to.", d))
    # misspelled names of the allergy's own drugs OR its family members (OCR damage) -> CAUTION
    # (a family allergy had no check: 'Amoxycilin' + a readable 'clavulanate' was green)
    if not found:
        counts, vocab = _word_counts(), _vocabulary()[0]
        for w in sorted(set(re.findall(r"[a-z]{6,}", _norm(text)))):
            if w in vocab or counts.get(w, 0) >= 20:
                continue
            for d in _members(al.drugs, al.families):
                k = 2 if len(d) >= 10 else 1
                if w != d and _edit_distance(w, d, k) <= k:
                    found.append((CAUTION, f"'{w}' looks like {d} (the text may be damaged). Check the label.", w))
                    break
    # a name we don't know (a brand like 'Augmentin'): a generic box never prints it, so never green
    if not found and not is_known(al):
        return (CAUTION, f"We don't know what {al.display_name} contains, so we can't check this label for it. "
                "Ask your pharmacist.", "unknown medicine name")
    if not found:
        info = []
        fams = {family_of(d) for d in label.actives}
        if "sulfa" in al.families and set(label.actives) & NON_ANTIBIOTIC_SULFONAMIDES:
            info.append("it contains a non-antibiotic sulfonamide; cross-reaction is unlikely (guideline Table XIV)")
        if al.families & {"penicillin", "cephalosporin"} and fams & {"carbapenem", "monobactam", "cephalosporin"}:
            info.append("related antibiotics like this are usually fine (guideline CBS 12, 13, 17, 18); "
                        "your doctor decides")
        why = f"No {al.display_name.lower()} or related drug found" + (f"; {'; '.join(info)}." if info else ".")
        return SAFE, why, "not found"
    order = {AVOID: 0, CAUTION: 1}
    return sorted(found, key=lambda f: order[f[0]])[0]


# ------------------------------------------------------------------ whole medicine
def analyse_medicine(text: str, drug_allergies: list[str] | None = None, food: list[Allergen] | None = None,
                     diets: list[str] | None = None, from_photo: bool = False) -> tuple[Analysis, MedicineLabel]:
    text = text or ""
    label = read_label(text)
    notes = []
    if from_photo and len(re.findall(r"[A-Za-z]", text)) < MIN_LETTERS:
        notes.append("Almost no text could be read. Take a sharper, closer photo, or type the ingredients.")
    verdicts: dict[str, AllergyVerdict] = {}

    for name in drug_allergies or []:                                               # M1-M13
        al = build_drug_allergy(name)
        status, reason, evidence = _drug_verdict(al, label, text)
        a = Allergen(al.key, al.display_name, "drug", tuple(sorted(al.drugs)))
        verdicts[al.key] = AllergyVerdict(a, status, [reason], evidence)

    if food:                                                                        # M14 (lactose -> CAUTION)
        res = check(text, food)
        for a in food:
            r = res.per_allergen[a.key]
            status, reason = r.status, r.reason
            evidence = r.findings[0].text if r.findings else "not found"
            words = {f.word for f in r.findings if f.kind == "contains"}
            if status == AVOID and words and all("lactose" in w for w in words):
                status = CAUTION
                reason = ("Contains lactose (milk sugar). It may have traces of milk protein; reactions to tablet "
                          "fillers are very rare (guideline CBS 34). Ask your pharmacist.")
            verdicts[a.key] = AllergyVerdict(a, status, [reason], evidence)

    for key in diets or []:                                                         # M15
        d = build_diet(key)
        r = check_diet(text, d)
        verdicts[d.avoid.key] = AllergyVerdict(d.avoid, r.status, [r.reason], r.evidence)

    for k, v in list(verdicts.items()):                                             # M16 / M17 / M18
        if v.status != SAFE:
            continue
        if notes:
            verdicts[k] = AllergyVerdict(v.allergen, CAUTION, ["Not checked: the label could not be read."],
                                         "could not read the label")
        elif not label.actives:
            verdicts[k] = AllergyVerdict(v.allergen, CAUTION, [
                "We could not recognise the medicine's active ingredient. Ask your pharmacist."],
                "medicine not recognised")
        elif label.fillers is None:
            verdicts[k] = AllergyVerdict(v.allergen, CAUTION, [
                v.reasons[0] + " But the fillers (excipients) are not listed, so we cannot fully check. "
                "Ask your pharmacist."], "fillers not listed")

    order = {SAFE: 0, CAUTION: 1, AVOID: 2}
    overall = max((v.status for v in verdicts.values()), key=order.get, default=CAUTION)
    ex = Extraction(label.fillers or "", "medicine", (0, 0))
    return Analysis(overall, verdicts, text, ex, notes), label

