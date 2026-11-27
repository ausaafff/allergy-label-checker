"""Parser: turn a messy ingredient text into clean pieces the matcher can check.

It does three jobs:
  1. normalise  : lowercase, remove _underscores_ and *stars*, fix spaces and odd characters.
  2. find sections:
       - "may contain" warnings  ("may contain traces of nuts", "made in a facility that also processes peanuts")
         -> these allergens mean CAUTION, not AVOID.
       - "contains" statements    ("Contains: milk, soy")
         -> these allergens mean AVOID.
       - everything else is the ingredient list.
  3. split the ingredient list into single ingredients, including the ones inside brackets:
       "flour (wheat flour, malted barley), salt" -> ["flour", "wheat flour", "malted barley", "salt"]
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# Phrases that start a precautionary ("may contain") warning.
MAY_CONTAIN_PATTERNS = [
    r"may\s+(?:also\s+)?contain(?:s)?(?:\s+traces?)?(?:\s+of)?",
    r"may\s+be\s+present",
    r"(?:possible|possibly)\s+traces?(?:\s+of)?",
    r"traces?\s+of",
    r"(?:made|produced|manufactured|processed|packed|packaged|prepared)\s+(?:in|on|at)\s+(?:a\s+)?"
    r"(?:factory|facility|site|plant|premises|equipment|line)s?[^.;]*?(?:also\s+)?"
    r"(?:handles?|process(?:es)?|uses?|packs?|contains?|produces?|manufactures?)",
    r"(?:made|produced|manufactured)\s+on\s+(?:shared\s+)?(?:equipment|lines?)[^.;]*?(?:with|that)",
    r"shared\s+(?:equipment|facility|lines?)\s+with",
    r"cross[\s-]?contact(?:\s+with)?",
    r"not\s+suitable\s+for\s+(?:people|those|persons)\s+with\s+(?:an?\s+)?allerg(?:y|ies)\s+to",
]
MAY_CONTAIN_RE = re.compile(r"\b(?:" + "|".join(MAY_CONTAIN_PATTERNS) + r")\b")

# "Contains: milk, soy." (an allergen statement). NOT "contains 2% or less of" (that is part of the list).
CONTAINS_RE = re.compile(r"\b(?:allergens?|allergy\s+advice)?\s*contains?\s*:\s*|\bcontains\b(?=\s+(?:milk|egg|wheat|soy|"
                         r"peanut|tree\s+nut|nut|fish|shellfish|crustacean|sesame|gluten))")

# "may contain one or more of the following: watermelon, ..." describes a varying RECIPE, not cross-contamination.
RECIPE_VARIATION_RE = re.compile(r"may\s+contain\s+(?:one\s+or\s+more|any)\s+of\s+the\s+following")

# Common words before a list that are not ingredients themselves.
LEADING_NOISE_RE = re.compile(
    r"^(?:ingredients?|ingrédients|contains?\s+(?:\d+(?:[.,]\d+)?\s*%|less\s+than\s+\d+(?:[.,]\d+)?\s*%|"
    r"\d+(?:[.,]\d+)?\s*%\s+or\s+less)(?:\s+or\s+less)?(?:\s+of)?(?:\s+the\s+following)?|"
    r"less\s+than\s+\d+(?:[.,]\d+)?\s*%\s+of|and/or|and|or|with|of)(?![a-z])\s*:?\s*")   # (?![a-z]): keep "orange"


@dataclass
class ParsedLabel:
    ingredients: list[str] = field(default_factory=list)          # single ingredients (incl. inside brackets)
    may_contain: list[str] = field(default_factory=list)          # pieces of "may contain" warnings
    contains_statement: list[str] = field(default_factory=list)   # pieces of "Contains: ..." statements
    normalised_text: str = ""


def normalise(text: str) -> str:
    """Lowercase and clean up characters that do not change meaning."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text))
    text = text.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.lower()
    text = text.replace("_", " ").replace("*", " ").replace("•", ",").replace("·", ",").replace("●", ",")
    text = re.sub(r"[\[{]", "(", text)
    text = re.sub(r"[\]}]", ")", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


MAX_WARNING_CHARS = 200   # real warnings are short; a longer "warning" means we missed its end


def _sentence_end(text: str, start: int) -> int:
    """Where a warning/statement that starts at `start` ends. The first of:
      * a full stop (not a decimal point), ';' or newline,
      * a ')' that closes a bracket opened BEFORE the warning (we were inside an ingredient's brackets),
      * MAX_WARNING_CHARS characters later.
    Anything after the end goes back into the ingredient list (the safe direction: AVOID, not CAUTION)."""
    depth = 0
    limit = min(len(text), start + MAX_WARNING_CHARS)
    for i in range(start, limit):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return i
            depth -= 1
        elif ch in ";\n" or (ch == "." and not (i + 1 < len(text) and text[i + 1].isdigit())):
            return i
        elif i > start and text.startswith("ingredient", i) and not text[i - 1].isalpha():
            return i                     # "may contain nuts Ingredients: ..." -> the list starts here
    return limit


def split_items(text: str) -> list[str]:
    """Split on commas/semicolons/colons AND brackets, so ingredients inside brackets become items too."""
    pieces = re.split(r"[,;:()]|\s-\s|\s/\s|\band/or\b|\.(?!\d)", text)
    items = []
    for p in pieces:
        p = re.sub(r"\d+(?:[.,]\d+)?\s*%", " ", p)            # remove percentages
        # Keep E-numbers / INS numbers in one standard form ("e 223", "E-223", "INS 223" -> "e223"):
        # for some allergies (sulphites = E220-E228) the number IS the hidden name.
        p = re.sub(r"\b(?:e|ins)\s?-?\s?(\d{3,4}[a-z]?)\b", r"e\1", p)
        p = re.sub(r"\s+", " ", p).strip(" .-'\"")
        p = LEADING_NOISE_RE.sub("", p).strip(" .-'\"")
        if p and re.search(r"[a-z]", p):
            items.append(p)
    return items


def parse(text: str) -> ParsedLabel:
    norm = normalise(text)
    result = ParsedLabel(normalised_text=norm)
    if not norm:
        return result

    # Cut out "may contain" and "contains:" sentences; the rest is the ingredient list.
    spans = []   # (start, end, kind)
    for m in MAY_CONTAIN_RE.finditer(norm):
        if RECIPE_VARIATION_RE.match(norm, m.start()):
            continue
        # body from the START: "made in a factory <in kerala from mustard> which uses" keeps the middle words
        spans.append((m.start(), _sentence_end(norm, m.end()), "may", m.start()))
    for m in CONTAINS_RE.finditer(norm):
        if any(s <= m.start() < e for s, e, _, _ in spans):
            continue
        spans.append((m.start(), _sentence_end(norm, m.end()), "contains", m.end()))
    spans.sort()
    # A statement ends where the next one begins ("Contains: wheat May contain: egg" -> two statements).
    spans = [(s, min(e, spans[i + 1][0]) if i + 1 < len(spans) else e, k, b)
             for i, (s, e, k, b) in enumerate(spans)]

    rest, pos = [], 0
    for start, end, kind, body_start in spans:
        if start < pos:
            continue
        rest.append(norm[pos:start])
        body = split_items(norm[body_start:end])
        (result.may_contain if kind == "may" else result.contains_statement).extend(body)
        pos = end
    rest.append(norm[pos:])
    result.ingredients = split_items(" , ".join(rest))
    return result
