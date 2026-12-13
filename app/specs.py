"""Parse buyer limits and compare them with catalog evidence in consistent units."""

import operator
import re
from dataclasses import dataclass
from decimal import Decimal

NUMBER_WORDS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
    range(21),
))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
SPELLED_TENS = re.compile(r"\b(" + "|".join(TENS) + r")(?:[ -](one|two|three|four|five|six|seven|eight|nine))?\b")
NUMBER = r"\d+(?:\.\d+)?"
UNIT = r"mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|m|met(?:er|re)s?|v|volts?|w|watts?|a|amps?|amperes?|ma|milliamps?"
OPERATORS = {
    ">=": ("at least", "no less than", "minimum of", "minimum", "min", ">=", "or more", "or higher", "or above"),
    "<=": ("at most", "no more than", "no higher than", "up to", "maximum of", "maximum", "max", "budget of", "budget", "<=", "or less", "or lower", "or below"),
    ">": ("over", "more than", "above", "greater than", ">"),
    "<": ("under", "less than", "below", "<"),
}
SYMBOL = {phrase: symbol for symbol, phrases in OPERATORS.items() for phrase in phrases}
COMPARE = {"=": operator.eq, "<": operator.lt, "<=": operator.le, ">": operator.gt, ">=": operator.ge}
PREFIX = "|".join(re.escape(p) for p in sorted(SYMBOL, key=len, reverse=True) if not p.startswith("or "))
SUFFIX = "|".join(p for p in SYMBOL if p.startswith("or ") or p in {"minimum", "maximum", "min", "max"})
VALUE = re.compile(
    rf"(?<![\w./])(?:(?P<prefix>{PREFIX})\s*)?"
    rf"(?:(?P<money>rm|myr)\s*(?P<price>{NUMBER})"
    rf"|(?P<size>size\s*(?:(?:uk|us|eu)\s*)?|(?:uk|us|eu)\s*(?:size\s*)?)(?P<shoe>{NUMBER})"
    rf"|(?P<number>{NUMBER})\s*-?\s*(?P<unit>{UNIT}))\b"
    rf"(?:\s+(?:is (?:my|the) )?(?P<suffix>{SUFFIX})\b)?"
)
MATERIAL = re.compile(r"\b(leather|waterproof|nylon|brass)\b")
MEASURE_RANGE = re.compile(
    rf"\bbetween\s+({NUMBER})\s*({UNIT})?\s+and\s+({NUMBER})\s*({UNIT})\b"
)
PRICE_RANGE = re.compile(rf"\bbetween\s+(?:rm|myr)\s*({NUMBER})\s+and\s+(?:rm|myr)?\s*({NUMBER})\b")


@dataclass(frozen=True)
class Limit:
    field: str
    symbol: str
    value: Decimal
    label: str


def _limit(match):
    symbol = SYMBOL.get(match["prefix"] or match["suffix"], "=")
    if match["money"]:
        return Limit("price", symbol, Decimal(match["price"]), match[0])
    if match["size"]:
        system = re.search(r"uk|us|eu", match["size"])
        field = f"size-{system[0]}" if system else "size"
        return Limit(field, symbol, Decimal(match["shoe"]), match[0])
    value, unit = Decimal(match["number"]), match["unit"]
    if unit.startswith(("ma", "milliamp")):
        field, value = "amps", value / 1000
    elif unit.startswith("a"):
        field = "amps"
    elif unit.startswith("v"):
        field = "volts"
    elif unit.startswith("w"):
        field = "watts"
    else:
        field = "mm"
        if unit.startswith(("cm", "centi")):
            value *= 10
        elif not unit.startswith(("mm", "milli")):
            value *= 1000
    return Limit(field, symbol, value, match[0])


def _normalized(text):
    text = SPELLED_TENS.sub(lambda m: str(TENS[m[1]] + NUMBER_WORDS.get(m[2], 0)), text.casefold())
    return re.sub(r"\b[a-z]+\b", lambda m: str(NUMBER_WORDS.get(m[0], m[0])), text)


@dataclass
class Requirements:
    # Each group contains alternatives for one requirement, e.g. 12V or 18V.
    groups: list[list[Limit]]
    materials: set[str]
    remaining: str

    @classmethod
    def parse(cls, text):
        text = _normalized(text)
        text = PRICE_RANGE.sub(r"at least rm\1 and at most rm\2", text)
        text = MEASURE_RANGE.sub(
            lambda m: f"at least {m[1]} {m[2] or m[4]} and at most {m[3]} {m[4]}", text
        )
        groups, previous_end = [], 0
        for match in VALUE.finditer(text):
            limit = _limit(match)
            if groups and text[previous_end:match.start()].strip() == "or" and groups[-1][0].field == limit.field:
                groups[-1].append(limit)
            else:
                groups.append([limit])
            previous_end = match.end()
        return cls(groups, set(MATERIAL.findall(text)), VALUE.sub(" ", text))

    def with_context(self, inferred):
        """Prefer the buyer's comparator when the model rewrites the same field."""
        fields = {group[0].field for group in self.groups}
        extra = [group for group in inferred.groups if group[0].field not in fields]
        return Requirements(self.groups + extra, self.materials | inferred.materials, self.remaining)

    def missing(self, row):
        values = {}
        # A rating in the name takes precedence over ratings of other equipment
        # mentioned in a description (e.g. a board that accepts a breaker).
        for text in (row["description"], row["name"]):
            fields = {}
            for match in VALUE.finditer(_normalized(text)):
                spec = _limit(match)
                fields.setdefault(spec.field, set()).add(spec.value)
            values.update(fields)
        values["price"] = [] if row["price"] is None else [Decimal(str(row["price"]))]
        missing = []
        for group in self.groups:
            if not any(COMPARE[limit.symbol](v, limit.value) for limit in group for v in values.get(limit.field, ())):
                missing.append(" or ".join(limit.label for limit in group))
        evidence = f"{row['name']} {row['description']}".casefold()
        return missing + sorted(word for word in self.materials if word not in evidence)


def missing_requirements(query, row):
    return Requirements.parse(query).missing(row)
