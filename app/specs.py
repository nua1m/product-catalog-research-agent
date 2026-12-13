"""Compare explicit buyer requirements with evidence in a catalog row."""

import re
from decimal import Decimal

NUMBER_WORDS = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
    range(21),
))
MEASURE = re.compile(
    r"(?<![\w./])(?P<value>\d+(?:\.\d+)?)\s*[- ]?\s*"
    r"(?P<unit>mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|m|met(?:er|re)s?|v|volts?|w|watts?)\b"
)
SIZE = re.compile(r"\bsize\s*[-:]?\s*(\d+(?:\.\d+)?)\b")
MATERIAL = re.compile(r"\b(leather|waterproof)\b")
BUDGET = re.compile(r"\b(under|below|less than|up to|at most)\s*(?:rm|myr)\s*(\d+(?:\.\d+)?)\b")


def specs(text):
    text = re.sub(r"\b[a-z]+\b", lambda m: str(NUMBER_WORDS.get(m[0], m[0])), text.casefold())
    values = {("size", Decimal(value)) for value in SIZE.findall(text)}
    for match in MEASURE.finditer(text):
        unit = match["unit"]
        value = Decimal(match["value"])
        if unit.startswith("v"):
            values.add(("volts", value))
        elif unit.startswith("w"):
            values.add(("watts", value))
        else:
            scale = 1000
            if unit.startswith(("mm", "milli")):
                scale = 1
            elif unit.startswith(("cm", "centi")):
                scale = 10
            values.add(("mm", value * scale))
    return values


def missing_requirements(query, row):
    evidence = f"{row['name']} {row['description']}"
    missing = []
    for unit, value in sorted(specs(query) - specs(evidence)):
        if unit == "size":
            missing.append(f"size {value}")
        elif unit == "mm" and value >= 1000 and value % 1000 == 0:
            missing.append(f"{value / 1000} m")
        else:
            missing.append(f"{value} {unit}")
    missing.extend(word for word in MATERIAL.findall(query.casefold()) if word not in evidence.casefold())
    for operator, amount in BUDGET.findall(query.casefold()):
        if row["price"] is None:
            missing.append(f"{operator} RM{amount}")
            continue
        price = Decimal(str(row["price"]))
        limit = Decimal(amount)
        if price > limit or (price == limit and operator in {"under", "below", "less than"}):
            missing.append(f"{operator} RM{amount}")
    return list(dict.fromkeys(missing))
