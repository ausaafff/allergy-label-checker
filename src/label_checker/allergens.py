"""Allergen definitions: for each allergy, the list of names to look for in an ingredient list.

Design (see CLAUDE.md, "user profile with ANY allergy"):
  * An allergy is just data: a list of NAMES that mean it, a list of NOT-names that look similar but are
    something else ("cocoa butter" is not milk), and UNSURE names ("lecithin" might be soy).
  * Our 9 CORE allergens come from reference/RULEBOOK.md (written before any checking) plus common
    Indian label names (added afterwards from general knowledge; listed separately below so this is visible).
  * Any OTHER allergy can be built from the Open Food Facts ingredient family tree, or from names the user types.
  * level = "core" (fully tested), "member" (one food inside a core group, e.g. cashew in tree nuts: uses the
    tested group knowledge, so it can be SAFE), "taxonomy" or "user" (not tested -> never shown as green SAFE).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TAXONOMY_FILE = ROOT / "data" / "raw" / "taxonomy" / "ingredients.json"


@dataclass(frozen=True)
class Allergen:
    key: str                      # e.g. "milk"
    display_name: str             # e.g. "Milk"
    level: str                    # "core" | "member" | "taxonomy" | "user" | "name" (typed name only, see below)
    names: tuple[str, ...]        # words/phrases that mean this allergen
    not_names: tuple[str, ...] = field(default_factory=tuple)     # look-alikes that are NOT it
    unsure_names: tuple[str, ...] = field(default_factory=tuple)  # might be it -> CAUTION
    group: str | None = None                                       # "member" allergies: the core group (e.g. tree_nuts)
    group_names: tuple[str, ...] = field(default_factory=tuple)   # general group words ("nuts") -> CAUTION


def _clean(words) -> tuple[str, ...]:
    """Lowercase, trim, remove duplicates, keep order."""
    seen, out = set(), []
    for w in words:
        w = " ".join(str(w).lower().split())
        if w and w not in seen:
            seen.add(w)
            out.append(w)
    return tuple(out)


# ---------------------------------------------------------------------------------------------
# The 9 core allergens (from reference/RULEBOOK.md). Singular forms are enough: the matcher also
# accepts simple plurals ("egg" matches "eggs", "almond" matches "almonds").
# ---------------------------------------------------------------------------------------------
_CORE = {
    "milk": dict(
        display_name="Milk",
        names=["nutella", "milk", "cream", "butter", "buttermilk", "cheese", "whey", "casein", "caseinate", "lactose",
               "lactalbumin", "milk solids", "milkfat", "milk fat", "butterfat", "butter fat", "butter oil",
               "milk powder", "ghee", "yogurt", "yoghurt", "curd", "paneer", "khoa", "mawa", "kefir", "skyr",
               "custard", "dairy", "creme fraiche", "crème fraîche", "half and half", "half & half",
               "mozzarella", "cheddar", "parmesan", "ricotta", "provolone", "romano", "asiago", "gouda",
               "brie", "feta", "mascarpone", "quark"],
        not_names=["cocoa butter", "cacao butter", "shea butter", "peanut butter", "nut butter", "almond butter",
                   "cashew butter", "sunflower butter", "sunflower seed butter", "seed butter", "coconut milk",
                   "coconut cream", "cream of tartar", "lactic acid", "lactate", "dairy-free", "dairy free",
                   "non-dairy", "nondairy", "milk thistle", "butternut", "butterscotch flavor",
                   "cream of coconut", "ice cream cone", "oat milk", "almond milk", "soy milk", "soya milk",
                   "rice milk", "cashew milk", "coconut milk powder", "butter bean", "butter beans",
                   "milkweed", "creamer substitute"],
    ),
    "egg": dict(
        display_name="Egg",
        names=["egg", "egg white", "egg yolk", "egg powder", "albumen", "egg albumin", "ovalbumin", "lysozyme",
               "meringue", "mayonnaise", "mayo", "egg noodle", "egg pasta"],
        not_names=["eggplant", "egg plant", "egg-free", "egg free", "eggless", "vegan mayo", "vegan mayonnaise"],
    ),
    "peanut": dict(
        display_name="Peanut",
        names=["peanut", "groundnut", "ground nut", "arachis oil", "arachis", "peanut butter", "peanut flour",
               "monkey nut"],
        not_names=["peanut-free", "peanut free"],
    ),
    "tree_nuts": dict(
        display_name="Tree nuts",
        names=["almond", "cashew", "walnut", "pecan", "hazelnut", "filbert", "pistachio", "macadamia",
               "brazil nut", "pine nut", "chestnut", "praline", "marzipan", "frangipane", "nut", "nut oil",
               "almond oil", "walnut oil", "tree nut", "nut paste", "gianduja",
               # gap found at the Phase 3 test (R154) and again on the student's photo (OCR "Soy&TreeNuts"):
               "treenut",
               # added after the 2026-11-27 review: a brand that IS hazelnut spread, used as an ingredient
               "nutella"],
        not_names=["coconut", "nutmeg", "water chestnut", "butternut", "doughnut", "donut", "peanut",
                   "ground nut", "groundnut", "monkey nut", "nut-free", "nut free", "shea nut", "nutrition",
                   "nutritional", "nutrient", "tiger nut", "betel nut", "areca nut", "kola nut", "cola nut",
                   ],
    ),
    "soy": dict(
        display_name="Soy",
        names=["soy", "soya", "soybean", "soy bean", "soya bean", "edamame", "tofu", "tempeh", "miso",
               "soy sauce", "shoyu", "tamari", "soy lecithin", "soya lecithin", "soy protein",
               "textured vegetable protein", "tvp"],
        not_names=["soy-free", "soy free"],
        unsure_names=["lecithin", "lecithins", "lecithen"],   # only when no source is given (handled by matcher)
    ),
    "wheat_gluten": dict(
        display_name="Wheat / gluten",
        names=["wheat", "gluten", "flour", "enriched flour", "semolina", "durum", "spelt", "kamut", "emmer",
               "farro", "einkorn", "bulgur", "couscous", "seitan", "triticale", "barley", "rye", "malt",
               "malt extract", "malt vinegar", "malted barley", "oat", "oats", "breadcrumb", "bread crumb",
               "bread", "pasta", "noodle", "brewer's yeast", "beer", "ale", "graham",
               # EU wording; gap found at the Phase 3 test (R146 "cereals" in a warning):
               "cereals containing gluten", "cereal containing gluten", "gluten cereals",
               # Indian label names (added from general knowledge, after the rulebook):
               "maida", "atta", "sooji", "suji", "rava", "dalia"],
        not_names=["buckwheat", "rice flour", "corn flour", "cornflour", "maize flour", "potato flour",
                   "tapioca flour", "chickpea flour", "gram flour", "coconut flour", "almond flour",
                   "soy flour", "soya flour", "rice noodle", "rice pasta", "corn pasta", "gluten-free",
                   "gluten free", "gluten-free oats", "gluten free oats", "maltodextrin", "maltitol", "maltose",
                   "malic acid", "isomalt", "dextrose", "glucose", "pea flour", "lentil flour", "bean flour",
                   "cassava flour", "sorghum flour", "millet flour", "quinoa flour", "teff flour", "oat milk",
                   "jowar flour", "bajra flour", "ragi flour", "besan", "arrowroot flour", "banana flour",
                   "flour treatment agent", "glass noodle", "konjac noodle", "shirataki",
                   # non-wheat flours found while checking VALIDATION labels:
                   "buckwheat flour", "mustard flour", "peanut flour", "linseed flour", "flaxseed flour",
                   "flax flour", "konjac flour", "masa flour", "corn masa flour", "guar flour", "nut flour",
                   "seed flour", "hemp flour", "sunflower flour", "pumpkin seed flour", "carob flour",
                   "locust bean flour", "lupin flour", "fava bean flour", "plantain flour", "cricket flour",
                   "gluten-free flour", "gluten free flour", "gluten-free flour blend", "gluten free flour blend",
                   "chestnut flour", "tiger nut flour", "water chestnut flour", "glutinous rice",
                   "glutinous rice flour", "ginger ale"],
    ),
    "fish": dict(
        display_name="Fish",
        names=["fish", "tuna", "salmon", "cod", "anchovy", "anchovies", "sardine", "mackerel", "pollock",
               "hake", "tilapia", "haddock", "herring", "trout", "bream", "sea bass", "bass", "halibut",
               "sole", "plaice", "pangasius", "basa", "catfish", "carp", "snapper", "swordfish", "whitefish",
               "fish sauce", "fish oil", "fish gelatin", "fish gelatine", "surimi", "worcestershire",
               "worcester sauce", "caviar", "roe", "nuoc mam", "bonito", "katsuobushi", "dashi",
               # more species (gap found on VALIDATION labels: whiting, pike, pollack, codfish were missed):
               "whiting", "pike", "pollack", "codfish", "coley", "saithe", "perch", "sprat", "pilchard", "eel",
               "monkfish", "mahi mahi", "grouper", "turbot", "flounder", "dory", "john dory", "cusk", "ling",
               "kipper", "lox", "gravlax", "bacalao", "white fish", "redfish", "rockfish", "zander", "walleye",
               "barramundi", "sea bream", "dorado", "sturgeon", "shad", "smelt", "capelin", "orange roughy",
               "hoki", "skate", "ray fish", "milkfish", "rohu", "hilsa", "pomfret", "seer fish", "bombay duck",
               "machli", "anchoa", "fish extract", "fish powder", "fish stock", "fish protein"],
        not_names=["fish-free", "shellfish", "starfish", "jellyfish", "crayfish", "catfish-free",
                   "sole proprietor", "solely", "bass guitar"],
    ),
    "shellfish": dict(
        display_name="Shellfish",
        names=["shellfish", "crustacean", "crustacea", "mollusc", "mollusk", "shrimp", "prawn", "crab",
               "lobster", "crayfish", "crawfish", "langoustine", "krill", "clam", "mussel", "oyster",
               "oyster sauce", "scallop", "squid", "calamari", "octopus", "cuttlefish", "snail", "escargot",
               "abalone",
               # Indian label name:
               "jhinga"],
        not_names=["shell calcium", "calcinated shell", "oyster mushroom", "crab apple", "crabapple"],
    ),
    "sesame": dict(
        display_name="Sesame",
        names=["sesame", "sesame seed", "sesame oil", "sesame paste", "tahini", "tahina", "gingelly", "til",
               "benne", "halva", "halwa", "za'atar", "zaatar", "sesam"],
        not_names=["til date", "until"],
    ),
}


def core_allergens() -> dict[str, Allergen]:
    return {key: Allergen(key=key, display_name=d["display_name"], level="core", names=_clean(d["names"]),
                          not_names=_clean(d.get("not_names", [])), unsure_names=_clean(d.get("unsure_names", [])))
            for key, d in _CORE.items()}


CORE_KEYS = tuple(_CORE)


# ---------------------------------------------------------------------------------------------
# Any other allergy: Open Food Facts ingredient family tree, or names the user types.
# ---------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _taxonomy() -> dict:
    if not TAXONOMY_FILE.exists():
        return {}
    return json.loads(TAXONOMY_FILE.read_text())


def _english_names(entry: dict) -> list[str]:
    names = []
    if entry.get("name", {}).get("en"):
        names.append(entry["name"]["en"])
    names += entry.get("synonyms", {}).get("en", []) or []
    return names


def taxonomy_names(term: str) -> list[str]:
    """All English names of an ingredient and everything below it in the Open Food Facts family tree."""
    tax = _taxonomy()
    if not tax:
        return []
    term = term.strip().lower()
    start = [k for k, v in tax.items() if k == f"en:{term.replace(' ', '-')}"
             or term in [n.lower() for n in _english_names(v)]]
    children: dict[str, list[str]] = {}
    for k, v in tax.items():
        for p in v.get("parents", []) or []:
            children.setdefault(p, []).append(k)
    seen, stack = set(start), list(start)
    while stack:
        for c in children.get(stack.pop(), []):
            if c not in seen:
                seen.add(c)
                stack.append(c)
    names = []
    for k in seen:
        names += _english_names(tax[k])
    return names


# ---------------------------------------------------------------------------------------------
# Single foods INSIDE one of our 9 tested groups (found on the student's phone: "cashew" was treated as an
# unknown allergy with one name). Each gets its own names (incl. Indian names) and is linked to its group:
#   its own names            -> AVOID ("roasted cashews")
#   general group words      -> CAUTION ("may contain nuts" may include cashew)
#   nothing from the group   -> SAFE is allowed (the tested group check found nothing)
# ---------------------------------------------------------------------------------------------
MEMBERS = {
    # tree nuts
    "cashew": ("tree_nuts", ["cashew", "cashew nut", "cashew paste", "cashew butter", "cashew milk", "kaju"]),
    "almond": ("tree_nuts", ["almond", "almond flour", "almond oil", "almond butter", "almond milk", "almond paste",
                             "marzipan", "frangipane", "amaretto", "badam"]),
    "walnut": ("tree_nuts", ["walnut", "walnut oil", "akhrot"]),
    "pistachio": ("tree_nuts", ["pistachio", "pista"]),
    "hazelnut": ("tree_nuts", ["hazelnut", "filbert", "gianduja", "hazelnut paste", "nutella"]),
    "pecan": ("tree_nuts", ["pecan"]),
    "macadamia": ("tree_nuts", ["macadamia"]),
    "brazil nut": ("tree_nuts", ["brazil nut"]),
    "pine nut": ("tree_nuts", ["pine nut", "pignoli", "pinoli", "chilgoza"]),
    # shellfish
    "shrimp": ("shellfish", ["shrimp", "prawn", "jhinga", "shrimp paste", "shrimp powder"]),
    "crab": ("shellfish", ["crab", "crab meat", "crab extract"]),
    "lobster": ("shellfish", ["lobster", "langoustine"]),
    "oyster": ("shellfish", ["oyster", "oyster sauce", "oyster extract"]),
    "mussel": ("shellfish", ["mussel"]),
    "clam": ("shellfish", ["clam", "clam juice"]),
    "squid": ("shellfish", ["squid", "calamari", "cuttlefish"]),
    # fish
    "salmon": ("fish", ["salmon"]),
    "tuna": ("fish", ["tuna", "bonito"]),
    "cod": ("fish", ["cod", "codfish", "bacalao"]),
    "anchovy": ("fish", ["anchovy", "anchovies", "worcestershire", "worcester sauce", "fish sauce"]),
}
MEMBER_ALIASES = {"cashews": "cashew", "cashew nut": "cashew", "cashew nuts": "cashew", "kaju": "cashew",
                  "almonds": "almond", "badam": "almond", "walnuts": "walnut", "akhrot": "walnut",
                  "pistachios": "pistachio", "pista": "pistachio", "hazelnuts": "hazelnut", "pecans": "pecan",
                  "brazil nuts": "brazil nut", "pine nuts": "pine nut", "prawn": "shrimp", "prawns": "shrimp",
                  "shrimps": "shrimp", "jhinga": "shrimp", "crabs": "crab", "lobsters": "lobster",
                  "oysters": "oyster", "mussels": "mussel", "clams": "clam", "calamari": "squid"}
GROUP_WORDS = {
    "tree_nuts": ["nut", "tree nut", "treenut", "nut oil", "nut paste", "mixed nuts", "praline"],
    "shellfish": ["shellfish", "crustacean", "crustacea", "mollusc", "mollusk", "seafood"],
    "fish": ["fish", "fish oil", "fish gelatin", "fish gelatine", "fish extract", "fish stock", "fish protein",
             "surimi", "seafood"],
}


def _member_allergen(member: str, extra_names: list[str] | None) -> Allergen:
    group, names = MEMBERS[member]
    core = core_allergens()[group]
    others = [n for m, (g, ns) in MEMBERS.items() if g == group and m != member for n in ns]
    # look-alikes: the group's look-alikes + the OTHER members' names (so "nut" inside "brazil nut" is not
    # read as a general nut word when the allergy is cashew)
    return Allergen(key=member.replace(" ", "_"), display_name=member.capitalize(), level="member",
                    names=_clean(names + list(extra_names or [])), not_names=_clean(list(core.not_names) + others),
                    group=group, group_names=_clean(GROUP_WORDS[group]))


def build_allergen(name: str, extra_names: list[str] | None = None) -> Allergen:
    """Turn whatever the user typed into an Allergen.

    Core allergens (e.g. "milk", "sesame", "tree nuts") get the full tested definition.
    Anything else uses the Open Food Facts family tree + the user's own extra names (level is never "core").
    """
    key = name.strip().lower().replace(" ", "_").replace("/", "_")
    aliases = {"wheat": "wheat_gluten", "gluten": "wheat_gluten", "wheat_gluten": "wheat_gluten",
               "eggs": "egg", "peanuts": "peanut", "nuts": "tree_nuts", "tree_nut": "tree_nuts",
               "soya": "soy", "soybean": "soy", "soybeans": "soy", "shellfish": "shellfish",
               "crustaceans": "shellfish", "molluscs": "shellfish", "dairy": "milk"}
    key = aliases.get(key, key)
    member = MEMBER_ALIASES.get(name.strip().lower(), name.strip().lower())
    if member in MEMBERS:
        return _member_allergen(member, extra_names)
    core = core_allergens()
    if key in core:
        a = core[key]
        if extra_names:
            a = Allergen(a.key, a.display_name, a.level, _clean(list(a.names) + extra_names), a.not_names,
                         a.unsure_names)
        return a
    from_tree = taxonomy_names(name)
    names = _clean([name] + from_tree + (extra_names or []))
    return Allergen(key=key, display_name=name.strip().capitalize(),
                    level="taxonomy" if from_tree else "user", names=names)


# ---------------------------------------------------------------------------------------------
# Ready-made name lists for common allergies OUTSIDE the core 9 (shown to the user, who can edit them).
# From general knowledge; measured on VALIDATION in scripts/2_rules/evaluate_other_allergens.py and
# scripts/2_rules/evaluate_indian_allergens.py. These are still "not fully checked" (never green when not found).
# ---------------------------------------------------------------------------------------------
PRESET_NAMES = {
    "mustard": ["mustard", "mustard seed", "mustard oil", "mustard flour", "rai", "sarson"],
    "celery": ["celery", "celeriac", "celery seed", "celery salt", "celery powder"],
    "lupin": ["lupin", "lupine", "lupin flour", "lupine flour", "lupin protein", "lupini"],
    "sulphites": ["sulphites", "sulfites", "sulphite", "sulfite", "sulphur dioxide", "sulfur dioxide",
                  "metabisulphite", "metabisulfite", "bisulphite", "bisulfite", "e220", "e221", "e222", "e223",
                  "e224", "e225", "e226", "e227", "e228"],
    "chickpea": ["chickpea", "besan", "gram flour", "bengal gram", "chana", "chana dal", "kabuli chana",
                 "garbanzo", "chick pea"],
    "lentils": ["lentil", "masoor", "masoor dal", "masur", "red lentil", "green lentil", "brown lentil"],
    "black gram": ["black gram", "urad", "urad dal", "urd", "black matpe", "black lentil"],
    "buckwheat": ["buckwheat", "kuttu", "kuttu atta", "buckwheat flour", "kotu"],
    "coconut": ["coconut", "copra", "nariyal", "desiccated coconut", "coconut oil", "coconut milk"],
    "corn": ["corn", "maize", "cornflour", "corn starch", "cornstarch", "makka", "polenta"],
}


def build_profile_allergen(name: str, extra_names: list[str] | None = None) -> Allergen:
    """Like build_allergen, but also adds the ready-made name list when one exists."""
    key = name.strip().lower()
    preset = PRESET_NAMES.get(key, [])
    a = build_allergen(name, extra_names=preset + list(extra_names or []))
    if a.level == "user" and not preset:
        # No food family and no ready-made list (e.g. paraben, nickel, latex): we only know the typed words.
        # -> also found INSIDE longer words ('paraben' in 'methylparaben'), and never green (review 2026-11-27)
        a = Allergen(a.key, a.display_name, "name", a.names, a.not_names, a.unsure_names)
    return a
