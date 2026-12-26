"""Take the form-letter sentences out of a complaint so that only the fault is compared.

Complaints taken by phone share a script ("The contact owns a 2017 Ford Escape. The
contact stated ..."). Left in, two complaints look alike because of who typed them.
"""
import polars as pl

BOILERPLATE = [
    r"(?i)^\s*(?:tl\*?\s*-?\s*)?the (?:contact|consumer|caller) (?:owns|owned|leases|leased|rents|rented) an? [^.]{0,80}\.",
    r"(?i)the (?:contact|consumer|caller) (?:also )?(?:stated|indicated|noticed|mentioned|noted)(?: that)?",
    r"(?i)(?:the )?(?:approximate )?(?:failure|current|fail)(?: and current)? mileages? (?:was|were|is)[^.]*(?:\.|$)",
    r"(?i)the vin (?:was|is) [^.]*(?:\.|$)",
    r"(?i)(?:the )?(?:local )?(?:dealer|manufacturer|dealer and manufacturer|manufacturer and (?:local )?dealer)s?(?: \([^)]*\))? (?:was|were|had|has) (?:not |not yet |been |also |not been )*(?:notified|contacted|informed|made aware)[^.]*(?:\.|$)",
    r"(?i)the vehicle (?:was|had|has) (?:not |not yet |not been )(?:been )?(?:repaired|diagnosed|taken)[^.]*(?:\.|$)",
    r"(?i)the cause of the failure (?:was|had) not[^.]*(?:\.|$)",
    r"(?i)(?:the )?manufacturer (?:provided|offered) no[^.]*(?:\.|$)",
    r"(?i)a case (?:number )?was (?:filed|opened)[^.]*(?:\.|$)",
    r"(?i)(?:the |my )?(?:contact|consumer|caller|contact's [a-z]+) (?:owns|owned|leases|leased|rented) an? [^.]{0,80}\.",
    r"(?i)(?:please )?(?:see|refer to|view) (?:the )?attached[^.]*(?:\.|$)|attached documents?[^.]*(?:\.|$)",
    r"(?i)(?:is |are )?(?:the )?(?:vehicle|component|part|it)s? (?:is |are )?available for inspection(?: upon request)?|yes,? (?:it|they) (?:is|are) available",
    r"(?i)consumer (?:writes|wrote) in regards? to|consumer stated|\*?(?:the )?consumer also",
    r"(?i)\b(?:19|20)\d\d (?:ford|toyota|honda|nissan|chevrolet|chevy|gmc|dodge|jeep|chrysler|ram|kia|hyundai|bmw|audi|volkswagen|subaru|mazda|lexus|tesla|cadillac|buick|lincoln|acura|infiniti|volvo|pontiac|saturn|mercury)(?: [a-z0-9-]+)?",
    r"(?i)updated? \d\d/\d\d/\d\d[^.]*|\*[a-z]{2}\b|\[removed\]|information redacted pursuant to[^.]*(?:\.|$)",
]
# A bulletin opens with a list of every model it covers, which says nothing about the fault.
COVERS = r"(?i)^\s*(?:some|certain|this article supersedes [^.]*\. ?some) [^.]{0,300}?(?:vehicles?|engines?)\b(?: built on or before [^ ]+)?"


def _tidy(value):
    return value.str.replace_all(r"\s+", " ").str.strip_chars(" .,-")


def fault(name, out="fault"):
    raw = pl.col(name).fill_null("")
    value = raw
    for pattern in BOILERPLATE:
        value = value.str.replace_all(pattern, " ")
    value = _tidy(value)
    # A very short remainder means the script was all there was: keep the original.
    return pl.when(value.str.len_chars() >= 25).then(value).otherwise(_tidy(raw)).alias(out)


def bulletin(name, out="fault"):
    raw = pl.col(name).fill_null("")
    value = _tidy(raw.str.replace(COVERS, " "))
    return pl.when(value.str.len_chars() >= 25).then(value).otherwise(_tidy(raw)).alias(out)


def recall(name):
    """The defect itself. Recalls open with a long list of vehicles, which would fill everything the encoder reads."""
    rest = (pl.col(name).str.replace(r"(?is)^.{0,140}?\bis recalling\b.*?\bvehicles?\b[^.]*\.\s*", "")
            .str.replace_all(r"(?i),?\s*(?:thereby |thus )?(?:increasing|increases|can increase|may increase|which increases) (?:the|a) (?:driver's )?risk of (?:a |an )?(?:vehicle )?(?:crash|injury|fire)[^.]*\.", "."))
    return pl.when(rest.str.len_chars() >= 40).then(rest).otherwise(pl.col(name)).alias("fault")
