# Diets: results (VALIDATION, 48,841 English ingredient lists)

Script: `scripts/7_features/evaluate_diets.py`. Rules: `reference/DIET_RULEBOOK.md`.

## 1. How often each colour is shown

| Diet | Red (AVOID) | Yellow (CAUTION) | Green (SAFE) |
|---|---|---|---|
| vegan | 52.0% | 26.4% | 21.6% |
| vegetarian | 26.8% | 31.9% | 41.3% |
| eggetarian | 18.2% | 37.8% | 44.0% |
| jain | 49.1% | 25.2% | 25.7% |
| halal | 8.5% | 52.6% | 38.9% |

## 2. Against Open Food Facts' analysis tags (same text + same taxonomy: agreement, not truth)

**vegan** (ours: vegan)

- OFF says NOT vegan: 22,570 lists. We warn (red or yellow): 22,488/22,570 (99.6%); red: 22,336/22,570 (99.0%).
- OFF says vegan: 23,710 lists. We say green: 9,893/23,710 (41.7%); red: 2,984/23,710 (12.6%).

**vegetarian (OFF allows egg)** (ours: eggetarian)

- OFF says NOT vegetarian (OFF allows egg): 7,052 lists. We warn (red or yellow): 6,958/7,052 (98.7%); red: 6,815/7,052 (96.6%).
- OFF says vegetarian (OFF allows egg): 38,062 lists. We say green: 19,638/38,062 (51.6%); red: 2,027/38,062 (5.3%).

Examples OFF calls non-vegan but we call green (first 8):

- `Com, sunflower oil, spices, salt and cayenne pepper. May also contains traces of peanuts, othernus gluten, soybeans and milk solids.`
- `Greengram dal (81.7%), Edible vegetable oil, Salt. Allergy advice: Made in a facility that processes Peanuts, Treenuts, Milk, Wheat and Sesame.`
- `You need to update the owners, the owners are the dairyfarms in iceland`
- `re hydrated potato flakes (78%), wheat flour (gluten) with added calcium carbonate, iron, niacin (b3) and thiamine (b1)), vegetable oil (rapeseed), salt, raisin`
- `Dehydrated Onion (24%), Cottonseed Oil (16%), Garlic (13%), Coriander Leaves (10%), Ginger, Tomato, Salt, Sugar, Coriander Seeds, Fennel Seeds, Red Chilli Powde`
- `ingredient/s contain wheat and soy products. manufactured on equipment that also processes products containing barley, rye, milk, egg and sesame seed`
- `boiled cannellini beans ingredientl: rehydrated beans, water, iodized sea salt 0.6% (sea salt, potassium iodate 0.007%), gluten-free, produced in a factory that`
- `cone shaped chip (corn flour, sugar, salt, rising agent [e500ii]), oils (canola, corn, and/or sunflower oil), salt allergen information: this product is process`

## 3. Against claims printed on the pack (labels_tags; made by the maker)

| Pack says | Lists | Our diet | Red | Yellow | Green |
|---|---|---|---|---|---|
| en:vegan | 2,072 | vegan | 120/2,072 (5.8%) | 1,024/2,072 (49.4%) | 928/2,072 (44.8%) |
| en:vegetarian | 2,692 | eggetarian | 52/2,692 (1.9%) | 872/2,692 (32.4%) | 1,768/2,692 (65.7%) |
| en:halal | 399 | halal | 3/399 (0.8%) | 227/399 (56.9%) | 169/399 (42.4%) |

Pack says en:vegan but we say red (first 6, to read by hand):

- `Peanut ice cream (water, glucose syrup, peanut 8%, sugar, rapeseed oil, cocoa butter, fava bean flour (Finland), bulking agent (polydextrose), stabilizers (tara`
- `Faba bean flour, corn starch, faba bean protein, tapioca starch, potato protein, gluten-free oat protein concentrate, corn flour, sea salt, citric acid, soluble`
- `Dried cassava root, sunflower oil, goat cheese seasoning [goat cheese (goats milk, cheese cultures, salt, enzymes), nutritional yeast, salt], beet`
- `Sugar, Tapioca Starch, Dark Compound Choc Chips (18.8%) (Sugar, Vegetable Fat, Cocoa Powder, Emulsifier (sunflower lecithin)), Rice Flour, Alkalised Cocoa Powde`
- `water, sugar, japanese soy sauce (10%) [water, defatted soya beans, roasted wheat, salt, alcohol], modified maize eh soybean paste [water, soya beans, kice, sal`
- `NUTRITION INFORMATION Servings per pack: 6 Serving size: 20g Average Per Per Quantity Serve 100g Energy 228KJ 1140KJ Carbohydrates, total 12.06g 60.39 - Natural`

Pack says en:halal but we say red (first 6, to read by hand):

- `dough for pizza 62% (wheat flour, water, salt, sugar, fresh yeast), sauce for pizza 14% (tomato sauce (tomato, water), sugar, salt, oregano, pepper, white onion`
- `Spiral Pasta (50%) (Durum Wheat Semolina), Halal Certified Chicken Breast (25%), Cream (Milk) (Reduced Fat Cream, Thickeners (1422, Xanthan Gum, Carrageenan), E`
- `Corn starch vegetable oil (various amounts of pain, cotton, sunflower stee flaxseed, sage egg hazelnut (4.5%) rice flour, rice starch, thickeners (xanthan gum h`

## 4. Words that cause YELLOW (top 15 per diet)

'only reason' = the list would be green without this word. Full list: `reports/diet_caution_words.csv`.

**vegan**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| juice | 3,404 (7.0%) | 1,446 |
| flavor | 2,536 (5.2%) | 1,250 |
| natural flavor | 1,613 (3.3%) | 724 |
| natural flavors | 1,444 (3.0%) | 600 |
| flavour | 794 (1.6%) | 355 |
| chocolate | 684 (1.4%) | 293 |
| flavouring | 667 (1.4%) | 247 |
| thiamin mononitrate | 643 (1.3%) | 207 |
| concentrate | 547 (1.1%) | 109 |
| mustard | 520 (1.1%) | 252 |
| fat | 515 (1.1%) | 180 |
| enzymes | 400 (0.8%) | 129 |
| diglycerides | 374 (0.8%) | 69 |
| protein | 331 (0.7%) | 82 |
| vitamin a | 317 (0.6%) | 34 |

**vegetarian**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| juice | 4,422 (9.1%) | 3,094 |
| whey | 2,314 (4.7%) | 471 |
| cheese | 2,251 (4.6%) | 382 |
| enzymes | 2,004 (4.1%) | 326 |
| fat | 1,552 (3.2%) | 612 |
| thiamin mononitrate | 1,181 (2.4%) | 420 |
| protein | 1,150 (2.4%) | 328 |
| diglycerides | 1,085 (2.2%) | 347 |
| vitamin a | 1,071 (2.2%) | 158 |
| whey powder | 921 (1.9%) | 310 |
| concentrate | 774 (1.6%) | 293 |
| mono and diglycerides | 684 (1.4%) | 206 |
| vitamin d3 | 534 (1.1%) | 82 |
| sauce | 518 (1.1%) | 171 |
| coating | 469 (1.0%) | 134 |

**eggetarian**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| juice | 4,921 (10.1%) | 3,306 |
| whey | 3,157 (6.5%) | 551 |
| cheese | 2,815 (5.8%) | 433 |
| enzymes | 2,450 (5.0%) | 358 |
| fat | 1,889 (3.9%) | 664 |
| thiamin mononitrate | 1,640 (3.4%) | 548 |
| diglycerides | 1,620 (3.3%) | 407 |
| vitamin a | 1,452 (3.0%) | 184 |
| protein | 1,441 (3.0%) | 399 |
| whey powder | 1,193 (2.4%) | 355 |
| mono and diglycerides | 948 (1.9%) | 261 |
| concentrate | 846 (1.7%) | 305 |
| vitamin d3 | 652 (1.3%) | 91 |
| monoglycerides | 602 (1.2%) | 92 |
| sauce | 594 (1.2%) | 184 |

**jain**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| juice | 2,320 (4.8%) | 1,523 |
| whey | 1,629 (3.3%) | 333 |
| yeast | 1,486 (3.0%) | 604 |
| fat | 1,253 (2.6%) | 481 |
| enzymes | 1,039 (2.1%) | 131 |
| cheese | 990 (2.0%) | 175 |
| vitamin a | 878 (1.8%) | 131 |
| protein | 858 (1.8%) | 226 |
| diglycerides | 841 (1.7%) | 243 |
| thiamin mononitrate | 832 (1.7%) | 240 |
| tapioca | 783 (1.6%) | 369 |
| vinegar | 735 (1.5%) | 318 |
| whey powder | 662 (1.4%) | 222 |
| mono and diglycerides | 561 (1.1%) | 153 |
| vitamin d3 | 458 (0.9%) | 69 |

**halal**

| Word | Yellow lists with it | Only reason |
|---|---|---|
| flavor | 7,278 (14.9%) | 3,299 |
| natural flavor | 4,754 (9.7%) | 2,108 |
| natural flavors | 3,364 (6.9%) | 1,716 |
| enzymes | 2,944 (6.0%) | 1,100 |
| flavour | 1,853 (3.8%) | 920 |
| diglycerides | 1,731 (3.5%) | 222 |
| flavouring | 1,634 (3.3%) | 855 |
| chicken | 1,347 (2.8%) | 354 |
| vanilla extract | 1,097 (2.2%) | 542 |
| mono and diglycerides | 1,049 (2.1%) | 169 |
| beef | 936 (1.9%) | 271 |
| gelatin | 886 (1.8%) | 108 |
| flavourings | 848 (1.7%) | 410 |
| vitamin d3 | 841 (1.7%) | 181 |
| flavoring | 695 (1.4%) | 290 |

## 5. Words that cause RED (top 10 per diet, to spot wrong rules)

- **vegan:** milk (11,720), cream (4,329), whey (3,273), egg (2,996), cheese (2,995), butter (2,803), honey (2,060), pork (1,568), beef (1,472), whey powder (1,364)
- **vegetarian:** egg (3,739), pork (1,568), beef (1,473), egg white (1,238), egg yolk (1,192), chicken (1,138), gelatin (967), chicken breast (580), chicken fat (405), meat (354)
- **eggetarian:** pork (1,568), beef (1,473), chicken (1,139), gelatin (967), chicken breast (580), chicken fat (405), meat (355), chicken broth (353), fish (347), bacon (346)
- **jain:** garlic (6,721), onion (6,276), egg (3,736), garlic powder (3,157), onion powder (2,889), carrot (2,537), potato (2,136), honey (2,120), potato starch (2,040), pork (1,568)
- **halal:** pork (1,768), alcohol (723), wine (698), bacon (374), ham (224), pepperoni (220), pork fat (163), bourbon (151), beer (100), lard (86)
