"""The full checker: photo (or text) -> SAFE / CAUTION / AVOID per allergy, with reasons.

  photo --(ocr.py)--> OCR text --(extract.py)--> ingredient list (+ allergy statements)
        --(matcher.py rules)--> AVOID / CAUTION / SAFE
        + ML model (core 9 only): model positive but rules found nothing  -> CAUTION ("possible ...")
        + whole-text scan: allergen found only OUTSIDE the list            -> CAUTION ("elsewhere on the pack")
        + almost nothing readable                                          -> CAUTION ("could not read")
Nothing is saved: photos are processed in memory.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import joblib

from .allergens import Allergen
from .extract import Extraction, LineModel, extract
from .matcher import AVOID, CAUTION, SAFE, CheckResult, check
from .parser import normalise

ROOT = Path(__file__).resolve().parents[2]
MIN_LETTERS = 15     # fewer letters than this = we could not read the label


@dataclass
class AllergyVerdict:
    allergen: Allergen
    status: str
    reasons: list[str] = field(default_factory=list)
    evidence: str = ""          # a few words for the screen, e.g. "roasted cashews" or "may contain: nuts"


def _evidence(r) -> str:
    """Short phrase showing WHERE on the label the allergen was found (the words the user should check)."""
    if not r.findings:
        return ""
    order = ["contains", "may_contain", "group", "unsure", "fuzzy"]
    f = sorted(r.findings, key=lambda x: order.index(x.kind))[0]
    return {"contains": f.text, "may_contain": f"may contain: {f.text}", "group": f"mentions: {f.text}",
            "unsure": f"{f.text} (source not stated)", "fuzzy": f"unclear word: {f.word.split(' (')[0]}"}[f.kind]


@dataclass
class Analysis:
    overall: str
    verdicts: dict[str, AllergyVerdict]
    ocr_text: str
    extraction: Extraction
    notes: list[str] = field(default_factory=list)
    photo_warnings: list[str] = field(default_factory=list)    # photo-quality tips (blur, dark, glare, small)


@lru_cache(maxsize=1)
def load_models():
    """(ML bundle, thresholds, line extractor) or Nones if not trained yet."""
    m = ROOT / "models"
    ml = joblib.load(m / "ml_model.joblib") if (m / "ml_model.joblib").exists() else None
    th = json.loads((m / "thresholds.json").read_text()) if (m / "thresholds.json").exists() else None
    ext = joblib.load(m / "extractor.joblib") if (m / "extractor.joblib").exists() else None
    return ml, th, ext


def _ml_positive(text: str, keys: list[str]) -> dict[str, float]:
    ml, th, _ = load_models()
    if ml is None or th is None:
        return {}
    X = ml["vectorizer"].transform([normalise(text)[:ml["max_chars"]]])
    out = {}
    for k in keys:
        if k in ml["models"]:
            p = float(ml["models"][k].predict_proba(X)[0, 1])
            if p >= th[k]:
                out[k] = p
    return out


def analyse_text(text: str, profile: list[Allergen], use_extraction: bool = True, use_ml: bool = True,
                 use_whole_text: bool = True, from_photo: bool = False, diets: list[str] | None = None) -> Analysis:
    text = text or ""
    _, _, line_model = load_models()
    ex = extract(text, line_model) if use_extraction else Extraction(text, "whole text", (0, len(text)))
    notes = []
    if from_photo and len(re.findall(r"[A-Za-z]", text)) < MIN_LETTERS:   # photos only: "Milk" typed is fine
        notes.append("Almost no text could be read. Take a sharper, closer photo, or type the ingredients.")
    elif from_photo:
        # Phase 4 showed SAFE-from-photo was wrong 10.7% of the time, so photos need extra caution.
        from .matcher import _word_counts
        from .ocr import READABLE_FOOD_WORDS, _food_word_score
        if _food_word_score(text, _word_counts()) < READABLE_FOOD_WORDS:
            notes.append("The photo could not be read well (few recognisable food words). "
                         "Retake it closer, straight and without glare, or correct the text.")
        elif ex.method == "whole text":
            notes.append("No ingredient list was found in the photo (no 'Ingredients' heading). "
                         "Check that the photo shows the ingredients, or correct the text.")

    main: CheckResult = check(ex.text, profile)
    whole: CheckResult | None = check(text, profile) if (use_whole_text and ex.method != "whole text") else None
    ml_keys = {a.key: (a.key if a.level == "core" else a.group) for a in profile if a.level in ("core", "member")}
    group_hits = _ml_positive(ex.text, sorted(set(ml_keys.values()))) if use_ml else {}
    ml_hits = {k: group_hits[g] for k, g in ml_keys.items() if g in group_hits}

    verdicts = {}
    for a in profile:
        r = main.per_allergen[a.key]
        status, reasons, evidence = r.status, [r.reason], _evidence(r)
        if not r.findings and a.level == "name":
            evidence = "not found (name search only)"
        elif not r.findings and a.level not in ("core", "member"):
            evidence = "not found (basic check)"
        elif status == SAFE:
            evidence = "not found"
        if status == SAFE and a.key in ml_hits:
            status = CAUTION
            reasons = [f"Possible {a.display_name.lower()}: our model thinks the text may contain it "
                       f"({ml_hits[a.key]:.0%} sure), maybe hidden by damaged text. Check the label."]
            evidence = "possibly there (unclear text)"
        if status == SAFE and whole is not None and whole.per_allergen[a.key].status != SAFE:
            status = CAUTION
            f = whole.per_allergen[a.key].findings
            word = f[0].word if f else a.display_name.lower()
            reasons = [f"'{word}' is mentioned elsewhere on the pack (outside the ingredient list). Check the label."]
            evidence = f"elsewhere on pack: {word}"
        if notes and status == SAFE:
            status = CAUTION
            reasons = ["Not checked: the label could not be read reliably (see the message above)."]
            evidence = "could not read the label"
        verdicts[a.key] = AllergyVerdict(a, status, reasons, evidence)

    # Diets (reference/DIET_RULEBOOK.md): ingredient list + the same whole-text and 'could not read' rules.
    from .diets import build_diet, check_diet
    for key in diets or []:
        d = build_diet(key)
        r = check_diet(main.parsed, d)
        status, reasons, evidence = r.status, [r.reason], r.evidence
        if status == SAFE and whole is not None and (w := check_diet(whole.parsed, d)).status != SAFE:
            status, evidence = CAUTION, f"elsewhere on pack: {w.evidence}"
            reasons = [f"'{w.evidence}' is mentioned elsewhere on the pack (outside the ingredient list). "
                       "Check the label."]
        if notes and status == SAFE:
            status, evidence = CAUTION, "could not read the label"
            reasons = ["Not checked: the label could not be read reliably (see the message above)."]
        verdicts[d.avoid.key] = AllergyVerdict(d.avoid, status, reasons, evidence)

    order = {SAFE: 0, CAUTION: 1, AVOID: 2}
    overall = max((v.status for v in verdicts.values()), key=order.get, default=CAUTION)
    return Analysis(overall, verdicts, text, ex, notes)


def analyse_photo(data: bytes, profile: list[Allergen], engine: str = "auto", **kw) -> Analysis:
    from .ocr import load_image, read_photo
    from .quality import photo_metrics, photo_warnings
    a = analyse_text(read_photo(data, engine=engine), profile, from_photo=True, **kw)
    a.photo_warnings = photo_warnings(photo_metrics(load_image(data)))
    return a
