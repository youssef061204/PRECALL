"""From tables to the site's files. Each step reads files and writes files, so a stopped run is finished by running it again."""
import datetime as dt
import json
import time

from . import faults, ledger, watchlist


def weekly(today):
    """A new list once a week, and a score for every list whose year is over."""
    from . import forecast
    issued = sorted(p.stem for p in (ledger.LOG / "forecasts").glob("*.json"))
    due = not issued or today - dt.date.fromisoformat(issued[-1]) >= dt.timedelta(days=7)
    if due or any(dt.date.fromisoformat(json.loads(p.read_bytes())["ends"]) <= today for p in (ledger.LOG / "forecasts").glob("*.json")):
        db = forecast.connect()
        return dict(issued=ledger.issue(today, db=db) if due else None, settled=ledger.settle(today, db=db))
    return "not due"


def run(steps, today=None):
    today = today or dt.date.today()

    def encode():
        from . import encode
        return encode.update()

    def name():
        from .encode import Encoder
        encoder = Encoder()
        return faults.summarise(lambda t: encoder.encode(t, length=24, batch=256)).height
    work = dict(encode=encode, assign=lambda: faults.assign().height, name=name, forecast=lambda: weekly(today), cars=lambda: faults.write_site(today),
                watchlist=watchlist.write, field=lambda: faults.write_field(today))
    for step in work:
        if step in steps:
            start = time.time()
            print(f"{step}: {work[step]()} ({time.time() - start:.0f} s)", flush=True)
