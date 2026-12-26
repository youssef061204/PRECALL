"""Counts the site and README may quote. Nothing public is typed in by hand."""
import json

import duckdb

from .ingest import load_manifest
from .paths import DATA, EVIDENCE

ESCAPE = "FORD|ESCAPE|2017"


def write():
    db = duckdb.connect()
    db.execute("set memory_limit='4GB'")
    for name in ("complaints", "complaint_vehicles", "recalls", "investigations", "bulletins", "actions", "vehicles"):
        db.execute(f"create view {name} as from '{(DATA / 'tables' / name).as_posix()}.parquet'")

    def one(sql):
        return db.execute(sql).fetchone()[0]
    join = f"complaints join complaint_vehicles using (odi) where vehicle_id = '{ESCAPE}'"
    facts = dict(
        command="uv run precall facts",
        newest_complaint=str(one("select max(received) from complaints")),
        complaints=one("select count(*) from complaints"),
        complaints_since_2000=one("select count(*) from complaints where received >= '2000-01-01'"),
        distinct_complaint_texts=one("select count(distinct text_key) from complaints"),
        vehicles=one("select count(*) from vehicles"),
        recalls=one("select count(*) from recalls"),
        investigations=one("select count(*) from investigations"),
        bulletins=one("select count(*) from bulletins"),
        rows_set_aside=sum(e["set_aside"] for e in load_manifest().values()),
        escape_2017=dict(complaints=one(f"select count(*) from {join}"),
                         mention_coolant=one(f"select count(*) from {join} and text ilike '%coolant%'"),
                         recalls=one(f"select count(distinct action) from actions where kind='recall' and vehicle_id='{ESCAPE}'")))
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / "data.json").write_bytes((json.dumps(facts, indent=1) + "\n").encode())
    print(json.dumps(facts, indent=1))
