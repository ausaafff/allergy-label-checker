"""Matcher + risk logic: find allergens in a parsed label and decide SAFE / CAUTION / AVOID.

For each allergy in the user's profile:
  AVOID   (red)    : an allergen name is in the ingredients, or in a "Contains: ..." statement.
  CAUTION (yellow) : only in a "may contain" warning, OR only an unsure word ("lecithin" with no source),
                     OR only a probable misspelling ("pearut" -> peanut). A guess is never treated as certain.
  SAFE    (green)  : nothing found. For "basic check" allergies (not one of our tested groups) the reason says
                     which names were searched (student's decision, 2026-11-25; earlier these were never green).
The overall result is the worst of all allergies. Every finding keeps the word that caused it (the "why").
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .allergens import Allergen
from .parser import ParsedLabel, parse

ROOT = Path(__file__).resolve().parents[2]
WORD_COUNTS_FILE = ROOT / "data" / "processed" / "word_counts.json"

AVOID, CAUTION, SAFE = "AVOID", "CAUTION", "SAFE"
_ORDER = {SAFE: 0, CAUTION: 1, AVOID: 2}

# Words that only describe lecithin; if nothing else is in the ingredient, its source is unknown.
_LECITHIN_FILLER = {"lecithin", "lecithins", "lecithen", "emulsifier", "emulsifiers", "emulsifying", "agent",
                    "e", "ins", "natural", "vegetable", "an", "as"}
# Typical OCR letter confusions, undone before comparing words.
_OCR_FIX = str.maketrans({"0": "o", "1": "l", "5": "s", "|": "l", "@": "a", "$": "s"})


@dataclass
class Finding:
    allergen: str
    kind: str          # "contains" | "may_contain" | "unsure" | "fuzzy"
    word: str          # the allergen name that matched (e.g. "whey")
    text: str          # the ingredient piece it was found in (e.g. "whey powder")


@dataclass
class AllergenResult:
    allergen: Allergen
    status: str
    findings: list[Finding] = field(default_factory=list)
    reason: str = ""


@dataclass
class CheckResult:
    overall: str
    per_allergen: dict[str, AllergenResult]
    parsed: ParsedLabel
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ exact matching
@lru_cache(maxsize=4096)   # keys include user-typed names
def _phrase_regex(phrases: tuple[str, ...]) -> re.Pattern | None:
    """One regex for a list of phrases: whole words only, simple plurals allowed ("almond" -> "almonds")."""
    if not phrases:
        return None
    parts = sorted((re.escape(p) for p in phrases), key=len, reverse=True)
    return re.compile(r"(?<![a-z])(" + "|".join(parts) + r")(?:e?s)?(?![a-z])")


@lru_cache(maxsize=1024)
def _inside_regex(phrases: tuple[str, ...]) -> re.Pattern | None:
    """Chemical names hide inside longer words ('paraben' in 'methylparaben'); 4+ letters to avoid noise."""
    parts = sorted((re.escape(p) for p in phrases if len(p) >= 4), key=len, reverse=True)
    return re.compile(r"(" + "|".join(parts) + r")") if parts else None


def _exact_matches(item: str, allergen: Allergen) -> list[str]:
    if allergen.level == "name" and (rx := _inside_regex(allergen.names)) and (m := rx.search(item)):
        return [m.group(1)]
    rx = _phrase_regex(allergen.names)
    if rx is None:
        return []
    blocked = []
    nrx = _phrase_regex(allergen.not_names)
    if nrx is not None:
        blocked = [m.span() for m in nrx.finditer(item)]
    found = []
    for m in rx.finditer(item):
        s, e = m.span()
        if not any(bs <= s and e <= be for bs, be in blocked):   # fully inside a look-alike -> skip
            found.append(m.group(1))
    return found


def _unsure_matches(item: str, allergen: Allergen) -> list[str]:
    rx = _phrase_regex(allergen.unsure_names)
    if rx is None or not rx.search(item):
        return []
    words = set(re.findall(r"[a-z]+", item))
    if words - _LECITHIN_FILLER:          # a source is named ("sunflower lecithin") -> not unsure
        return []
    return [rx.search(item).group(1)]


# ------------------------------------------------------------------ misspelling (fuzzy) matching
@lru_cache(maxsize=1)
def _word_counts() -> dict[str, int]:
    if not WORD_COUNTS_FILE.exists():
        return {}
    return json.loads(WORD_COUNTS_FILE.read_text())["counts"]


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Damerau-Levenshtein (with swaps of neighbouring letters), stops early above `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + cost)
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                cur[j] = min(cur[j], prev2[j - 2] + 1)
        if min(cur) > limit:
            return limit + 1
        prev2, prev = prev, cur
    return prev[-1]


def _fuzzy_matches(item: str, allergen: Allergen, counts: dict[str, int]) -> list[tuple[str, str]]:
    """Words in `item` that look like a damaged allergen name. Returns (name, damaged_word)."""
    if not counts:
        return []
    names = [n for n in allergen.names if " " not in n and len(n) >= 4]
    out = []
    for raw in re.findall(r"[a-z0-9|@$]+", item):
        word = raw.translate(_OCR_FIX)
        if len(word) < 4 or not word.isalpha():
            continue
        if word != raw and word in names:                 # pure OCR digit swap: "s0y" won't reach here (len 3)
            out.append((word, raw))
            continue
        c = counts.get(word, 0)
        if c >= 20:                                       # a real, common word (e.g. "salt", "mild")
            continue
        for name in names:
            if word == name or word.rstrip("s") == name:
                break
            limit = 2 if len(name) >= 9 else 1
            if c * 100 < counts.get(name, 0) and _edit_distance(word, name, limit) <= limit:
                out.append((name, raw))
                break
    return out


# ------------------------------------------------------------------ main entry point
def check(text_or_parsed, profile: list[Allergen]) -> CheckResult:
    parsed = text_or_parsed if isinstance(text_or_parsed, ParsedLabel) else parse(text_or_parsed)
    counts = _word_counts()
    notes = []
    if len(parsed.ingredients) + len(parsed.may_contain) + len(parsed.contains_statement) == 0:
        notes.append("No ingredient list could be read. Please check the label yourself.")

    results = {}
    for a in profile:
        findings: list[Finding] = []
        for section, kind in ((parsed.ingredients, "contains"), (parsed.contains_statement, "contains"),
                              (parsed.may_contain, "may_contain")):
            for item in section:
                for w in _exact_matches(item, a):
                    findings.append(Finding(a.key, kind, w, item))
                if kind == "contains" and not _exact_matches(item, a):
                    for w in _unsure_matches(item, a):
                        findings.append(Finding(a.key, "unsure", w, item))
                for name, raw in _fuzzy_matches(item, a, counts):
                    findings.append(Finding(a.key, "fuzzy", f"{raw} (looks like '{name}')", item))
                if a.group_names:
                    group_words = Allergen(a.key, a.display_name, a.level, a.group_names, a.not_names)
                    for w in _exact_matches(item, group_words):
                        if not _exact_matches(item, a):
                            findings.append(Finding(a.key, "group", w, item))

        kinds = {f.kind for f in findings}
        if "contains" in kinds:
            status = AVOID
            f = next(f for f in findings if f.kind == "contains")
            reason = f"Contains {a.display_name.lower()}: '{f.word}' found in '{f.text}'."
        elif kinds:
            status = CAUTION
            f = findings[0]
            reason = {"may_contain": f"May contain {a.display_name.lower()}: warning mentions '{f.word}'.",
                      "unsure": f"Possible {a.display_name.lower()}: '{f.text}' does not say its source.",
                      "fuzzy": f"Possible {a.display_name.lower()}: '{f.word}' in '{f.text}' (text may be damaged).",
                      "group": f"The label mentions '{f.text}', which may include {a.display_name.lower()}."
                      }[f.kind]
        elif notes:
            status = CAUTION
            reason = "No ingredients could be read."
        elif a.level == "name":
            status = CAUTION
            reason = (f"No {a.display_name.lower()} found, but we only searched for the name(s) you typed "
                      f"({', '.join(a.names[:5])}). It may be listed under another name: check the label.")
        elif a.level not in ("core", "member"):
            # Student's decision (2026-11-25): a basic-check allergy that is not found may be green, clearly marked.
            status = SAFE
            reason = (f"No {a.display_name.lower()} found. Basic check: we searched for "
                      f"{', '.join(a.names[:8])}{'...' if len(a.names) > 8 else ''}.")
        else:
            status = SAFE
            reason = f"No {a.display_name.lower()} found."
        results[a.key] = AllergenResult(a, status, findings, reason)

    overall = max((r.status for r in results.values()), key=_ORDER.get, default=CAUTION)
    return CheckResult(overall, results, parsed, notes)
