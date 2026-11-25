"""Diets (vegan, vegetarian, eggetarian, Jain, halal): follows reference/DIET_RULEBOOK.md (written first, frozen).

A diet is checked like an allergy, but with TWO name lists:
  avoid    -> AVOID   (clearly not allowed, e.g. gelatin for vegetarians)
  caution  -> CAUTION (depends how it was made, or followers disagree, e.g. E471)
Names come from (1) hand lists below (rulebook), (2) the Open Food Facts taxonomy vegan/vegetarian = no / maybe
(children inherit from parents), minus the rulebook's overrides (sugar ignored; natural flavouring only for vegan
and halal).

What diets do NOT use (rulebook "cannot check"): 'may contain' lines (cross-contamination in the factory),
slaughter method, hidden carriers. A misspelled AVOID word (OCR damage) gives CAUTION, like allergies.
A CAUTION word is ignored when the label names a plant/microbial source right there, e.g. "rennet (microbial)",
"vegetable mono- and diglycerides", or (halal) "gelatin (halal)".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

from .allergens import MEMBERS, Allergen, _clean, _taxonomy, core_allergens
from .matcher import AVOID, CAUTION, SAFE, _exact_matches, _fuzzy_matches, _word_counts
from .parser import ParsedLabel, parse

DIET_KEYS = ("vegan", "vegetarian", "eggetarian", "jain", "halal")

# Short definitions shown to the user (a diet means different things to different people).
DESCRIPTIONS = {
    "vegan": "No meat, fish, egg, milk, honey or other animal products.",
    "vegetarian": "No meat, fish or egg (Indian meaning). Milk and honey are fine.",
    "eggetarian": "Vegetarian, but eggs are fine.",
    "jain": "Vegetarian (no egg) plus no honey, alcohol, onion, garlic, potato or other root vegetables.",
    "halal": "No pork, blood or alcohol. Meat and gelatin need a halal certificate.",
}
CANNOT_CHECK = {
    "vegan": "We don't check sugar (some is filtered with bone char) or factory cross-contamination.",
    "vegetarian": "We don't check natural flavourings or factory cross-contamination.",
    "eggetarian": "We don't check natural flavourings or factory cross-contamination.",
    "jain": "Families differ (e.g. dried ginger, mushrooms); we don't check natural flavourings.",
    "halal": "We can't see how meat was slaughtered: look for a halal certificate.",
}

# ------------------------------------------------------------------ hand lists (rulebook)
_core = core_allergens()
_member_names = lambda group: [n for g, ns in MEMBERS.values() if g == group for n in ns]   # noqa: E731

MEAT = ["meat", "beef", "pork", "pig", "chicken", "mutton", "lamb", "goat meat", "veal", "turkey", "duck", "goose",
        "venison", "rabbit", "bacon", "ham", "gammon", "lard", "tallow", "suet", "dripping", "salami", "pepperoni",
        "chorizo", "prosciutto", "pancetta", "pork rind", "poultry", "chicken fat", "beef fat", "pork fat",
        "chicken stock", "beef stock", "chicken broth", "beef broth", "bone broth", "meat extract", "beef extract",
        "chicken extract", "chicken powder", "keema", "gelatin", "gelatine", "e441", "collagen", "blood",
        "animal fat", "animal rennet", "e542", "bone phosphate"]
FISH = list(_core["fish"].names) + _member_names("fish") + ["isinglass", "fish oil", "fish sauce", "dried fish"]
SHELLFISH = list(_core["shellfish"].names) + _member_names("shellfish") + ["krill", "scallop"]
EGG = list(_core["egg"].names) + ["e1105"]
MILK = list(_core["milk"].names) + ["e966", "lactitol"]
HONEY = ["honey", "royal jelly", "propolis", "beeswax", "e901"]
INSECT = ["carmine", "cochineal", "e120", "carminic acid"]
VEGAN_ONLY = ["shellac", "e904", "lanolin", "e913"]
# animal OR plant source possible -> CAUTION
ANIMAL_POSSIBLE = ["e471", "mono- and diglycerides", "mono and diglycerides", "monoglycerides", "diglycerides",
                   "e470", "e472", "e472a", "e472b", "e472c", "e472e", "e570", "stearic acid", "e631", "e627",
                   "e635", "disodium inosinate", "disodium guanylate", "e920", "l-cysteine", "cysteine",
                   "vitamin d3", "cholecalciferol", "rennet", "enzymes", "enzyme", "e422", "glycerol", "glycerine",
                   "glycerin", "omega-3"]
NATURAL_FLAVOUR = ["flavouring", "flavourings", "flavoring", "flavorings", "flavour", "flavor", "aroma", "aromas",
                   "natural flavouring", "natural flavourings", "natural flavour", "natural flavours",
                   "natural flavoring", "natural flavorings", "natural flavor", "natural flavors",
                   "natural aroma", "natural aromas"]
ALCOHOL = ["alcohol", "ethanol", "wine", "beer", "rum", "brandy", "liqueur", "whisky", "whiskey", "vodka", "sake",
           "mirin", "sherry", "port wine", "cider", "gin", "spirits", "cognac", "bourbon", "kirsch", "marsala"]
ROOTS = ["onion", "onion powder", "garlic", "garlic powder", "shallot", "leek", "spring onion", "scallion", "chives",
         "potato", "potato starch", "potato flakes", "sweet potato", "yam", "carrot", "radish", "beetroot", "beet",
         "turnip", "fresh ginger", "ginger paste", "fresh turmeric", "turmeric root", "cassava", "tapioca", "taro",
         "arbi", "pyaz", "pyaaz", "kanda", "lehsun", "lahsun", "lasun", "aloo", "batata", "gajar", "mooli",
         "shakarkand", "adrak", "jimikand", "suran"]
JAIN_CAUTION = ["ginger", "dried ginger", "ginger powder", "sonth", "saunth", "soonth", "turmeric", "haldi",
                "turmeric powder", "mushroom", "yeast", "yeast extract", "vinegar", "fermented", "miso", "tempeh"]
PORK = ["pork", "pig", "bacon", "ham", "gammon", "lard", "pork gelatin", "pork gelatine", "pork fat", "pepperoni",
        "salami", "chorizo", "prosciutto", "pancetta", "pork rind", "blood", "blood plasma", "black pudding"]
HALAL_MEAT = [m for m in MEAT if m not in PORK]

# look-alikes that are NOT the forbidden thing
NOT_NAMES = (list(_core["milk"].not_names) + list(_core["egg"].not_names) + [
    "sugar alcohol", "sugar alcohols", "cetyl alcohol", "alcohol-free", "alcohol free", "non-alcoholic",
    "wine vinegar", "cider vinegar", "apple cider vinegar", "root beer", "ginger beer", "rum flavour",
    "rum flavouring", "rum flavor", "brandy flavour", "honeydew", "honey melon", "vegetable gelatin",
    "vegetable gelatine", "vegan gelatin", "fish-free", "meat-free", "meat free", "chicken-free",
    "mock chicken", "vegetarian sausage", "meatless", "egg replacer", "ginkgo", "potato-free",
    "garlic-free", "onion-free", "port salut",
])
# qualifiers that tell us a CAUTION ingredient came from plants/microbes (checked in the item and the item after it)
PLANT_SOURCE = re.compile(r"\b(vegetable|vegetables|plant|plants|vegan|vegetarian|microbial|non-animal|"
                          r"non animal|fungal|palm|soy|soya|sunflower|rapeseed|canola|coconut|corn|maize|"
                          r"lichen|vitamin d2|from plants|plant-based|wheat|pea|rice|potato|groundnut|peanut|oat|almond|lentil|"
                          r"chickpea|bean|beans|faba|fava|hemp|quinoa|algae|algal)\b")
HALAL_SOURCE = re.compile(r"\b(halal|fish)\b")


# ------------------------------------------------------------------ Open Food Facts taxonomy
@lru_cache(maxsize=4)
def taxonomy_names(prop: str, value: str) -> tuple[str, ...]:
    """English names of every taxonomy ingredient whose `prop` (vegan / vegetarian) is `value` (no / maybe).
    'no' is inherited from parents (anything under 'pork' is pork). 'maybe' counts only where the taxonomy marks
    that exact ingredient: inherited 'maybe' made e.g. 'oil' and every fruit flavouring yellow (rulebook Changes,
    2026-11-26)."""
    tax = _taxonomy()

    @lru_cache(maxsize=None)
    def val(k: str, depth: int = 0) -> str | None:
        e = tax.get(k)
        if e is None or depth > 20:
            return None
        own = (e.get(prop) or {}).get("en")
        if own:
            return own
        parents = [val(p, depth + 1) for p in e.get("parents", []) or []]
        for v in ("no", "maybe", "yes"):          # most careful parent wins
            if v in parents:
                return v
        return None

    names = []
    for k, e in tax.items():
        n = (e.get("name") or {}).get("en")
        own = (e.get(prop) or {}).get("en")
        if n and (val(k) == value if value == "no" else own == value):
            names.append(n)
    return _clean(names)


IGNORED = {"sugar", "added sugar", "sugars", "cane sugar", "brown sugar", "icing sugar", "raw cane sugar"}


@dataclass(frozen=True)
class Diet:
    key: str
    display_name: str
    avoid: Allergen
    caution: Allergen
    halal: bool = False


def _lists(key: str) -> tuple[list[str], list[str]]:
    tax_no = lambda p: list(taxonomy_names(p, "no"))       # noqa: E731
    tax_maybe = lambda p: list(taxonomy_names(p, "maybe"))  # noqa: E731
    veg_avoid = MEAT + FISH + SHELLFISH + INSECT + tax_no("vegetarian")
    veg_caution = ANIMAL_POSSIBLE + tax_maybe("vegetarian")
    if key == "vegan":
        return (veg_avoid + EGG + MILK + HONEY + VEGAN_ONLY + tax_no("vegan"),
                ANIMAL_POSSIBLE + NATURAL_FLAVOUR + tax_maybe("vegan"))
    if key == "vegetarian":
        return veg_avoid + EGG, veg_caution
    if key == "eggetarian":
        return veg_avoid, veg_caution
    if key == "jain":
        return veg_avoid + EGG + HONEY + ALCOHOL + ROOTS, veg_caution + JAIN_CAUTION
    if key == "halal":
        return PORK + ALCOHOL, HALAL_MEAT + SHELLFISH + INSECT + ANIMAL_POSSIBLE + NATURAL_FLAVOUR + [
            "vanilla extract", "wine vinegar", "e120"]
    raise KeyError(key)


@lru_cache(maxsize=None)
def build_diet(key: str) -> Diet:
    key = key.strip().lower()
    if key not in DIET_KEYS:
        raise KeyError(f"Unknown diet: {key}")
    avoid, caution = _lists(key)
    allowed: set[str] = set(IGNORED)
    if key != "vegan" and key != "halal":
        allowed |= set(NATURAL_FLAVOUR)
    if key == "eggetarian":
        allowed |= set(_clean(EGG))
    if key == "halal":
        allowed |= set(_clean(FISH))           # fish is halal
    avoid = [n for n in _clean(avoid) if n not in allowed]
    caution = [n for n in _clean(caution) if n not in allowed and n not in avoid]
    name = {"jain": "Jain", "halal": "Halal"}.get(key, key.capitalize())
    nots = _clean(NOT_NAMES)
    return Diet(key, name,
                Allergen(f"diet_{key}", name, "diet", tuple(avoid), nots),
                Allergen(f"diet_{key}", name, "diet", tuple(caution), nots), halal=key == "halal")


@dataclass
class DietResult:
    diet: Diet
    status: str
    reason: str
    evidence: str
    findings: list[tuple[str, str, str]] = field(default_factory=list)   # (kind, word, item)


def _source_named(diet: Diet, items: list[str], i: int) -> bool:
    near = " ".join(items[i:i + 2])
    return bool(PLANT_SOURCE.search(near) or (diet.halal and HALAL_SOURCE.search(near)))


def check_diet(text_or_parsed, diet: Diet) -> DietResult:
    parsed = text_or_parsed if isinstance(text_or_parsed, ParsedLabel) else parse(text_or_parsed)
    items = list(parsed.ingredients) + list(parsed.contains_statement)   # NOT may-contain (cross-contamination)
    counts = _word_counts()
    found: list[tuple[str, str, str]] = []
    for i, item in enumerate(items):
        hits = _exact_matches(item, diet.avoid)
        if hits:
            found.append(("avoid", hits[0], item))
            continue
        soft = _exact_matches(item, diet.caution)
        if soft and not _source_named(diet, items, i):
            found.append(("caution", soft[0], item))
            continue
        for name, raw in _fuzzy_matches(item, diet.avoid, counts):
            found.append(("fuzzy", f"{raw} (looks like '{name}')", item))
            break

    n = diet.display_name
    avoid = [f for f in found if f[0] == "avoid"]
    if avoid:
        _, w, item = avoid[0]
        return DietResult(diet, AVOID, f"Not {n.lower() if n != 'Jain' else 'Jain'}: '{w}' found in '{item}'.",
                          item if w in item else w, found)
    if found:
        kind, w, item = found[0]
        why = ("the text may be damaged" if kind == "fuzzy" else
               "look for a halal certificate" if diet.halal and w in HALAL_MEAT else
               "it can come from animals or plants" if diet.key != "jain" or w not in JAIN_CAUTION else
               "Jain families differ on this")
        return DietResult(diet, CAUTION, f"Check '{item}': {why}.", item, found)
    if not items:
        return DietResult(diet, CAUTION, "No ingredients could be read.", "could not read", found)
    return DietResult(diet, SAFE, f"Nothing against your diet was found. {CANNOT_CHECK[diet.key]}", "nothing found",
                      found)
