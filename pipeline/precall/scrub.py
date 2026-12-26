"""Remove personal details from complaint text before it goes any further.

NHTSA redacts complaints, but phone numbers and emails still slip through. This
is pattern matching: it lowers the risk, it does not prove a text is anonymous.
"""
import polars as pl

HOLE = "[removed]"
PATTERNS = [
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
    r"(?i)[A-Z0-9._%+-]+\s?@\s?[A-Z0-9-]+(?:\s?\.\s?[A-Z0-9-]+)*?\s?\.\s?(?:com|net|org|edu|gov|us|ca)\b",      # spaced out
    r"(?i)[A-Z0-9._%+-]+\s(?:at|\(at\))\s(?:gmail|hotmail)\b(?:\s?(?:\.|dot)\s?com\b)?",
    r"(?i)\b[A-HJ-NPR-Z0-9]{12}[0-9]{5}\b",                                 # full VIN
    r"(?:\+?1[-. ]?)?(?:\(\d{3}\)\s?|\d{3}[-. ]{1,2})\d{3}[-. ]{1,2}\d{4}",       # phone, even glued to a word
    r"\(?\b\d{3}\s?[)/.-]{1,3}\s?\d{3}\s?[-./ ]{1,3}\s?\d{4}\b",                    # 555/555-0199, (555)-555-0199
    r"(?i)\b(?:tel|phone|cell|fax|call me)(?: number| no\.?| at)?[^A-Za-z0-9]{0,4}(?:\d{10}|\d{3}[- ]\d{4})\b",
    r"\b(?i:vin)\b[^A-Za-z0-9]{0,4}(?:[A-HJ-NPR-Z0-9][ -]{0,2}){12}(?:\d[ -]?){4}\d\b",   # VIN written in groups
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"(?i)\b(?:license\s+)?plate(?:\s+(?:number|no\.?|#))?\s*(?:is|was|:|#)\s*[A-Z0-9][A-Z0-9 -]{2,8}\b",
    r"(?i)\bmy name is\s+[a-z'-]+(?:\s+[a-z'-]+)?",
    r"\b(?:Mr|Mrs|Ms|MR|MRS|MS)\.?\s+[A-Z][A-Za-z'-]+",
    r"\b\d{1,5}\s+(?:[A-Z][A-Za-z]+\s+){1,3}(?:Street|St|Avenue|Ave|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct)\b\.?",
    # Dealer addresses are left alone; this is for people saying where they live.
    r"(?i)\b(?:(?:i|we) live|reside|my (?:home )?address)\b[^.\d]{0,20}\d{1,5}\s+(?:[a-z]+\s+){1,3}(?:street|st|avenue|ave|drive|dr|lane|ln|boulevard|blvd|court|ct|road|rd|way|circle|place)\b",
]
# These keep what comes before them, which is why they are apart: "$1" puts it back.
CLOSING = [
    # Ten digits in a row. Part and campaign numbers follow a "#" or start with a year.
    r"(^|[^#0-9A-Za-z/_.=&-])(?:2[1-9]\d|20[3-9]|[3-9]\d\d)[2-9]\d{6}\b",
    # "SINCERELY, <name>" anywhere, but not "I sincerely hope".
    r"(?i)((?:^|[^a-z ]) ?)(?:yours |very |most |best |kind |warm )?(?:sincerely|regards|respectfully(?: submitted| yours)?|(?:yours )?truly(?: yours)?)(?: yours)?\s*[,.:;-]+\s*[a-z][a-z.'-]*(?:,? [a-z][a-z.'-]*){0,3}",
    r"(?i)([.!?,] )sincerely [a-z][a-z.'-]*(?: [a-z][a-z.'-]*){0,2}\s*(?:[.*(]|$)",
    # The last line of a report, when it is thanks and perhaps a name.
    r"(?i)(^|[^a-z])(?:thank you|thanks|thank-you)\b[^.!?*\[]{0,80}(?:[.!?,-]+ ?(?:[a-z][a-z'-]*\.? ?){0,3})?\s*(?:\*[a-z]{2}[ .]*)*$",
]


def column(name):
    value = pl.col(name).str.replace_all(r"\s+", " ")      # first, or wide gaps hide a number
    for pattern in PATTERNS:
        value = value.str.replace_all(pattern, HOLE)
    for pattern in CLOSING:
        value = value.str.replace_all(pattern, "${1}" + HOLE)
    return value.str.strip_chars().alias(name)


def text(value):
    return pl.DataFrame({"t": [value]}).select(column("t")).item()


def _repair(value):
    """Undo UTF-8 that was read as Latin-1, sometimes twice, by the source system."""
    for _ in range(3):
        if "Ã" not in value and "Â" not in value and "â" not in value:
            break
        for codec in ("latin-1", "cp1252"):
            try:
                value = value.encode(codec).decode("utf8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                continue
        else:
            break
    return value


def mojibake(frame, name):
    """The same bulletin text repeats for every car it covers, so repair each text once."""
    broken = frame.select(pl.col(name).unique()).filter(pl.col(name).str.contains("[ÃÂâ]"))[name].to_list()
    return frame.with_columns(pl.col(name).replace({value: _repair(value) for value in broken})) if broken else frame
