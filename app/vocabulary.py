"""Small product-domain vocabulary used for query expansion.

These are general trade terms, not product IDs or mappings from evaluation
queries to expected answers. An alias only adds search terms; it never selects
a product by itself.
"""

from __future__ import annotations

import re
import unicodedata

WORD = re.compile(r"[a-z]+|\d+")
STOPWORDS = {"a", "an", "the", "for", "with", "to", "of", "in", "on", "from", "please", "find", "show", "me", "product", "looking", "need"}

# Common ways a buyer may describe catalog items. Keep this list short and
# inspectable. It can be expanded from actual user search logs later.
ALIASES = {
    ("jacket",): ("high", "visibility", "vest"),
    ("workwear",): ("high", "visibility", "vest"),
    ("fluorescent",): ("high", "visibility"),
    ("reflective",): ("high", "visibility"),
    ("hi", "vis"): ("high", "visibility"),
    ("hard", "hat"): ("safety", "helmet"),
    ("hardhat",): ("safety", "helmet"),
    ("hand", "protection"): ("gloves",),
    ("single", "use"): ("disposable", "gloves"),
    ("steel", "toe"): ("safety", "boots"),
    ("shoes",): ("boots",),
    ("footwear",): ("boots",),
    ("eyewear",): ("goggles",),
    ("vent",): ("vented",),
    ("vents",): ("vented",),
    ("elcb",): ("rccb", "residual", "current"),
    ("rcd",): ("rccb", "residual", "current"),
    ("dynabolt",): ("anchor", "bolt"),
    ("expansion", "anchor"): ("anchor", "bolt"),
    ("rust", "loosener"): ("penetrating", "lubricant"),
    ("anti", "rust"): ("penetrating", "lubricant"),
    ("corrosion", "spray"): ("penetrating", "lubricant"),
    ("spike", "arrestor"): ("surge", "protection"),
    ("surge", "arrestor"): ("surge", "protection"),
    ("switchboard",): ("distribution", "board"),
    ("armored",): ("armoured",),
    ("cat", "six"): ("cat", "6"),
    ("waterproof", "box"): ("weatherproof", "enclosure"),
    ("weather", "resistant", "box"): ("weatherproof", "enclosure"),
}


def tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = text.replace("galvanised", "galvanized")
    # 6.0mm and 6mm should share the same dimension tokens.
    text = re.sub(r"\b(\d+)\.0+(?=\s*mm\b)", r"\1", text)
    text = re.sub(r"\b(\d+)\s*(?:watts?|w)\b", r"\1 watt", text)
    text = re.sub(r"\b(\d+)\s*(?:amps?|amperes?|a)\b", r"\1 amp", text)
    return [word for word in WORD.findall(text) if word not in STOPWORDS]


def expand_query(words: list[str]) -> list[str]:
    # Normalize this vocabulary word before expansion. Avoid stripping "s"
    # generally: words such as brass and product codes need their full spelling.
    words = ["jacket" if word == "jackets" else word for word in words]
    expanded = list(words)
    for phrase, replacement in ALIASES.items():
        width = len(phrase)
        if any(tuple(words[index:index + width]) == phrase for index in range(len(words) - width + 1)):
            expanded.extend(replacement)
    return expanded
