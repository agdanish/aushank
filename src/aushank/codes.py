"""Clean-up rules for the three things a recall check compares: batch number, expiry, product name."""
from __future__ import annotations

import re
import unicodedata

# What a reader writes when there is nothing to read. Compared without case, blanks, brackets and dots: "[illegible]", "N.A.", "-do-".
NULLS = {"", "null", "none", "nil", "na", "nan", "nm", "unclear", "illegible", "unreadable", "unknown", "blank", "empty", "missing", "do", "ditto", "same", "sameasabove",
         *("not" + x for x in ("visible", "mention", "mentioned", "readable", "legible", "clear", "available", "printed", "given", "present", "found", "applicable"))}
_PREFIX = re.compile(r"^\s*(?:(?:batch|lot)(?:\s*(?:no|num|number))?|b\s*\.?\s*no)(?:\s*[.:#]+\s*|\s+)", re.I)
_MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}


def is_null(v) -> bool:
    s = "" if v is None else str(v).lower()
    return not any(c.isdigit() for c in s) and "".join(c for c in s if c.isalpha()) in NULLS


# Values that belong to a neighbouring column: a price, an expiry month, the 8-digit tax code of medicines.
# Also a pack size (10'S, 1X15, 1#10, 100 ML), and a medicine's name with its strength, which come when a reader shifts the columns.
_NOT_A_BATCH = [re.compile(x) for x in (r"\d+\.\d\d?", r"\d+\s*['\u2019`]\s*[sS]", r"\d{1,3}\s*[xX*#\u00d7]\s*\d{1,3}(?:\s*['\u2019`]?\s*[sS])?", r"[A-Za-z]{5,}(?:[ -][A-Za-z]+)*\s+\d{2,3}(?:\s*(?:mg|ml|gm|mcg|tab|cap)s?)?", r"(?:\d{1,3}\s*[xX*#\u00d7]\s*)?\d{1,4}\s*(?i:ml|gms?|mg|mcg|tabs?|caps?)", r"(?:0?[1-9]|1[0-2])\s*[-/.]\s*(?:20)?\d\d", r"(?:0?[1-9]|[12]\d|3[01])\s*[-/.]\s*(?:0?[1-9]|1[0-2])\s*[-/.]\s*(?:20)?\d\d", r"300[2-6]\s?\d\s?\d\s?\d\d")]


# The same letters from another script. Dropping them would leave a shorter number that looks right on the screen.
_LATIN = str.maketrans("АВЕКМНОРСТУХІЅЈаеорсухіѕјΑΒΕΖΗΙΚΜΝΟΡΤΥΧ", "ABEKMHOPCTYXISJaeopcyxisjABEZHIKMNOPTYX")
# What may stand beside the batch number in one cell when a reader joins two columns: a date with a stroke, a price, the tax code, a pack size, and the words for them.
_BESIDE = re.compile(r"(?:\d{1,2}/)?(?:0?[1-9]|1[0-2])/(?:20)?\d\d|\d+\.\d\d?|300[2-6]\d{4}|\d+['\u2019`][sS]|\d{1,3}[xX*]\d{1,3}|(?:exp|expiry|mfg|mfd|lot|batch|no|bno|b\.no|mrp|rs)[.:]*", re.I)


def plain(raw) -> str:
    """The cell in Latin letters and ordinary signs."""
    return unicodedata.normalize("NFKC", str(raw)).translate(_LATIN)


def _alone(s: str) -> str:
    """The cell without the neighbours of the batch number, if anything with a digit is left then."""
    words = s.split()
    left = [w for w in words if not _BESIDE.fullmatch(w.strip(",;|"))]
    return " ".join(left) if len(left) < len(words) and any(c.isdigit() for w in left for c in w) else s


def batch(raw) -> str | None:
    """Letters and digits only, upper case. 'CT/25/663' and 'CT-25-663' become the same code. None: a person has to look.

    Look-alike characters (0/O, 1/I, 8/B) are NOT merged here. Doubt about them belongs to the
    channel model, where it has a probability, not to a silent rewrite.

    A value without any digit is not taken for a batch number: words such as "not readable" would otherwise pass as a code
    that matches nothing, and the line would be cleared. Of 957 entries on six official lists only one has no digit.
    """
    if is_null(raw):
        return None
    s = _alone(_PREFIX.sub("", plain(raw)).strip())
    if any(x.fullmatch(s) for x in _NOT_A_BATCH):
        return None
    s = re.sub(r"[^0-9A-Za-z]", "", s).upper()
    return s if any(c.isdigit() for c in s) else None


_BETWEEN = re.compile(r"<br\s*/?>|[,;&+|\s]|\s/\s|\band\b", re.I)


def batches(raw) -> list[str]:
    """Usually one code. Two batch numbers in one cell, 'WP260236016 / AB12345', give each of them and the joined text as well."""
    whole = batch(raw)
    if not whole:
        return []
    s = _alone(_PREFIX.sub("", plain(raw)).strip())
    parts, sides = _like(_BETWEEN.split(s)), s.split("/")
    if len(parts) < 2 and len(sides) == 2 and len(_like(sides)) == 2:       # AB12345/CD67890 without blanks
        parts = _like(sides)
    # Something of another column in the same cell: a maker, a pack size, a month, the word LOT. Every piece that may be a number by itself is compared as well.
    for x in _BETWEEN.split(plain(raw)):
        for y in (x, _GLUED.sub("", x), _MONTH_END.sub("", x)):
            c = batch(y)
            if c and len(c) >= 4 and c != whole:
                parts.append(c)
    return list(dict.fromkeys([*parts, whole]))


_GLUED = re.compile(r"^(?:lot|batch|b\s*\.?\s*no|bn)[\s.:#-]*(?=[0-9A-Za-z]*\d)", re.I)      # LOT-TST2301, B.NoTST2301
_MONTH_END = re.compile(r"[-_](?:0?[1-9]|1[0-2])[-/.](?:20)?\d\d$")                          # TST2301-04/27


def _like(pieces) -> list[str]:
    return [p for p in (batch(x) for x in pieces if x) if p and len(p) >= 5 and sum(c.isdigit() for c in p) >= 2]


def listed(raw) -> list[str]:
    """The batch numbers in one entry of an official list, as printed. Nearly always one. Some entries hold two, "(a) 8DTI2401V (b) 8SLI2401Y", or a remark,
    "MP9AA2303 (Two different samples received with same batch number)". Kept as one text, such a batch could never be found, however well a bill is read."""
    s = re.sub(r"\((?=[^)]*[a-z]{3})[^)]*\)|\([A-Z]{2,}\)", "\n", _PREFIX.sub("", str(raw)).strip())       # remarks in words go
    if m := re.fullmatch(r"(.*\d)([A-Z])\s?&\s?([A-Z])", s):                                              # WZ-4817A&B
        return [m[1] + m[2], m[1] + m[3]]
    parts = [x.strip(" ,;") for x in re.split(r"[,;&\n]|\([A-Za-z]\)", s) if len(_like([x])) == 1]
    if len(parts) >= 2 or len(parts) == 1 and s.strip(" ,;\n") != str(raw).strip() and "\n" in s:
        return parts
    if m := re.fullmatch(r"\(\w{1,2}\)\s*(\S.*)", s):                                                    # (N)25479: a bill may print it with the bracket or without
        return [str(raw).strip(), m[1]]
    return [str(raw).strip(" ,;\n")]


def _month_of(a: int, b: int) -> int | None:
    """The month in a date whose first two parts are ``a`` and ``b``. India writes the day first; a first of January that may be a month-first date stays open."""
    if 1 <= b <= 12 and not (b == 1 and 1 < a <= 12):
        return b
    return a if 1 <= a <= 12 and 12 < b <= 31 else None


def expiry(raw) -> str | None:
    """'03/23', 'Mar-23', '03-2023', '31/03/2023', '2023-03' -> '2023-03'. None when it is not a month and year."""
    if is_null(raw):
        return None
    s = re.sub(r"\s*([/-])\s*", r"\1", re.sub(r"[\u2010-\u2015\u2212]", "-", plain(raw))).strip().lower()
    year = lambda y: int(y) if int(y) > 99 else 2000 + int(y)                                                       # noqa: E731
    full = [m for m in re.finditer(r"(?<!\d)(\d{1,2})([-/.])(\d{1,2})\2((?:20)?\d\d)(?!\d)", s)]
    if full:                                                       # day and month: 31/08/2027, or 08/31/2027. 08/01/2027 can be either, and then it is no evidence
        found = [(year(m[4]), mo) for m in full if (mo := _month_of(int(m[1]), int(m[3])))]
        return "%d-%02d" % max(found) if found else None
    for rx, month in ((r"(20\d\d)[-/. ](0?[1-9]|1[0-2])(?!\d)", lambda m: (int(m[1]), int(m[2]))),
                      (r"([a-z]{3})[a-z]*[-/., ']*((?:20)?\d\d)(?!\d)", lambda m: (year(m[2]), _MONTHS.get(m[1]))),
                      (r"(?<!\d)(?:\d{1,2}[-/. ])?(0?[1-9]|1[0-2])[-/. ]((?:20)?\d\d)(?!\d)", lambda m: (year(m[2]), int(m[1])))):
        found = [x for x in map(month, re.finditer(rx, s)) if x[1]]
        if found:                                                  # two dates in one cell: the later one is the expiry, the other the date of manufacture
            return "%d-%02d" % max(found)
    return None


def months_apart(a: str, b: str) -> int:
    (ya, ma), (yb, mb) = (map(int, x.split("-")) for x in (a, b))
    return abs((ya - yb) * 12 + ma - mb)


_FORMS = {"tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules", "inj", "injection", "syp", "syrup", "susp",
          "suspension", "cream", "gel", "drops", "ip", "bp", "usp", "mg", "ml", "gm", "g", "mcg", "and", "with", "of", "the", "for",
          "oral", "solution", "ointment", "strip", "no", "dry", "powder", "sr", "er", "dr", "od", "dt", "forte", "plus"}


def product_words(raw) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", str(raw or "").lower()) if w not in _FORMS}


def strength(raw) -> str:
    """The numbers in a product name, without pack sizes: '650' for CROCIN 650 TAB 15'S. "" when there are none."""
    s = re.sub(r"\d+\s*['\u2019`]\s*s\b|\b\d+\s*(?:x\s*\d+|ml|gm?)\b|\b\d+(?:s|tabs?|caps?)\b", " ", str(raw or "").lower())
    return " ".join(sorted(set(re.findall(r"\d+(?:\.\d+)?", s))))


def product_overlap(a, b) -> float:
    """Share of the shorter name's words found in the other, allowing one long shared prefix. 0 when unknown.

    A bill prints the brand and an official list often prints the generic name, so a LOW value means
    nothing. Only a high value is used, as extra support, and it never clears a line.
    """
    x, y = product_words(a), product_words(b)
    if not x or not y:
        return 0.0
    small, big = (x, y) if len(x) <= len(y) else (y, x)
    hit = sum(any(w == v or (min(len(w), len(v)) >= 5 and (w.startswith(v[:6]) or v.startswith(w[:6]))) for v in big) for w in small)
    return hit / len(small)
