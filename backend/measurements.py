"""Compare written measurements in cited claims without inferring conversions."""

import re
from decimal import Decimal, InvalidOperation

# Normalise common engineering units conservatively. SI symbols are case
# sensitive (mW and MW). A conversion needs review even when mathematically valid.
_UNIT_NAMES = {
    "watt": "W",
    "hertz": "Hz",
    "volt": "V",
    "ampere": "A",
    "amp": "A",
    "ohm": "Ω",
    "joule": "J",
    "farad": "F",
    "second": "s",
    "gram": "g",
    "metre": "m",
    "meter": "m",
    "byte": "B",
    "bit": "bit",
    "litre": "L",
    "liter": "L",
    "pascal": "Pa",
    "percent": "%",
}
_PREFIXES = {
    "": "",
    "pico": "p",
    "nano": "n",
    "micro": "µ",
    "milli": "m",
    "centi": "c",
    "kilo": "k",
    "mega": "M",
    "giga": "G",
    "tera": "T",
}
_UNIT_ALIASES = {
    prefix + name + suffix: scale + symbol
    for prefix, scale in _PREFIXES.items()
    for name, symbol in _UNIT_NAMES.items()
    for suffix in ("", "s")
}
_UNIT_ALIASES.update(
    {
        "knot": "kn",
        "knots": "kn",
        "kt": "kn",
        "kts": "kn",
        "mile": "mi",
        "miles": "mi",
        "mph": "mi/h",
        "kph": "km/h",
        "hour": "h",
        "hours": "h",
        "hr": "h",
        "hrs": "h",
        "minute": "min",
        "minutes": "min",
        "mins": "min",
        "days": "day",
        "weeks": "week",
        "months": "month",
        "years": "year",
        "sec": "s",
        "secs": "s",
    }
)
_SYMBOL = re.compile(r"[pnuµμmckMGT]?(?:Wh?|Hz|V|A|Ω|J|F|s|g|m|B|bit|H|Pa|L)")
_NUMBER = re.compile(
    r"(?<![\w.])[+−-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+−-]?\d+)?"
)
_ATOM = r"(?:%|°\s*[CF]|[^\W\d_]+)(?:[²³]|\^[+−-]?\d+)?"
_UNIT = re.compile(rf"\s*[-‑]?({_ATOM})(?:(?:\s*/\s*|\s+per\s+)({_ATOM}))?")
# Avoid binding connective words to a bare count, year or end of a range.
_CONNECTORS = frozenset(
    "and or to in of on at by for from with is are was were as than but the while".split()
)


def _unit(token: str) -> str:
    if _SYMBOL.fullmatch(token):
        if token.startswith(("μ", "u")):
            return "µ" + token[1:]
        return token
    if token.startswith("°"):
        return "°" + token[-1]
    # Unknown units must remain distinct, including their case. Treating
    # them as unitless would allow an unsupported substitution or omission.
    return _UNIT_ALIASES.get(token.casefold(), token)


def _value(raw: str) -> Decimal | str:
    try:
        return Decimal(raw.replace("−", "-").replace(",", ""))
    except InvalidOperation:
        # Preserve an out-of-range exponent literally rather than losing it.
        return raw


def quantities(text: str) -> set[tuple[Decimal | str, str]]:
    """Bind each number to its own unit, including simple rates like L/min."""
    result = set()
    for match in _NUMBER.finditer(text):
        unit = ""
        suffix = _UNIT.match(text, match.end())
        if suffix and suffix[1].lower() not in _CONNECTORS:
            unit = _unit(suffix[1])
            if suffix[2]:
                unit += "/" + _unit(suffix[2])
        result.add((_value(match[0]), unit))
    return result


def normalize_numbers(text: str) -> str:
    """Give the entailment model consistent decimal spelling without rounding."""

    def render(match: re.Match) -> str:
        raw = match[0]
        # Bound the expanded form even for extreme exponents in uploaded text.
        value = _value(raw)
        if isinstance(value, str) or abs(value.as_tuple().exponent) > 40:
            return raw
        fixed = format(value, "f")
        return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed

    return _NUMBER.sub(render, text)
