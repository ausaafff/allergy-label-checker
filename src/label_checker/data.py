"""Shared helpers for loading the Open Food Facts data with DuckDB.

The data file has ~4.9 million rows, too many for 8 GB of RAM in pandas, so we
let DuckDB do the counting and only pull small results into Python.
"""
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[2]
PRODUCTS = ROOT / "data" / "raw" / "off_products.parquet"

# Our 9 allergens -> the names Open Food Facts uses in `allergens_en` / `traces_en`.
# (Open Food Facts calls tree nuts "nuts" and splits shellfish in two.)
# IMPORTANT: use `allergens_en`, not `allergens` (that one is only hand-typed and mostly empty).
ALLERGEN_TAGS = {
    "milk": ["milk"],
    "egg": ["eggs"],
    "peanut": ["peanuts"],
    "tree_nuts": ["nuts"],
    "soy": ["soybeans"],
    "wheat_gluten": ["gluten"],
    "fish": ["fish"],
    "shellfish": ["crustaceans", "molluscs"],
    "sesame": ["sesame seeds"],
}

# A very simple "does this look English?" test. There is no language column,
# so we count common English food words vs common French/German/Spanish/
# Italian/Dutch food words. Rough, but easy to understand and check.
ENGLISH_WORDS = (
    r"\b(water|sugar|salt|flour|oil|milk|wheat|and|powder|natural|flavou?r|acid|"
    r"contains|vegetable|starch|cream|butter|egg|soy|corn|rice|extract|dried)\b"
)
OTHER_LANG_WORDS = (
    r"\b(eau|sucre|sel|farine|huile|lait|et|de|du|des|zucker|wasser|salz|mehl|und|"
    r"azúcar|agua|aceite|harina|leche|y|zucchero|acqua|farina|olio|suiker|"
    # Nordic / Polish / Portuguese / Finnish / Czech words that slipped through at first
    r"og|och|med|vann|vatten|sukker|socker|mel|olje|olja|hvete|vete|sokeri|vesi|"
    r"açúcar|água|cukier|woda|mąka|cukr|mleko|maito|mjölk|melk|smør|smör)\b"
)


# Words that appear in COSMETICS / toiletries (creams, shampoo, toothpaste) but not in food.
# Volunteers sometimes add these products to the food database by mistake.
# A list with >= 2 of these words is treated as "not food" and removed.
COSMETIC_WORDS = (
    r"(\baqua\b|paraffinum|cetearyl|cetearil|ceteareth|steareth|isopropyl (myristate|palmitate)|"
    r"dimethicone|siloxane|siloxy|\bparfum\b|phenoxyethanol|laureth|polyisobutene|ethylhexyl|"
    r"\bpeg-[0-9]|\bppg-[0-9]|\bci [0-9]{5}|butylene glycol|hexylene glycol|methylparaben|"
    r"propylparaben|carbomer|cocamidopropyl|poloxamer|cocoamphodiacetate|butyrospermum|"
    r"olea europaea|aluminum chlorohydrate|petrolatum|alcohol denat|triisononanoin|isododecane|"
    r"betaine|glucoside|sodium cocoyl|lauroyl|coco-sulfate|hydrated silica|sodium fluoride|"
    r"sodium lauryl sulfate)"
)

def connect() -> duckdb.DuckDBPyConnection:
    """Open DuckDB and create two views (saved queries we can reuse by name):

    products       : every product, plus helper columns
    english_ingr   : only products whose ingredient list looks English
    """
    con = duckdb.connect()
    con.sql("SET enable_progress_bar = false")
    tag_cols = ",\n".join(
        f"list_has_any(allergen_list, {tags}) AS contains_{name},\n"
        f"        list_has_any(trace_list, {tags}) AS may_contain_{name}"
        for name, tags in ALLERGEN_TAGS.items()
    )
    con.sql(f"""
        CREATE VIEW products AS
        SELECT *,
            trim(coalesce(ingredients_text, '')) <> '' AS has_ingredients,
            len(regexp_extract_all(lower(coalesce(ingredients_text, '')), '{ENGLISH_WORDS}')) AS en_hits,
            len(regexp_extract_all(lower(coalesce(ingredients_text, '')), '{OTHER_LANG_WORDS}')) AS other_hits,
            regexp_extract(image_ingredients_url, 'ingredients_([a-z]{{2}})', 1) AS photo_lang
        FROM (
            SELECT *,
                string_split(lower(coalesce(allergens_en, '')), ',') AS allergen_list,
                string_split(lower(coalesce(traces_en, '')), ',') AS trace_list
            FROM read_parquet('{PRODUCTS}')
        )
    """)
    con.sql(f"""
        CREATE VIEW english_ingr AS
        SELECT *,
            {tag_cols}
        FROM products
        WHERE has_ingredients AND en_hits >= 2 AND en_hits > other_hits
    """)
    return con
