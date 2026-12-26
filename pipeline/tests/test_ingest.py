import datetime as dt
import io
import zipfile

import pytest

from precall import contracts, ingest, scrub, snapshot
from precall.contracts import COMPLAINTS, ContractError, StaleError

DAY = dt.date(2027, 1, 4)


def row(**values):
    cells = [""] * COMPLAINTS.width
    defaults = dict(cmplid="1", odi="10001", make="Ford", model="Escape", year="2017", crash="N", fire="N",
                    component="ENGINE", added="20261217", received="20261217", miles="80000",
                    text="Coolant loss", prod_type="V")
    for key, value in (defaults | values).items():
        cells[COMPLAINTS.keep[key] - 1] = value
    return "\t".join(cells)


def body(rows):
    return ("\r\n".join(rows) + "\r\n").encode()


def test_parse_maps_columns_by_position():
    frame, bad = ingest.parse("x", COMPLAINTS, body([row(), row(odi="10002", model="Edge")]))
    assert not bad
    assert frame["model"].to_list() == ["Escape", "Edge"]
    assert frame["miles"].to_list() == ["80000", "80000"]


def test_an_extra_column_stops_the_run():
    with pytest.raises(ContractError, match="52 columns"):
        ingest.parse("x", COMPLAINTS, body([row() + "\tnew"] * 5))


def test_shifted_values_stop_the_run():
    shifted = "\t".join([""] + row().split("\t")[:-1])
    with pytest.raises(ContractError):
        ingest.parse("x", COMPLAINTS, body([shifted] * 5))


def test_a_few_broken_rows_are_set_aside_and_many_stop_the_run():
    frame, bad = ingest.parse("x", COMPLAINTS, body([row()] * 2000 + ["half a row"]))
    assert frame.height == 2000 and bad == [b"half a row\r"]
    with pytest.raises(ContractError):
        ingest.parse("x", COMPLAINTS, body([row()] * 50 + ["half a row"]))


def test_empty_file_stops_the_run():
    with pytest.raises(ContractError, match="empty"):
        ingest.parse("x", COMPLAINTS, b"")


def test_personal_fields_are_never_read():
    assert not {33, 41, 42, 43, 44, 45, 51} & set(COMPLAINTS.keep.values())


def files(*spans):
    names = {ingest.SPLIT["complaints"].format(*s) for s in spans}
    return lambda path: path in names


OLD = [(1995, 1999), (2000, 2004), (2005, 2009), (2010, 2014), (2015, 2019), (2020, 2024)]


def test_discovery_prefers_the_new_name_over_the_frozen_old_one():
    found = ingest.discover("complaints", DAY, files(*OLD, (2025, 2026), (2025, 2027)))
    assert found[-1].endswith("2025-2027.zip") and len(found) == 7


def test_discovery_accepts_last_years_name_until_it_is_renamed():
    assert ingest.discover("complaints", DAY, files(*OLD, (2025, 2026)))[-1].endswith("2025-2026.zip")


def test_a_missing_period_stops_the_run():
    with pytest.raises(ContractError, match="2005"):
        ingest.discover("complaints", DAY, files(*[s for s in OLD if s[0] != 2005], (2025, 2027)))


def test_a_brand_new_period_may_not_have_a_file_yet():
    assert len(ingest.discover("complaints", dt.date(2030, 1, 1), files(*OLD, (2025, 2029)))) == 7


def test_a_frozen_feed_stops_the_run():
    contracts.check_fresh("c", dt.date(2026, 12, 30), DAY)
    with pytest.raises(StaleError):
        contracts.check_fresh("c", dt.date(2026, 12, 25), DAY)


@pytest.fixture
def world(tmp_path, monkeypatch):
    for name in ("RAW", "CLEAN", "STATE"):
        monkeypatch.setattr(ingest, name, tmp_path / name.lower())
    served = {}

    def publish(path, rows):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("data.txt", body(rows))
        served[path] = buffer.getvalue()

    def download(path, known):
        ingest.write_atomic(ingest.RAW / path.rsplit("/", 1)[-1], served[path])
        return dict(path=path, etag="x")
    monkeypatch.setattr(ingest, "download", download)
    monkeypatch.setattr(ingest, "discover", lambda kind, today: list(served))

    class Inline:            # the real pool starts new processes, which would not see the patches
        def __init__(self, *_): pass
        def __enter__(self): return self
        def __exit__(self, *_): return False
        map = staticmethod(map)
    monkeypatch.setattr(ingest.cf, "ProcessPoolExecutor", Inline)
    return publish, served


def test_a_renamed_file_replaces_the_old_one_instead_of_counting_twice(world):
    publish, served = world
    publish("cmpl/A_2025-2026.zip", [row(received="20261230")] * 3)
    ingest.run(DAY, ["complaints"])
    served.clear()
    publish("cmpl/A_2025-2027.zip", [row(received="20270103")] * 4)
    ingest.run(DAY, ["complaints"])
    assert [p.name for p in (ingest.CLEAN / "complaints").glob("*")] == ["A_2025-2027.parquet"]


def test_lost_rows_stop_the_run_and_keep_the_last_good_manifest(world):
    publish, _ = world
    publish("cmpl/A.zip", [row(received="20270103")] * 100)
    ingest.run(DAY, ["complaints"])
    good = ingest.load_manifest()
    (ingest.CLEAN / "complaints/A.parquet").unlink()
    publish("cmpl/A.zip", [row(received="20270103")] * 50)
    with pytest.raises(ContractError, match="fell from 100 to 50"):
        ingest.run(DAY, ["complaints"])
    assert ingest.load_manifest() == good


@pytest.mark.parametrize("raw, kept, gone", [
    ("Call me at 613-555-0199 please", "please", "0199"),
    ("call (613) 555-0199", "call", "0199"),
    ("TOYOTA HOUSTON T713-943-7780 SERVICE", "SERVICE", "7780"),
    ("FORD COLORADO800 845 3561 REFUSED", "REFUSED", "3561"),
    ("WHEELING ILL 60090 847   555-0143 now", "now", "0143"),
    ("write jo.b+x@mail.example.com now", "now", "example"),
    ("VIN 1FMCU0GD5HUA00001 stalls", "stalls", "1FMCU0GD5HUA00001"),
    ("My name is Jane Doe and it stalls", "it stalls", "Jane"),
    ("spoke with Mr. Smith there", "spoke with", "Smith"),
    ("I live at 12 Oak Ridge Street now", "now", "Oak"),
    ("WE LIVE AT 12 OAK RIDGE RD NOW", "NOW", "OAK"),
    ("WRITE JANE.DOE @EXAMPLE.NET NOW", "NOW", "DOE"),
    ("write jane.doe @ example . com now", "now", "doe"),
    ("write janedoe at gmail dot com now", "now", "janedoe"),
    ("DEALER PHONE# 613/555-0199 REFUSED", "REFUSED", "0199"),
    ("DEALER (613)-555-0199 REFUSED", "REFUSED", "0199"),
    ("DEALER TEL#6135550199 REFUSED", "REFUSED", "0199"),
    ("MY VIN 1FM-CU0GD5H-UA00001 STALLS", "STALLS", "00001"),
    ("CALLED FORD (6135550199) TWICE", "TWICE", "0199"),
    ("Please contact me at 6135550199", "contact me", "0199"),
    ("IT STALLS. SINCERELY, JANE Q. DOE. *AK", "IT STALLS", "DOE"),
    ("IT STALLS! SINCERELY JANE DOE *TR", "IT STALLS", "DOE"),
    ("It stalls. Kind regards, Jane", "It stalls", "Jane"),
    ("IT STALLS. THANK YOU, JANE DOE. *AK", "IT STALLS", "DOE"),
    ("IT STALLS. THANKS A LOT. JANE DOE. *AK", "IT STALLS", "DOE"),
])
def test_scrub_removes_personal_details(raw, kept, gone):
    clean = scrub.text(raw)
    assert kept in clean and gone not in clean and scrub.HOLE in clean


@pytest.mark.parametrize("raw", [
    "At 80,000 miles the 1.5L EcoBoost lost coolant, repair was $4,500",
    "Recall 22V-413000 and TSB 22-2229 did not help", "Failed 3 times in 2021 2022 2023",
    "JOLTS @ 25 MPH, THEN @ 2000 RPM", "CASE NUMBER 1709181574 AND VIN RANGE A036519-A260405",
    "TOWED TO CONCORD KIA (2199 MERIDIAN PARK BLVD, CONCORD, CA 94520)", "failed on 5/6/24 at 130/80-17 pressure",
    "I SINCERELY HOPE FORD FIXES THE BRAKES", "WRITES IN REGARDS TO THE AIR BAG RECALL", "THANKS TO THE DEALER IT STALLED AGAIN. THEY REPLACED THE FUEL PUMP TWICE",
    "MERCEDES CAMPAIGN 2016020003 AND PART #4545139145",
])
def test_scrub_leaves_useful_detail(raw):
    assert scrub.text(raw) == raw


def test_first_seen_measures_only_what_arrives_after_the_baseline(tmp_path, monkeypatch):
    import polars as pl
    monkeypatch.setattr(snapshot, "CLEAN", tmp_path)
    monkeypatch.setattr(snapshot, "SEEN", tmp_path / "seen.parquet")
    (tmp_path / "complaints").mkdir()

    def world(*rows):
        pl.DataFrame({"odi": [r[0] for r in rows], "received": [r[1] for r in rows]}).write_parquet(
            tmp_path / "complaints/a.parquet")
    world(("1", DAY - dt.timedelta(9)))
    assert snapshot.update(DAY)["new"] == 0
    world(("1", DAY - dt.timedelta(9)), ("2", DAY - dt.timedelta(5)))
    first = snapshot.update(DAY)
    assert first["new"] == 1 and first["median_delay_days"] == 5
    again = snapshot.update(DAY + dt.timedelta(3))       # a rerun must not move the date
    assert again["new"] == 0 and again["median_delay_days"] == 5


def test_double_encoded_text_is_repaired():
    assert scrub._repair("Engine – Short".encode().decode("latin-1")) == "Engine – Short"
    twice = "Engine – Short".encode().decode("latin-1").encode().decode("latin-1")
    assert scrub._repair(twice) == "Engine – Short"
