"""Barcode scan: barcode -> Open Food Facts database -> ingredient text -> our normal checker.

Why this is useful: the database text was typed in, so there are no OCR mistakes.
Why we still add safety rules: the database can be WRONG or OLD (recipes change, some entries are incomplete;
e.g. one popular spread's English text was just "sugar, palm oil" while its allergen tags said milk, nuts, soy).

Safety rules on top of the normal checker (a result can only get MORE careful, never less):
  1. Database allergen tag for your allergy, but the text has nothing          -> CAUTION ("sources disagree")
  2. Database "traces" tag for your allergy, text has nothing                  -> CAUTION ("may contain")
  3. Very short list (fewer than MIN_ITEMS ingredients) -> maybe incomplete     -> SAFE becomes CAUTION
  4. No English ingredient text / product not found -> not checked, scan the label instead.
MIN_ITEMS is a design choice (safety first), not a tuned number.
The entry's age is SHOWN (last-updated date) but does not change the result: an 'older than 5 years -> CAUTION'
rule fired on 37% of 300 validation products and caught no extra allergens (reports/barcode_results.md), so the
student chose to drop it (2026-11-26).

Privacy: only the barcode number is sent to Open Food Facts (never the user's allergies or photos).
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from .allergens import Allergen
from .matcher import AVOID, CAUTION, SAFE
from .pipeline import Analysis, AllergyVerdict, analyse_text

API = "https://world.openfoodfacts.org/api/v2/product/{code}?fields={fields}"
FIELDS = ("code,product_name,brands,lang,ingredients_text,ingredients_text_en,allergens_tags,traces_tags,"
          "last_modified_t,ingredients_analysis_tags")
USER_AGENT = "AllergyLabelChecker/1.0 (student project)"     # OFF asks apps to name themselves
MIN_ITEMS = 3
OLD_ENTRY_YEARS = 5          # only for reporting how many entries are old; does not change results

# Open Food Facts allergen tag(s) for each allergen key. Anything else: "en:<key>" (e.g. en:celery, en:mustard).
OFF_TAGS = {"milk": ["en:milk"], "egg": ["en:eggs"], "peanut": ["en:peanuts"], "tree_nuts": ["en:nuts"],
            "soy": ["en:soybeans"], "wheat_gluten": ["en:gluten"], "fish": ["en:fish"],
            "shellfish": ["en:crustaceans", "en:molluscs"], "sesame": ["en:sesame-seeds"],
            "sulphites": ["en:sulphur-dioxide-and-sulphites"], "lupin": ["en:lupin"]}


def valid_barcode(code: str) -> bool:
    """True for a real EAN-8 / UPC-A / EAN-13 / GTIN-14 number: right length AND correct last (check) digit.
    The check digit catches most camera misreads before we ask the database."""
    if not re.fullmatch(r"\d{8}|\d{12,14}", code or "") or set(code) == {"0"}:
        return False
    digits = [int(c) for c in code]
    body, check = digits[:-1], digits[-1]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return (10 - total % 10) % 10 == check


def fetch_product(code: str, timeout: float = 10.0) -> dict | None:
    """The product's database entry, or None if Open Food Facts does not know this barcode.
    Raises ConnectionError if the database cannot be reached."""
    req = urllib.request.Request(API.format(code=code, fields=FIELDS), headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:                 # OFF answers 404 for unknown products
            return None
        raise ConnectionError(f"Open Food Facts error {e.code}") from e
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise ConnectionError("Could not reach Open Food Facts") from e
    return data.get("product") if data.get("status") == 1 else None


def english_ingredients(p: dict) -> str:
    """English ingredient text, or '' (we only check English)."""
    text = (p.get("ingredients_text_en") or "").strip()
    if not text and p.get("lang") == "en":
        text = (p.get("ingredients_text") or "").strip()
    return text


def count_items(text: str) -> int:
    """Rough number of ingredients: pieces between commas/semicolons, brackets ignored."""
    flat = re.sub(r"\([^()]*\)|\[[^\[\]]*\]", " ", text)
    return len([x for x in re.split(r"[,;]", flat) if re.search(r"[A-Za-z]{2}", x)])


def _tags_for(a: Allergen) -> list[str]:
    key = a.group if a.level == "member" else a.key        # cashew -> tree nut tag "en:nuts"
    return OFF_TAGS.get(key, [f"en:{key.replace('_', '-')}"])


@dataclass
class ProductInfo:
    barcode: str
    name: str
    brand: str
    last_modified: str          # YYYY-MM-DD, '' if unknown
    age_years: float | None
    items: int
    url: str


def product_info(code: str, p: dict, text: str, now: float | None = None) -> ProductInfo:
    t = p.get("last_modified_t")
    now = time.time() if now is None else now
    return ProductInfo(
        barcode=code, name=(p.get("product_name") or "").strip(), brand=(p.get("brands") or "").split(",")[0].strip(),
        last_modified=time.strftime("%Y-%m-%d", time.gmtime(t)) if t else "",
        age_years=(now - t) / (365.25 * 86400) if t else None,
        items=count_items(text), url=f"https://world.openfoodfacts.org/product/{code}")


# Open Food Facts' own diet analysis: if it says "not vegan" but our check found nothing -> CAUTION.
# (OFF's vegetarian allows egg, so 'non-vegetarian' also means not vegetarian / eggetarian / Jain for us.)
OFF_DIET_NEG = {"diet_vegan": "en:non-vegan", "diet_vegetarian": "en:non-vegetarian",
                "diet_eggetarian": "en:non-vegetarian", "diet_jain": "en:non-vegetarian"}


def analyse_product(code: str, p: dict, profile: list[Allergen], now: float | None = None,
                    diets: list[str] | None = None) -> tuple[Analysis, ProductInfo]:
    """Check a database entry against the profile. The text is already the ingredient list, so no extraction."""
    text = english_ingredients(p)
    info = product_info(code, p, text, now)
    a = analyse_text(text, profile, use_extraction=False, diets=diets)

    notes = []
    if info.items < MIN_ITEMS:
        notes.append(f"The database lists only {info.items} ingredient(s); the entry may be incomplete. "
                     "Check the pack.")

    allergen_tags, trace_tags = set(p.get("allergens_tags") or []), set(p.get("traces_tags") or [])
    analysis_tags = set(p.get("ingredients_analysis_tags") or [])
    for key, v in a.verdicts.items():
        if v.status == AVOID:
            continue
        if v.allergen.level == "diet":
            if v.status == SAFE and OFF_DIET_NEG.get(key) in analysis_tags:
                a.verdicts[key] = AllergyVerdict(v.allergen, CAUTION, [
                    f"The database marks this product as {OFF_DIET_NEG[key][3:].replace('-', ' ')}, but we found "
                    "nothing in its ingredient text. Check the pack."], "database: " + OFF_DIET_NEG[key][3:])
            elif v.status == SAFE and notes:
                a.verdicts[key] = AllergyVerdict(v.allergen, CAUTION, [
                    "Nothing found in the database text, but the entry may be incomplete. Check the pack."],
                    "not found (database entry unsure)")
            continue
        tags = _tags_for(v.allergen)
        name = v.allergen.display_name.lower()
        if v.status == SAFE and allergen_tags.intersection(tags):
            a.verdicts[key] = AllergyVerdict(v.allergen, CAUTION, [
                f"The database marks this product as containing {name}, but its ingredient text does not mention "
                "it. The text may be incomplete. Check the pack."], "database tag: contains")
        elif v.status == SAFE and trace_tags.intersection(tags):
            a.verdicts[key] = AllergyVerdict(v.allergen, CAUTION, [
                f"The database says this product may contain traces of {name}. Check the pack."],
                "database tag: may contain")
        elif v.status == SAFE and notes:
            a.verdicts[key] = AllergyVerdict(v.allergen, CAUTION, [
                f"Not found in the database text, but the entry may be incomplete. Check the pack."],
                "not found (database entry unsure)")

    a.notes = notes + a.notes
    order = {SAFE: 0, CAUTION: 1, AVOID: 2}
    a.overall = max((v.status for v in a.verdicts.values()), key=order.get, default=CAUTION)
    return a, info
