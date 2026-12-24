"""Telugu number words (Indian grouping: hundred, thousand, lakh, crore)."""

from __future__ import annotations

ONES = [
    "సున్నా",
    "ఒకటి",
    "రెండు",
    "మూడు",
    "నాలుగు",
    "ఐదు",
    "ఆరు",
    "ఏడు",
    "ఎనిమిది",
    "తొమ్మిది",
    "పది",
    "పదకొండు",
    "పన్నెండు",
    "పదమూడు",
    "పద్నాలుగు",
    "పదిహేను",
    "పదహారు",
    "పదిహేడు",
    "పద్దెనిమిది",
    "పందొమ్మిది",
]
TENS = {2: "ఇరవై", 3: "ముప్పై", 4: "నలభై", 5: "యాభై", 6: "అరవై", 7: "డెబ్బై", 8: "ఎనభై", 9: "తొంభై"}
DIGITS = ONES[:10]

MONTHS_TE = [
    "జనవరి",
    "ఫిబ్రవరి",
    "మార్చి",
    "ఏప్రిల్",
    "మే",
    "జూన్",
    "జూలై",
    "ఆగస్టు",
    "సెప్టెంబర్",
    "అక్టోబర్",
    "నవంబర్",
    "డిసెంబర్",
]


def _below_100(n: int) -> str:
    if n < 20:
        return ONES[n]
    t, o = divmod(n, 10)
    return TENS[t] if o == 0 else f"{TENS[t]} {ONES[o]}"


def _below_1000(n: int, followed: bool) -> str:
    """`followed` = more words come after this group (uses oblique forms)."""
    h, rest = divmod(n, 100)
    parts: list[str] = []
    if h:
        has_rest = rest > 0
        if h == 1:
            parts.append("నూట" if has_rest else "వంద")
        else:
            parts.append(f"{ONES[h]} " + ("వందల" if (has_rest or followed) else "వందలు"))
    if rest:
        parts.append(_below_100(rest))
    return " ".join(parts)


def _scaled(count: int, singular: str, singular_obl: str, plural: str, plural_obl: str, followed: bool) -> str:
    if count == 1:
        return singular_obl if followed else singular
    return f"{integer_to_words(count, followed=True)} " + (plural_obl if followed else plural)


def integer_to_words(n: int, followed: bool = False) -> str:
    if n < 0:
        return "మైనస్ " + integer_to_words(-n)
    if n == 0:
        return ONES[0]
    if n < 1000:
        return _below_1000(n, followed)
    parts: list[str] = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        rest = lakh or thousand or n
        parts.append(_scaled(crore, "కోటి", "కోటి", "కోట్లు", "కోట్ల", bool(rest) or followed))
    if lakh:
        rest = thousand or n
        parts.append(_scaled(lakh, "లక్ష", "లక్ష", "లక్షలు", "లక్షల", bool(rest) or followed))
    if thousand:
        parts.append(_scaled(thousand, "వెయ్యి", "వెయ్యి", "వేలు", "వేల", bool(n) or followed))
    if n:
        parts.append(_below_1000(n, followed))
    return " ".join(parts)


def digits_to_words(s: str) -> str:
    return " ".join(DIGITS[int(c)] for c in s if c.isdigit())


def decimal_to_words(s: str) -> str:
    """'12.05' -> twelve point zero five (digits after the point read one by one)."""
    whole, _, frac = s.partition(".")
    out = integer_to_words(int(whole or "0"))
    if frac:
        out += " పాయింట్ " + digits_to_words(frac)
    return out
