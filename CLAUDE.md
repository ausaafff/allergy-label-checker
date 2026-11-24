# CLAUDE.md: Project memory for Claude

## Current status
- **Phase 0 (Setup): DONE.**
- **Phase 1 (Data): IN PROGRESS.** Step 1 done: `scripts/download_data.py` -> `data/raw/off_products.parquet` (ALL 4,929,745 products, 12 columns, 631 MB; 26,388 India; 23,110 have no country). Student chose to keep all products instead of India + sample. Next: exploration notebook.

## Data source decision (important)
- The Hugging Face `food.parquet` (7.7 GB, 4,815 tiny row groups) was unusable over the network: remote DuckDB reads stalled for 3+ hours on this connection (~0.6 MB/s to HF).
- We use the official Open Food Facts CSV export instead (same data): `https://static.openfoodfacts.org/data/en.openfoodfacts.org.products.csv.gz` (~1.5 GB, tab-separated, no quoting), downloaded once with resumable curl, then filtered locally with DuckDB.
- Always check on long background jobs early (file size growing?) and never leave them unmonitored.
- Laptop has 8.6 GB RAM: never load all 4.9M rows into pandas; aggregate with DuckDB and only pull small results/samples.
- The CSV has no language column; `ingredients_text` can be in any language (we only handle English).
- DuckDB 2.x: relations have no `.fetchone()`; use `.fetchall()[0]`.

## Environment notes
- OS: macOS on Apple Silicon. Homebrew is at `/opt/homebrew`.
- Python: always use the project venv: `.venv/bin/python` (Python 3.12). The system default (pyenv 3.9) is too old, so don't use it.
- Tesseract 5.5.2 at `/opt/homebrew/bin/tesseract` (has `eng`, and `hin` for later).
- Smoke test: `.venv/bin/python scripts/check_setup.py`
- Pin new packages with exact versions in `requirements.txt`.
- Big data goes in `data/raw/` and `data/processed/`. These folders are gitignored, so never commit data or user photos.
- Git default branch: `main`.

---

## The original brief (saved word for word)

Hi! I'm a student and a BEGINNER. I'm building an ML project with your help, and I want to actually understand it, not just get code.

HOW I WANT YOU TO WORK
- Explain everything in simple words. When you use a technical term (OCR, parquet, precision, recall, train/test split), explain it in one sentence the first time.
- Work in SMALL steps. After each step, tell me: (1) what you did, (2) why, (3) what I should see or run, (4) what comes next. Then WAIT for me to say "continue".
- You run the commands and install things for me. If something needs my action (like installing a program), give me exact copy-paste steps for my operating system. Ask me which OS I use first.
- If something breaks, fix it yourself and briefly tell me what went wrong in plain language.
- Never invent data or numbers. Every result must come from running real code.
- Save our progress with git commits, with clear messages.
- At the end of each phase, give me a "Phase summary" and a 3-line "what I should be able to explain to my teacher".

THE PROJECT: Allergy Label Risk Checker
A web app where someone takes a photo of a food label and has a saved list of their allergies. The app reads the ingredients and shows a result: SAFE (green), CAUTION (yellow), or AVOID (red). It also says which ingredient caused the warning and why.

IMPORTANT RULES
1. Safety first: missing an allergen is much worse than a false alarm. If the app is unsure, it shows CAUTION.
2. Never save users' photos. Process them in memory only.
3. Show this notice in the app: "Not medical advice. Always check the real label."
4. Everything must be free: free tools and free data.
5. Start simple. Get a basic version working first, then improve it.

WHAT IT COVERS (to start)
Food labels in English, and 9 common allergens: milk, egg, peanut, tree nuts, soy, wheat/gluten, fish, shellfish, sesame. Medicines and Hindi come later, only if I say so.

THE DATA (real data, free)
We will use "Open Food Facts", a free public database of food products with ingredient lists and allergen tags. It is on Hugging Face: https://huggingface.co/datasets/openfoodfacts/product-database/resolve/main/food.parquet . It is very large, so use a tool called DuckDB to read only the part we need (products from India, plus a small sample from other countries). Look at the real column names yourself before using them. Also use the Open Food Facts "ingredient-detection" dataset later to find ingredient lists inside OCR text. If a download fails, tell me exactly what to download by hand. Do not make up fake data.

THE PLAN (do one phase at a time, and stop after each)

PHASE 0: Setup
Ask me my operating system. Create the project folders, a Python virtual environment, and a README. Check that Tesseract (the free OCR program that reads text from images) is installed, and help me install it if not. Create a CLAUDE.md file in the project that saves this whole brief so you remember it in future sessions.

PHASE 1: Get and understand the data
Download and filter the data. Make a notebook that shows me: how many products there are, how many have ingredient lists, how often each allergen appears, and a few messy examples. Explain what "label noise" means and why it matters here. Split the data into train / validation / test, and explain why we need three parts.

PHASE 2: A simple rule-based version (no machine learning yet)
Build (a) a list of allergens with their hidden names (for example, casein and whey mean milk), (b) a parser that splits an ingredient list into separate ingredients and spots phrases like "may contain", and (c) a matcher that finds allergens, including misspelled ones. Add the SAFE / CAUTION / AVOID logic. Write simple tests. Measure how well it works using precision and recall, and explain what those two words mean with an everyday example.

PHASE 3: Add machine learning
Train a small, simple model (TF-IDF with Logistic Regression) that recognizes allergen ingredients even when they are misspelled or damaged by OCR. Compare it with the Phase 2 version in a table, and tell me honestly which is better and why. Prefer high recall.

PHASE 4: Reading real photos
Build the photo part: clean up the image, run OCR, and find the ingredient list in the text. Test it on about 200 real product photos from Open Food Facts, then on my own photos (I'll add them later). Show me where it fails and why.

PHASE 5: The app
Build a simple web app with Streamlit: pick allergies, upload or take a photo, show the extracted text in a box I can EDIT (OCR makes mistakes), then show the colored result with reasons. Include the disclaimer and a credit to Open Food Facts. Tell me exactly how to run it.

PHASE 6: Report
Help me write a clear final report and README: the problem, data, methods, results tables, mistakes the system makes, limitations, and ideas for future work. Make one command that reproduces all results.
