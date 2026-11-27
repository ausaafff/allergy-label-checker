"""Web API (back end) for the mobile app.  Run:  .venv/bin/uvicorn label_checker.api:app --reload

Endpoints (each is one address the phone page can call):
  GET  /api/health          -> is the server up, which OCR engine is used
  GET  /api/allergens       -> the 9 core allergens + ready-made lists for other common allergies
  POST /api/allergy-names   -> the list of names we will search for, for ANY allergy the user types
  POST /api/check-text      -> check an ingredient text (e.g. after the user corrected the OCR text)
  POST /api/check-photo     -> photo -> OCR -> ingredient list -> check
  POST /api/check-barcode   -> barcode -> Open Food Facts database -> check (only the barcode is sent to OFF)
  POST /api/check-medicine  -> medicine label text -> drug allergies (2022 guideline rules) + food + diets
  POST /api/drug-allergy    -> what a typed drug allergy covers (drug, family)

Privacy (rule 2): photos are read into memory, processed, and dropped; request bodies are never logged. Uploads
stay in memory (spool limit raised below); Tesseract itself needs a temporary image file, deleted right after
reading. Profiles live on the phone; the server receives only the allergy names per request.
"""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.formparsers import MultiPartParser
from pydantic import BaseModel, Field, field_validator, model_validator

from . import barcode as bc
from . import medicines as med
from .diets import CANNOT_CHECK, DESCRIPTIONS, DIET_KEYS, build_diet
from .allergens import CORE_KEYS, MEMBERS, PRESET_NAMES, build_profile_allergen, core_allergens
from .ocr import default_engine
from .pipeline import Analysis, analyse_photo, analyse_text, load_models

DISCLAIMER = "Not medical advice. Always check the real label."
CREDITS = ("Food data and photos: Open Food Facts (openfoodfacts.org, ODbL / CC BY-SA). "
           "Ingredient-list detection data: Open Food Facts ingredient-detection dataset (CC BY-SA 4.0). "
           "This product uses publicly available data from the U.S. National Library of Medicine (NLM), National "
           "Institutes of Health; NLM is not responsible for the product and does not endorse it. "
           "Medicine rules: Drug allergy: a 2022 practice parameter update (Khan DA et al., J Allergy Clin Immunol "
           "2022;150:1333-93).")
MEDICINE_DISCLAIMER = "Not medical advice. Always ask your doctor or pharmacist before taking a medicine."
DRUG_PRESETS = [("penicillin", "Penicillin", "Penicillins, e.g. amoxicillin"),
                ("cephalosporin", "Cephalosporins", "e.g. cefalexin, cefixime"),
                ("sulfa", "Sulfa antibiotics", "e.g. co-trimoxazole"),
                ("nsaid", "Aspirin / NSAIDs", "e.g. ibuprofen, diclofenac"),
                ("quinolone", "Quinolones", "e.g. ciprofloxacin"),
                ("macrolide", "Macrolides", "e.g. azithromycin")]
MAX_PHOTO_BYTES = 15 * 1024 * 1024
WEB = Path(__file__).resolve().parents[2] / "web"

MultiPartParser.spool_max_size = MAX_PHOTO_BYTES + 1   # default 1 MB: bigger uploads went to a temp file
app = FastAPI(title="Allergy Label Risk Checker", docs_url="/api/docs")


class AllergyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    extra_names: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("extra_names")
    @classmethod
    def short_extra_names(cls, v):
        if any(len(n) > 60 for n in v):
            raise ValueError("Other names must be at most 60 characters.")
        return v


def _check_diets(v: list[str]) -> list[str]:
    v = [d.strip().lower() for d in v]
    bad = [d for d in v if d not in DIET_KEYS]
    if bad:
        raise ValueError(f"Unknown diet(s): {', '.join(bad)}. Choose from: {', '.join(DIET_KEYS)}.")
    return list(dict.fromkeys(v))


class ProfileIn(BaseModel):
    """What to check: allergies and/or diets (at least one of them)."""
    allergies: list[AllergyIn] = Field(default_factory=list, max_length=40)
    diets: list[str] = Field(default_factory=list, max_length=len(DIET_KEYS))
    drug_allergies: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("drug_allergies")
    @classmethod
    def short_names(cls, v):
        v = [d.strip() for d in v if d.strip()]
        if any(len(d) > 60 for d in v):
            raise ValueError("Drug names must be at most 60 characters.")
        return list(dict.fromkeys(v))

    @field_validator("diets")
    @classmethod
    def known_diets(cls, v):
        return _check_diets(v)

    @model_validator(mode="after")
    def something_to_check(self):
        if not self.allergies and not self.diets and not self.drug_allergies:
            raise ValueError("Choose at least one allergy or diet.")
        return self


class CheckTextIn(ProfileIn):
    text: str = Field(max_length=20_000)
    from_photo: bool = False


def _profile(allergies: list[AllergyIn]):
    return [build_profile_allergen(a.name, a.extra_names) for a in allergies]


def _result(a: Analysis, engine: str | None = None) -> dict:
    core = [v.allergen.display_name for v in a.verdicts.values() if v.allergen.level in ("core", "member", "diet")]
    return {
        "overall": a.overall,
        "verdicts": [{"key": k, "name": v.allergen.display_name, "level": v.allergen.level, "status": v.status,
                      "reasons": v.reasons, "evidence": v.evidence} for k, v in a.verdicts.items()],
        "ocr_text": a.ocr_text,
        "ingredient_text": a.extraction.text,
        "list_found_by": a.extraction.method,
        "notes": a.notes,
        "photo_warnings": a.photo_warnings,
        "fully_checked": core,
        "ocr_engine": engine,
        "disclaimer": DISCLAIMER,
    }


@app.get("/api/health")
def health():
    ml, th, ext = load_models()
    engine = default_engine()
    # "phone": this server cannot read photos (e.g. Vercel, no Tesseract): the phone reads them and sends text.
    return {"ok": True, "ocr_engine": engine, "photo_ocr": "phone" if engine == "none" else "server",
            "ml_model": ml is not None, "list_finder": ext is not None}


@app.get("/api/allergens")
def allergens():
    core = core_allergens()
    return {"core": [{"key": k, "name": core[k].display_name} for k in CORE_KEYS],
            "members": [{"name": m, "group": core[g].display_name} for m, (g, _) in MEMBERS.items()],
            "presets": [{"name": n, "names": names} for n, names in PRESET_NAMES.items()],
            "diets": [{"key": k, "name": build_diet(k).display_name, "description": DESCRIPTIONS[k],
                       "not_checked": CANNOT_CHECK[k]} for k in DIET_KEYS],
            "drug_presets": [{"key": k, "name": n, "examples": e} for k, n, e in DRUG_PRESETS],
            "disclaimer": DISCLAIMER, "credits": CREDITS}


@app.post("/api/allergy-names")
def allergy_names(a: AllergyIn):
    al = build_profile_allergen(a.name, a.extra_names)
    note = ("Fully checked (tested on real data)." if al.level == "core" else
            f"Checked with our tested {al.group.replace('_', ' ')} knowledge: its own names give AVOID, general words "
            f"like '{al.group_names[0]}' give CAUTION." if al.level == "member" else
            "Name search only: we don't know other names for this, so if it is not found the app shows "
            "CAUTION. Add other names you know (ask your doctor)." if al.level == "name" else
            "Basic check: we search for the names below; if none is found the result can be green. "
            "Add other names you know (ask your doctor).")
    return {"key": al.key, "name": al.display_name, "level": al.level, "names": list(al.names), "note": note}


def _need_food(allergies, diets):
    """Food checks need a food allergy or a diet (medicine allergies alone gave an empty yellow card)."""
    if not allergies and not diets:
        raise HTTPException(422, "Add a food allergy or diet in My list, or switch to Medicine.")


@app.post("/api/check-text")
def check_text(body: CheckTextIn):
    _need_food(body.allergies, body.diets)
    return _result(analyse_text(body.text, _profile(body.allergies), from_photo=body.from_photo, diets=body.diets))


class DrugAllergyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@app.post("/api/drug-allergy")
def drug_allergy(body: DrugAllergyIn):
    al = med.build_drug_allergy(body.name)
    fams = [med.FAMILY_NAMES[f] for f in sorted(al.families)]
    known = med.is_known(al)
    note = (f"Also checks the rest of the family ({', '.join(fams)}) and known cross-reactions." if fams else
            "Checked by name only (not one of the drug families with known cross-reactions)." if known else
            "We don't know this medicine name (brand names are not in our list): it is searched for as typed, "
            "and a label without it shows 'Ask first'. Tip: add the active ingredient (e.g. amoxicillin) too.")
    return {"name": al.display_name, "drugs": sorted(al.drugs), "families": fams, "known": known, "note": note}


class CheckMedicineIn(ProfileIn):
    text: str = Field(max_length=20_000)
    from_photo: bool = False


def _medicine_result(a, label) -> dict:
    out = _result(a)
    out.update(kind="medicine", disclaimer=MEDICINE_DISCLAIMER,
               medicine={"actives": [label.printed.get(d, d) for d in label.actives],
                         "fillers_listed": label.fillers is not None})
    return out


@app.post("/api/check-medicine")
def check_medicine(body: CheckMedicineIn):
    a, label = med.analyse_medicine(body.text, drug_allergies=body.drug_allergies, food=_profile(body.allergies),
                                    diets=body.diets, from_photo=body.from_photo)
    return _medicine_result(a, label)


@app.post("/api/check-photo")
def check_photo(photo: UploadFile = File(...), allergies: str = Form("[]"), diets: str = Form("[]"),
                kind: str = Form("food"), drug_allergies: str = Form("[]")):
    # plain def: slow OCR runs in a worker thread instead of blocking every other request
    data = photo.file.read(MAX_PHOTO_BYTES + 1)           # in memory only
    if len(data) > MAX_PHOTO_BYTES:
        raise HTTPException(413, "Photo is too large (max 15 MB).")
    try:
        items = [AllergyIn(**x) for x in json.loads(allergies)]
        assert len(items) <= 40                            # same cap as ProfileIn
        diet_keys = _check_diets(json.loads(diets))
        drugs = [str(d)[:60] for d in json.loads(drug_allergies)][:20]
    except Exception:
        raise HTTPException(422, "Allergies must be a JSON list like [{\"name\": \"milk\"}], diets like [\"vegan\"].")
    if not items and not diet_keys and not drugs:
        raise HTTPException(422, "Choose at least one allergy or diet.")
    if kind != "medicine":
        _need_food(items, diet_keys)
    engine = default_engine()
    if engine == "none":
        del data
        raise HTTPException(503, "This server does not read photos; the phone reads them (see /api/health).")
    try:
        if kind == "medicine":
            from .ocr import read_photo
            a, label = med.analyse_medicine(read_photo(data, engine=engine), drug_allergies=drugs,
                                            food=_profile(items), diets=diet_keys, from_photo=True)
            result = _medicine_result(a, label)
        else:
            result = _result(analyse_photo(data, _profile(items), engine=engine, diets=diet_keys), engine)
    except Exception:
        raise HTTPException(422, "Could not read this image. Try a JPEG or PNG photo.")
    finally:
        del data                                          # drop the photo
    return result


class CheckBarcodeIn(ProfileIn):
    barcode: str = Field(min_length=1, max_length=20)


@app.post("/api/check-barcode")
def check_barcode(body: CheckBarcodeIn):
    _need_food(body.allergies, body.diets)
    code = body.barcode.strip()
    if not bc.valid_barcode(code):
        raise HTTPException(422, "That barcode was not read correctly. Try again, or scan the label.")
    try:
        p = bc.fetch_product(code)
    except ConnectionError:
        raise HTTPException(503, "The product database could not be reached. Try again, or scan the label.")
    if p is None:
        return {"found": False, "checkable": False, "barcode": code,
                "message": "This product is not in the Open Food Facts database yet. Scan the label instead."}
    if not bc.english_ingredients(p):
        info = bc.product_info(code, p, "")
        return {"found": True, "checkable": False, "barcode": code, "product": info.__dict__,
                "message": "This product has no English ingredient list in the database. Scan the label instead."}
    a, info = bc.analyse_product(code, p, _profile(body.allergies), diets=body.diets)
    return {"found": True, "checkable": True, "barcode": code, "product": info.__dict__,
            "source": "Open Food Facts database (typed by volunteers; may be out of date)", **_result(a)}


# The phone web page (front end) is served from /web if it exists.
if WEB.exists():
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")
