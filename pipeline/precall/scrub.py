"""Remove personal details from complaint text before it goes any further.

NHTSA redacts complaints, but phone numbers and emails still slip through. This
is pattern matching: it lowers the risk, it does not prove a text is anonymous.
"""
import polars as pl

HOLE = "[removed]"
PATTERNS = [
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
    r"(?i)\b[A-HJ-NPR-Z0-9]{12}[0-9]{5}\b",                                 # full VIN
    r"(?:\+?1[-. ]?)?(?:\(\d{3}\)\s?|\d{3}[-. ]{1,2})\d{3}[-. ]{1,2}\d{4}",       # phone, even glued to a word
    r"\b\d{3}-\d{2}-\d{4}\b",
    r"(?i)\b(?:license\s+)?plate(?:\s+(?:number|no\.?|#))?\s*(?:is|was|:|#)\s*[A-Z0-9][A-Z0-9 -]{2,8}\b",
    r"(?i)\bmy name is\s+[a-z'-]+(?:\s+[a-z'-]+)?",
    r"\b(?:Mr|Mrs|Ms|MR|MRS|MS)\.?\s+[A-Z][A-Za-z'-]+",
    r"\b\d{1,5}\s+(?:[A-Z][A-Za-z]+\s+){1,3}(?:Street|St|Avenue|Ave|Drive|Dr|Lane|Ln|Boulevard|Blvd|Court|Ct)\b\.?",
]


def column(name):
    value = pl.col(name).str.replace_all(r"\s+", " ")      # first, or wide gaps hide a number
    for pattern in PATTERNS:
        value = value.str.replace_all(pattern, HOLE)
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
