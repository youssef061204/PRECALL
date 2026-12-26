"""What each NHTSA file must look like. A broken promise stops the run.

The files have no header row, so a silently added or moved column would shift
every value after it. The column count and the shape of key columns are checked
before anything is written.
"""
import datetime as dt
from dataclasses import dataclass, field


class ContractError(Exception):
    """The source no longer looks the way this pipeline was written to read."""


class StaleError(ContractError):
    """The source loads, but has stopped receiving new records."""


@dataclass(frozen=True)
class Layout:
    width: int                       # columns per row in the published layout
    keep: dict[str, int]             # our name -> 1-based field number
    dates: tuple[str, ...] = ()      # must parse as YYYYMMDD when present
    required: tuple[str, ...] = ()   # must almost never be blank
    numeric: tuple[str, ...] = ()    # must be digits when present
    older_widths: tuple[int, ...] = field(default=())


# Field 51 (operator's name) and 41-45 (dealer contact) are personal data. They
# are deliberately not listed, so they never leave the raw download.
COMPLAINTS = Layout(51, dict(
    cmplid=1, odi=2, mfr=3, make=4, model=5, year=6, crash=7, fail_date=8, fire=9,
    injured=10, deaths=11, component=12, state=14, vin=15, added=16, received=17,
    miles=18, text=20, source=21, speed=32, prod_type=46),
    dates=("received", "added"), required=("odi", "make", "received"), numeric=("odi", "miles"))

RECALLS = Layout(29, dict(
    record=1, campaign=2, make=3, model=4, year=5, mfr_campaign=6, component=7, mfr=8,
    built_from=9, built_to=10, type=11, affected=12, notified=13, influenced_by=14,
    received=16, added=17, defect=20, consequence=21, remedy=22, notes=23,
    do_not_drive=28, park_outside=29),
    dates=("received",), required=("campaign", "make", "received"), numeric=("record",))

INVESTIGATIONS = Layout(11, dict(
    action=1, make=2, model=3, year=4, component=5, mfr=6, opened=7, closed=8,
    campaign=9, subject=10, summary=11),
    dates=("opened",), required=("action", "make"))

BULLETINS = Layout(14, dict(
    bulletin=1, added=3, document=4, issued=5, campaign=6, type=7, make=8, model=9,
    year=10, component=11, system=12, subsystem=13, summary=14),
    dates=("added",), required=("bulletin", "make"), numeric=("bulletin",))

LAYOUTS = dict(complaints=COMPLAINTS, recalls=RECALLS,
               investigations=INVESTIGATIONS, bulletins=BULLETINS)

MAX_MALFORMED = 0.001   # share of rows allowed to have the wrong column count
MAX_INVALID = 0.01      # share of bad values allowed in a checked column
MAX_AGE_DAYS = 7


def check_width(name, layout, counts):
    """counts: {columns in row: rows}. Returns the width to read with."""
    total = sum(counts.values())
    if not total:
        raise ContractError(f"{name}: the file is empty")
    width = max(counts, key=counts.get)
    if width not in (layout.width, *layout.older_widths):
        raise ContractError(f"{name}: rows have {width} columns, the known layout has {layout.width}")
    bad = total - counts[width]
    if bad / total > MAX_MALFORMED:
        raise ContractError(f"{name}: {bad} of {total} rows do not have {width} columns")
    return width


def check_values(name, layout, frame):
    import polars as pl
    n = frame.height
    for col in layout.required:
        blank = frame.select((pl.col(col).fill_null("").str.strip_chars() == "").sum()).item()
        if blank / n > MAX_INVALID:
            raise ContractError(f"{name}: {col} is blank in {blank} of {n} rows")
    rules = [(c, r"^(19|20)\d{6}$") for c in layout.dates] + [(c, r"^\d+$") for c in layout.numeric]
    for col, pattern in rules:
        value = pl.col(col).fill_null("").str.strip_chars()
        bad = frame.select(((value != "") & ~value.str.contains(pattern)).sum()).item()
        if bad / n > MAX_INVALID:
            raise ContractError(f"{name}: {col} has unexpected values in {bad} of {n} rows")


def check_fresh(name, newest, today, limit=MAX_AGE_DAYS):
    age = (today - newest).days
    if age > limit:
        raise StaleError(f"{name}: newest record is from {newest}, {age} days ago (limit {limit})")
    if newest > today + dt.timedelta(days=1):
        raise ContractError(f"{name}: newest record is dated in the future ({newest})")
    return age
