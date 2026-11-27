# Diets: results (VALIDATION, 48,841 English ingredient lists)

Script: `scripts/7_features/evaluate_diets.py`. Rules: `reference/DIET_RULEBOOK.md`.

## 1. How often each colour is shown

| Diet | Red (AVOID) | Yellow (CAUTION) | Green (SAFE) |
|---|---|---|---|
| vegan | 52.0% | 17.5% | 30.4% |
| vegetarian | 26.8% | 20.0% | 53.2% |
| eggetarian | 18.2% | 24.6% | 57.2% |
| jain | 49.1% | 19.4% | 31.5% |
| halal | 8.5% | 47.0% | 44.5% |

## 2. Against Open Food Facts' analysis tags (same text + same taxonomy: agreement, not truth)

**vegan** (ours: vegan)

- OFF says NOT vegan: 22,570 lists. We warn (red or yellow): 22,448/22,570 (99.5%); red: 22,338/22,570 (99.0%).
- OFF says vegan: 23,710 lists. We say green: 13,618/23,710 (57.4%); red: 2,990/23,710 (12.6%).

**vegetarian (OFF allows egg)** (ours: eggetarian)

- OFF says NOT vegetarian (OFF allows egg): 7,052 lists. We warn (red or yellow): 6,945/7,052 (98.5%); red: 6,816/7,052 (96.7%).
- OFF says vegetarian (OFF allows egg): 38,062 lists. We say green: 25,407/38,062 (66.8%); red: 2,025/38,062 (5.3%).

Examples OFF calls non-vegan but we call green (first 8):

- `Com, sunflower oil, spices, salt and cayenne pepper. May also contains traces of peanuts, othernus gluten, soybeans and milk solids.`
- `Greengram dal (81.7%), Edible vegetable oil, Salt. Allergy advice: Made in a facility that processes Peanuts, Treenuts, Milk, Wheat and Sesame.`
- `You need to update the owners, the owners are the dairyfarms in iceland`
- `NUTRITION COCONUT MILK (76%) (Coconut Milk, Water), KHAO SOI CURRY SAUCE (23%) (Water, Lemongrass, Red Chilli, Rice Bran Oil, Shallots, Sugar, Salt, Garlic, Soy`
- `Italian Sun Ripened Tomatoes (61%), Olives (17%), Sunflower Oil, onion, Sundried Tomato, Raw Cane Sugar, Capers, Garlic, Sea Salt*, Lemon Juice, Parsley, Oregan`
- `re hydrated potato flakes (78%), wheat flour (gluten) with added calcium carbonate, iron, niacin (b3) and thiamine (b1)), vegetable oil (rapeseed), salt, raisin`
- `Huile Quel's PROTEIN BALLS kinner 5G Protein/Ball Less Than 140 Calories/Ball 468161 INGREDIENTS/ALLERGENS: NUTS (Cashew & Walnut). WHEAT, May contain BARLEY, P`
- `Acidity regulators: citric acid, sodium carbonates, bulking agent: sorbitols, vitamins (l-ascorbic acid, nicotinic acid amide, dl-alpha-tocopheryl acetate, d-pa`

## 3. Against claims printed on the pack (labels_tags; made by the maker)

| Pack says | Lists | Our diet | Red | Yellow | Green |
|---|---|---|---|---|---|
| en:vegan | 2,072 | vegan | 121/2,072 (5.8%) | 680/2,072 (32.8%) | 1,271/2,072 (61.3%) |
| en:vegetarian | 2,692 | eggetarian | 53/2,692 (2.0%) | 423/2,692 (15.7%) | 2,216/2,692 (82.3%) |
| en:halal | 399 | halal | 2/399 (0.5%) | 163/399 (40.9%) | 234/399 (58.6%) |

Pack says en:vegan but we say red (first 6, to read by hand):

- `Peanut ice cream (water, glucose syrup, peanut 8%, sugar, rapeseed oil, cocoa butter, fava bean flour (Finland), bulking agent (polydextrose), stabilizers (tara`
- `Faba bean flour, corn starch, faba bean protein, tapioca starch, potato protein, gluten-free oat protein concentrate, corn flour, sea salt, citric acid, soluble`
- `Dried cassava root, sunflower oil, goat cheese seasoning [goat cheese (goats milk, cheese cultures, salt, enzymes), nutritional yeast, salt], beet`
- `Sugar, Tapioca Starch, Dark Compound Choc Chips (18.8%) (Sugar, Vegetable Fat, Cocoa Powder, Emulsifier (sunflower lecithin)), Rice Flour, Alkalised Cocoa Powde`
- `water, sugar, japanese soy sauce (10%) [water, defatted soya beans, roasted wheat, salt, alcohol], modified maize eh soybean paste [water, soya beans, kice, sal`
- `NUTRITION INFORMATION Servings per pack: 6 Serving size: 20g Average Per Per Quantity Serve 100g Energy 228KJ 1140KJ Carbohydrates, total 12.06g 60.39 - Natural`

Pack says en:halal but we say red (first 6, to read by hand):

- `Spiral Pasta (50%) (Durum Wheat Semolina), Halal Certified Chicken Breast (25%), Cream (Milk) (Reduced Fat Cream, Thickeners (1422, Xanthan Gum, Carrageenan), E`
- `Corn starch vegetable oil (various amounts of pain, cotton, sunflower stee flaxseed, sage egg hazelnut (4.5%) rice flour, rice starch, thickeners (xanthan gum h`

## 4. Words that cause YELLOW (top 15 per diet)

'only reason' = the list would be green without this word. Full list: `reports/diet_caution_words.csv`.

**vegan**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| natural flavour | 1,898 (3.9%) | 1,318 |
| natural flavor | 1,757 (3.6%) | 1,340 |
| natural flavors | 1,609 (3.3%) | 1,286 |
| chocolate | 731 (1.5%) | 409 |
| enzymes | 441 (0.9%) | 135 |
| diglycerides | 412 (0.8%) | 126 |
| dough | 315 (0.6%) | 55 |
| alcohol | 288 (0.6%) | 179 |
| natural flavouring | 267 (0.5%) | 187 |
| monoglycerides | 257 (0.5%) | 78 |
| glycerin | 243 (0.5%) | 115 |
| glycerol | 200 (0.4%) | 63 |
| mono and diglycerides | 166 (0.3%) | 56 |
| natural flavourings | 155 (0.3%) | 102 |
| vitamin d3 | 147 (0.3%) | 50 |

**vegetarian**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| whey | 2,559 (5.2%) | 870 |
| cheese | 2,319 (4.7%) | 510 |
| enzymes | 2,150 (4.4%) | 422 |
| diglycerides | 1,201 (2.5%) | 539 |
| whey powder | 995 (2.0%) | 531 |
| mono and diglycerides | 787 (1.6%) | 288 |
| vitamin d3 | 589 (1.2%) | 389 |
| monoglycerides | 485 (1.0%) | 160 |
| glycerin | 449 (0.9%) | 290 |
| enzyme | 354 (0.7%) | 134 |
| disodium inosinate | 329 (0.7%) | 45 |
| glycerol | 305 (0.6%) | 194 |
| e471 | 295 (0.6%) | 104 |
| disodium guanylate | 230 (0.5%) | 13 |
| dairy | 202 (0.4%) | 91 |

**eggetarian**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| whey | 3,499 (7.2%) | 1,065 |
| cheese | 2,896 (5.9%) | 590 |
| enzymes | 2,625 (5.4%) | 467 |
| diglycerides | 1,830 (3.7%) | 685 |
| whey powder | 1,288 (2.6%) | 620 |
| mono and diglycerides | 1,089 (2.2%) | 365 |
| vitamin d3 | 721 (1.5%) | 414 |
| monoglycerides | 667 (1.4%) | 179 |
| glycerin | 639 (1.3%) | 329 |
| enzyme | 473 (1.0%) | 151 |
| glycerol | 420 (0.9%) | 226 |
| e471 | 391 (0.8%) | 123 |
| disodium inosinate | 356 (0.7%) | 53 |
| rennet | 266 (0.5%) | 85 |
| pasta | 262 (0.5%) | 82 |

**jain**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| whey | 1,815 (3.7%) | 591 |
| yeast | 1,704 (3.5%) | 722 |
| enzymes | 1,100 (2.3%) | 134 |
| cheese | 1,028 (2.1%) | 237 |
| vinegar | 984 (2.0%) | 517 |
| diglycerides | 929 (1.9%) | 338 |
| tapioca | 918 (1.9%) | 527 |
| whey powder | 717 (1.5%) | 360 |
| mono and diglycerides | 647 (1.3%) | 203 |
| vitamin d3 | 508 (1.0%) | 327 |
| turmeric | 433 (0.9%) | 139 |
| ginger | 401 (0.8%) | 269 |
| monoglycerides | 360 (0.7%) | 53 |
| glycerin | 325 (0.7%) | 167 |
| e471 | 244 (0.5%) | 78 |

**halal**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| natural flavour | 5,418 (11.1%) | 2,512 |
| natural flavor | 5,201 (10.6%) | 2,360 |
| natural flavors | 3,790 (7.8%) | 1,989 |
| enzymes | 3,151 (6.5%) | 1,205 |
| diglycerides | 1,944 (4.0%) | 448 |
| chicken | 1,463 (3.0%) | 459 |
| vanilla extract | 1,252 (2.6%) | 606 |
| mono and diglycerides | 1,202 (2.5%) | 245 |
| beef | 1,021 (2.1%) | 416 |
| gelatin | 1,005 (2.1%) | 234 |
| vitamin d3 | 866 (1.8%) | 226 |
| glycerin | 756 (1.5%) | 173 |
| monoglycerides | 739 (1.5%) | 131 |
| disodium inosinate | 606 (1.2%) | 21 |
| enzyme | 597 (1.2%) | 147 |

## 5. Words that cause RED (top 10 per diet, to spot wrong rules)

- **vegan:** milk (11,724), cream (4,329), whey (3,274), egg (3,001), cheese (2,995), butter (2,804), honey (1,928), pork (1,568), beef (1,472), whey powder (1,365)
- **vegetarian:** egg (3,744), pork (1,568), beef (1,473), egg white (1,238), egg yolk (1,193), chicken (1,139), gelatin (970), chicken breast (581), chicken fat (405), meat (354)
- **eggetarian:** pork (1,568), beef (1,473), chicken (1,140), gelatin (970), chicken breast (581), chicken fat (405), meat (355), chicken broth (353), fish (347), bacon (346)
- **jain:** garlic (6,722), onion (6,276), egg (3,741), garlic powder (3,157), onion powder (2,889), carrot (2,537), potato (2,140), honey (2,122), potato starch (2,042), pork (1,568)
- **halal:** pork (1,768), alcohol (724), wine (698), bacon (368), ham (222), pepperoni (218), pork fat (163), bourbon (151), beer (100), lard (87)
