"""Step 1 of the gold set: draw 30 recent complaints to be rewritten as owners' questions."""
from common import GOLD, sql, text

rows = sql("""
  with v as (select vehicle_id from vehicles where complaints between 80 and 4000 and year >= 2008),
  c as (select odi, vehicle_id, text, row_number() over (partition by split_part(vehicle_id,'|',1) order by hash(odi || 'gold')) as k
        from complaints join complaint_vehicles using (odi) join v using (vehicle_id)
        where received >= '2025-01-01' and length(text) between 120 and 450)
  select odi, vehicle_id, text from c where k <= 3 order by hash(odi || 'pick') limit 30""")
GOLD.mkdir(exist_ok=True)
rows.write_parquet(GOLD / "sources.parquet")
for i, row in enumerate(rows.with_columns(text.fault("text")).iter_rows(named=True)):
    print(i, row["vehicle_id"], "|", row["fault"][:420])
