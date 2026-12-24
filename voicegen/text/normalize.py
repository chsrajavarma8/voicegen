"""Text normalisation: digits, numbers, dates, times, currency, percent, symbols.

Number words are produced in the *selected* language (Telugu or English), so a
mixed sentence like "నా దగ్గర ₹250 ఉంది" becomes "నా దగ్గర రెండు వందల యాభై రూపాయలు ఉంది".
"""

from __future__ import annotations

import re
import unicodedata

from num2words import num2words

from . import numbers_te as te

TELUGU_DIGITS = {ord(c): str(i) for i, c in enumerate("౦౧౨౩౪౫౬౭౮౯")}
DEVANAGARI_DIGITS = {ord(c): str(i) for i, c in enumerate("०१२३४५६७८९")}

MONTHS_HI = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
MONTHS_EN = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

PUNCT_MAP = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": ", ",
    "\u2014": ", ",
    "\u2026": "...",
    "\u00a0": " ",
    "\u200b": "",
    "\ufeff": "",
}

ABBREVIATIONS_EN = {
    "Mr.": "Mister",
    "Mrs.": "Missus",
    "Dr.": "Doctor",
    "Prof.": "Professor",
    "St.": "Saint",
    "vs.": "versus",
    "etc.": "et cetera",
    "e.g.": "for example",
    "i.e.": "that is",
    "No.": "Number",
}


def _int_words(n: int, lang: str, before_noun: bool = False) -> str:
    if lang == "te":
        w = te.integer_to_words(n, followed=before_noun)
        if before_noun and w.endswith("ఒకటి"):
            w = w[: -len("ఒకటి")] + "ఒక"
        return w
    if lang == "hi":
        # num2words has no Hindi; espeak-ng (used by the Hindi Piper voices) reads digits
        # correctly in Hindi, including lakh/crore grouping (verified in tests).
        return str(n)
    return num2words(n, lang="en_IN").replace(",", "")


def _decimal_words(s: str, lang: str) -> str:
    if lang == "te":
        return te.decimal_to_words(s)
    if lang == "hi":
        return s  # espeak-ng reads "12.5" as "बारह दशमलव पाँच"
    whole, _, frac = s.partition(".")
    out = _int_words(int(whole or "0"), lang)
    if frac:
        digits = (
            " ".join(num2words(int(d), lang="en") for d in frac)
            if lang != "hi"
            else " ".join(num2words(int(d), lang="hi") for d in frac)
        )
        out += (" point " if lang != "hi" else " दशमलव ") + digits
    return out


def _digit_string(s: str, lang: str) -> str:
    if lang == "te":
        return te.digits_to_words(s)
    if lang not in ("en",):
        return " ".join(c for c in s if c.isdigit())
    return " ".join(num2words(int(c), lang="en") for c in s if c.isdigit())


def _currency(amount: str, unit: str, lang: str) -> str:
    amount = amount.replace(",", "")
    whole, _, frac = amount.partition(".")
    w = int(whole or "0")
    paise = int((frac + "00")[:2]) if frac else 0
    names = {
        "te": {
            "INR": ("రూపాయి", "రూపాయలు", "పైసలు"),
            "USD": ("డాలర్", "డాలర్లు", "సెంట్లు"),
            "EUR": ("యూరో", "యూరోలు", "సెంట్లు"),
            "GBP": ("పౌండ్", "పౌండ్లు", "పెన్స్"),
        },
        "en": {
            "INR": ("rupee", "rupees", "paise"),
            "USD": ("dollar", "dollars", "cents"),
            "EUR": ("euro", "euros", "cents"),
            "GBP": ("pound", "pounds", "pence"),
        },
        "hi": {
            "INR": ("रुपया", "रुपये", "पैसे"),
            "USD": ("डॉलर", "डॉलर", "सेंट"),
            "EUR": ("यूरो", "यूरो", "सेंट"),
            "GBP": ("पाउंड", "पाउंड", "पेंस"),
        },
    }[lang if lang in ("te", "en", "hi") else "en"][unit]
    one, many, sub = names
    main = f"{_int_words(w, lang, before_noun=True)} {one if w == 1 else many}"
    if paise:
        joiner = {"te": " ", "en": " and ", "hi": " और "}.get(lang, " and ")
        if lang == "te":
            main = (
                f"{_int_words(w, lang, before_noun=True)} " + ("రూపాయి" if w == 1 else "రూపాయల") if unit == "INR" else main
            )
        main += f"{joiner}{_int_words(paise, lang, before_noun=True)} {sub}"
    return main


def _date(d: int, m: int, y: int, lang: str) -> str | None:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    if lang == "te":
        return f"{te.MONTHS_TE[m - 1]} {_int_words(d, 'te')}, {_int_words(y, 'te')}"
    if lang == "hi":
        return f"{d} {MONTHS_HI[m - 1]} {y}"
    year = num2words(y, lang="en", to="year") if 1100 <= y <= 2099 else _int_words(y, "en")
    return f"{MONTHS_EN[m - 1]} {num2words(d, lang='en', to='ordinal')}, {year}"


def _time(h: int, mi: int, ampm: str | None, lang: str) -> str | None:
    if h > 23 or mi > 59:
        return None
    if lang == "te":
        prefix = ""
        if ampm:
            prefix = "ఉదయం " if ampm.lower().startswith("a") else "సాయంత్రం "
        if mi == 0:
            return f"{prefix}{_int_words(h, 'te', True)} గంటలు"
        return f"{prefix}{_int_words(h, 'te', True)} గంటల {_int_words(mi, 'te', True)} నిమిషాలు"
    if lang == "hi":
        return f"{h} बजे" if mi == 0 else f"{h} बजकर {mi} मिनट"
    hw = _int_words(h, "en")
    if mi == 0:
        out = f"{hw} o'clock" if not ampm else hw
    elif mi < 10:
        out = f"{hw} oh {_int_words(mi, 'en')}"
    else:
        out = f"{hw} {_int_words(mi, 'en')}"
    if ampm:
        out += " " + " ".join(ampm.upper().replace(".", ""))
    return out


_CURRENCY_RE = re.compile(r"(?P<sym>₹|Rs\.?|INR|\$|USD|€|EUR|£|GBP)\s?(?P<amt>\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
_CURRENCY_CODES = {
    "₹": "INR",
    "rs": "INR",
    "rs.": "INR",
    "inr": "INR",
    "$": "USD",
    "usd": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
}
_DATE_DMY = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})(?:\s?([AaPp]\.?[Mm]\.?))?(?![\d:])")
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?%")
_ORDINAL_EN = re.compile(r"\b(\d+)(st|nd|rd|th)\b", re.IGNORECASE)
_GROUPED = re.compile(r"\b\d{1,3}(?:,\d{2,3})+(?:\.\d+)?\b")
_NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])|\d+")
_URL = re.compile(r"https?://\S+|www\.\S+")
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")


def _spell_url(url: str, lang: str) -> str:
    url = re.sub(r"^https?://", "", url).rstrip("/.,")
    dot = {"te": " డాట్ ", "hi": " डॉट ", "en": " dot "}.get(lang, " dot ")
    slash = {"te": " స్లాష్ ", "hi": " स्लैश ", "en": " slash "}.get(lang, " slash ")
    return url.replace(".", dot).replace("/", slash)


def _spell_email(m: str, lang: str) -> str:
    at = {"te": " ఎట్ ", "hi": " एट ", "en": " at "}.get(lang, " at ")
    user, _, dom = m.partition("@")
    return _spell_url(user, lang) + at + _spell_url(dom, lang)


_ACRONYM = re.compile(r"\b([A-Z]{2,6})s?\b")
_DIGITS = re.compile(r"\d+")


def apply_lexicon(text: str, lexicon: list[dict] | None) -> str:
    """Pronunciation preferences: replace whole words (case-insensitive) with how they should be said."""
    for entry in lexicon or []:
        word, say = (entry.get("word") or "").strip(), (entry.get("say") or "").strip()
        if not word or not say:
            continue
        text = re.sub(rf"(?<!\w){re.escape(word)}(?!\w)", lambda _m, s=say: s, text, flags=re.IGNORECASE)
    return text


def spell_out_acronyms(text: str) -> str:
    """'NASA' -> 'N A S A' so the letters are spoken one by one."""
    return _ACRONYM.sub(lambda m: " ".join(m.group(1)) + (" s" if m.group(0).endswith("s") else ""), text)


def _cleanup(text: str) -> str:
    t = unicodedata.normalize("NFC", text)
    t = t.translate(TELUGU_DIGITS).translate(DEVANAGARI_DIGITS)
    for k, v in PUNCT_MAP.items():
        t = t.replace(k, v)
    return t


def _finish(t: str) -> str:
    # drop emoji / pictographs and other symbols the phonemiser cannot speak
    t = "".join(ch for ch in t if not unicodedata.category(ch).startswith("S") or ch in "%")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" +([,.!?;:])", r"\1", t)
    return t.strip()


# Languages whose Piper text processor does not read digits (Hebrew: Nakdimon, Ukrainian: letter-based voice):
# numbers are written out with num2words in that language first. espeak-ng, OpenJTalk, TLTK and g2pW read
# digits themselves.
NUM2WORDS_ONLY = {"he": "he", "uk": "uk"}


def _n2w(s: str, lang: str) -> str:
    try:
        neg = s.startswith("-")
        s = s.lstrip("-")
        if "." not in s and len(s) > 1 and s.startswith("0"):
            return " ".join(num2words(int(c), lang=lang) for c in s)  # codes / phone numbers digit by digit
        return ("-" if neg else "") + num2words(float(s) if "." in s else int(s), lang=lang)
    except (ValueError, NotImplementedError, OverflowError):
        return s


def normalize(text: str, lang: str, number_mode: str = "words", spell_acronyms: bool = False) -> str:
    """Convert written forms to speakable words in `lang`.

    number_mode: "words" (2024 -> two thousand twenty-four) or "digits" (2 0 2 4).
    Languages other than Telugu, English and Hindi keep numbers as digits: espeak-ng reads them with that
    language's own rules.
    """
    t = _cleanup(text)
    if spell_acronyms:
        t = spell_out_acronyms(t)
    if number_mode == "digits":
        t = _DIGITS.sub(
            lambda m: " " + _digit_string(m.group(0), lang if lang in ("te", "en", "hi") else "xx") + " ", t
        )
    if lang in NUM2WORDS_ONLY:
        t = _GROUPED.sub(lambda m: m.group(0).replace(",", ""), t)
        t = _NUMBER.sub(lambda m: " " + _n2w(m.group(0), NUM2WORDS_ONLY[lang]) + " ", t)
    if lang not in ("te", "en", "hi"):
        return _finish(t)
    t = _URL.sub(lambda m: _spell_url(m.group(0), lang), t)
    t = _EMAIL.sub(lambda m: _spell_email(m.group(0), lang), t)
    if lang == "en":
        for k, v in ABBREVIATIONS_EN.items():
            t = re.sub(rf"(?<!\w){re.escape(k)}", v, t)

    t = _CURRENCY_RE.sub(
        lambda m: " " + _currency(m.group("amt"), _CURRENCY_CODES[m.group("sym").lower()], lang) + " ", t
    )

    def dmy(m: re.Match) -> str:
        r = _date(int(m.group(1)), int(m.group(2)), int(m.group(3)), lang)
        return r if r else m.group(0)

    def iso(m: re.Match) -> str:
        r = _date(int(m.group(3)), int(m.group(2)), int(m.group(1)), lang)
        return r if r else m.group(0)

    t = _DATE_ISO.sub(iso, t)
    t = _DATE_DMY.sub(dmy, t)
    t = _TIME.sub(lambda m: _time(int(m.group(1)), int(m.group(2)), m.group(3), lang) or m.group(0), t)
    pct = {"te": " శాతం", "hi": " प्रतिशत", "en": " percent"}.get(lang, " percent")
    t = _PERCENT.sub(lambda m: _decimal_words(m.group(1), lang) + pct, t)
    if lang == "en":
        t = _ORDINAL_EN.sub(lambda m: num2words(int(m.group(1)), lang="en", to="ordinal"), t)
    t = _GROUPED.sub(lambda m: m.group(0).replace(",", ""), t)

    def num(m: re.Match) -> str:
        s = m.group(0)
        neg = s.startswith("-")
        s = s.lstrip("-")
        if "." not in s and (len(s) >= 10 or (len(s) > 1 and s.startswith("0"))):
            return _digit_string(s, lang)  # phone numbers, PINs, codes
        words = _decimal_words(s, lang) if "." in s else _int_words(int(s), lang)
        minus = {"te": "మైనస్ ", "hi": "माइनस ", "en": "minus "}.get(lang, "minus ")
        return (minus if neg else "") + words

    t = _NUMBER.sub(num, t)
    symbols = {
        "te": {"&": " మరియు ", "+": " ప్లస్ ", "=": " సమానం ", "@": " ఎట్ ", "#": " హ్యాష్ "},
        "en": {"&": " and ", "+": " plus ", "=": " equals ", "@": " at ", "#": " number "},
        "hi": {"&": " और ", "+": " प्लस ", "=": " बराबर ", "@": " एट ", "#": " हैश "},
    }.get(lang, {})
    for k, v in symbols.items():
        t = t.replace(k, v)
    return _finish(t)
