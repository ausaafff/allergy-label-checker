# Rulebook for the AI-checked reference set

These are the **annotation guidelines**: fixed rules for deciding, by reading an ingredient list,
which of our 9 allergens a product **contains** or **may contain**. They were written *before* any
product was checked, so the decisions cannot drift to fit a particular answer.

**"Correct" means what the label text says**, not what is physically in the food.

## What to mark for each product

| Field | Meaning |
|---|---|
| `contains` | the allergen is an ingredient (including hidden names below), or the label says "contains X" |
| `may_contain` | only a precautionary warning: "may contain", "may contain traces of", "traces of", "made in a factory/facility that also handles/processes", "made on shared equipment with", "may be present" |
| `unsure` | cannot decide from the text (e.g. "lecithin" without a source, unreadable OCR). The app will treat unsure as **CAUTION** |
| `not_ingredients` | the text is not an ingredient list at all (junk OCR, marketing text, nutrition table only). Excluded from scoring |
| `notes` | short reason for anything non-obvious |

If an allergen is both an ingredient and in a "may contain" warning, mark only `contains`.
A sentence such as "Allergens: see ingredients in bold" adds nothing by itself.

## The 9 allergens and their hidden names

**milk**: milk (any animal: cow, goat, sheep, buffalo), cream, butter, buttermilk, cheese (all kinds),
whey, casein, caseinate, lactose, lactalbumin, milk solids, milkfat, milk powder, ghee, yogurt/yoghurt,
curd, paneer, khoa/mawa, kefir, skyr, custard, nougat (if made with milk), "dairy".
**Not milk:** cocoa butter, shea butter, peanut/nut butters, coconut milk/cream, cream of tartar, lactic acid,
lactate (calcium/sodium lactate), "dairy-free", "non-dairy" (unless a milk ingredient is also listed).

**egg**: egg (whole, white, yolk, powder, dried), albumen/egg albumin, ovalbumin, lysozyme (from egg), meringue,
mayonnaise (unless stated egg-free), egg noodles/egg pasta.
**Not egg:** "eggplant", "albumin" clearly from milk or blood.

**peanut**: peanut, groundnut, arachis oil, peanut butter, peanut flour, monkey nuts.

**tree_nuts**: almond, cashew, walnut, pecan, hazelnut/filbert, pistachio, macadamia, brazil nut, pine nut,
chestnut, praline/marzipan/frangipane (nut-based), nut oils (almond oil, walnut oil), "nuts" (unspecified).
**Not tree nuts:** coconut (not on the EU allergen list; the US FDA stopped counting it as a tree nut in 2025),
nutmeg, water chestnut, butternut squash, shea, peanut (separate allergen).

**soy**: soy, soya, soybean (incl. soybean oil), edamame, tofu, tempeh, miso, soy sauce/shoyu/tamari,
soy lecithin, soy protein, textured vegetable protein (TVP, if soy).
**Unsure:** "lecithin" or "vegetable oil" with no source given → `unsure: soy`
(only for lecithin; unspecified vegetable oil alone is **not** marked).

**wheat_gluten**: wheat (any form: flour, starch, bran, germ, gluten, protein), unspecified "flour" or "enriched flour"
(in English-language labels this means wheat flour), semolina, durum, spelt, kamut, emmer, farro, einkorn,
bulgur, couscous, seitan, triticale, barley, rye, malt / malt extract / malt vinegar / malted barley,
oats (unless labelled "gluten-free oats"), breadcrumbs, bread, pasta/noodles (unless made from rice/corn etc.),
brewer's yeast, beer.
**Not gluten:** buckwheat, rice, corn/maize, millet, sorghum, quinoa, amaranth, teff, tapioca, potato,
"gluten-free" items, maltodextrin and dextrose (unless "from wheat"), "modified starch" with no source.

**fish**: any fish (tuna, salmon, cod, anchovy, sardine, mackerel, pollock, hake, tilapia...), fish sauce, fish oil,
fish gelatin, surimi, Worcestershire sauce (contains anchovy, unless stated otherwise), caviar/roe.

**shellfish** (crustaceans + molluscs): shrimp, prawn, crab, lobster, crayfish/crawfish, langoustine, krill,
clam, mussel, oyster (incl. oyster sauce), scallop, squid/calamari, octopus, cuttlefish, snail/escargot, abalone.

**sesame**: sesame seeds, sesame oil, sesame paste, tahini/tahina, gingelly/til (Indian names), benne, halva/halwa
(sesame-based), za'atar (usually contains sesame).

## Process rules (to keep the check honest)
1. Check **blind**: the sheet shows only an ID and the text. No Open Food Facts tags, no model output,
   no reason why the product was chosen.
2. Read the **whole** text, not only the start.
3. If the text looks damaged by OCR and the decision depends on it, look at the ingredients photo.
4. Follow this rulebook even when it feels wrong in one case; write the doubt in `notes`.
5. Labels are committed to git **before** any evaluation, and never edited after results are seen.
   If a mistake is found later, it is logged in a separate corrections file, keeping the original.
