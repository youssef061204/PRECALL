import datetime as dt
import json

import polars as pl
import pytest

from precall import forecast, graph, ledger
from precall.paths import DATA


@pytest.fixture
def log(tmp_path):
    for i in range(3):
        ledger.append("forecast", f"forecasts/2030-01-0{i + 1}.json", dict(day=i, lists=[1, 2]), tmp_path)
    assert ledger.verify(tmp_path) == 3
    return tmp_path


def test_one_changed_byte_is_caught(log):
    path = log / "forecasts/2030-01-02.json"
    path.write_bytes(path.read_bytes().replace(b"[1,2]", b"[1,3]"))
    with pytest.raises(ValueError, match="differs"):
        ledger.verify(log)


def test_removed_added_and_rewritten_files_are_caught(log):
    extra = log / "forecasts/2030-01-09.json"
    extra.write_bytes(b"{}\n")
    with pytest.raises(ValueError, match="missing from the ledger"):
        ledger.verify(log)
    extra.unlink()
    book = log / "ledger.jsonl"
    rows = book.read_bytes().splitlines(keepends=True)
    book.write_bytes(b"".join(rows[1:]))
    with pytest.raises(ValueError, match="broken"):
        ledger.verify(log)
    entry = json.loads(rows[0]) | dict(sha256="0" * 64)
    book.write_bytes(ledger.dump(entry) + b"".join(rows[1:]))
    with pytest.raises(ValueError):
        ledger.verify(log)


def test_a_published_file_cannot_be_replaced(log):
    with pytest.raises(FileExistsError):
        ledger.append("forecast", "forecasts/2030-01-01.json", {}, log)


@pytest.mark.skipif(not (DATA / "tables" / "complaints.parquet").exists(), reason="needs the tables")
def test_nothing_after_the_day_is_used():
    """1 January 2014, from the full files and from files cut that day, must match byte for byte."""
    day = dt.date(2014, 1, 1)
    edges = graph.build(before=day)
    full, cut = (forecast.features(forecast.connect(c), day, edges) for c in (None, day))
    assert full.height > 1000
    assert ledger.dump(full.to_dicts()) == ledger.dump(cut.to_dicts())
    scores = [forecast.rules(f, seed=1)["prior_action"] for f in (full, cut)]
    assert pl.Series(scores[0]).equals(pl.Series(scores[1]))
