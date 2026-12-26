"""Draw 60 bulletins the finder flags, added in 2025 or later, to label by hand. Distinct texts only."""
from common import GOLD, pl, sql

from precall.publish import bulletins_with_flags

b = bulletins_with_flags(sql("select bulletin, document, added, type, summary from bulletins where added >= '2025-01-01' and length(summary) > 40"))
cars = sql("""select distinct bulletin from bulletin_vehicles join (select vehicle_id from complaint_vehicles group by 1 having count(*) >= 20) using (vehicle_id)""")
b = b.join(cars, on="bulletin", how="semi").filter("free").unique("summary", keep="first", maintain_order=True)
print(b.height, b["type"].value_counts(sort=True).head(8))
old = pl.concat([pl.read_csv(GOLD / f, schema_overrides=[pl.String]) for f in ("free.csv", "free2.csv")])["bulletin"]      # used to repair the rule
print("earlier draws still flagged:", b.filter(pl.col("bulletin").cast(pl.String).is_in(old.implode())).height)
s = b.filter(~pl.col("bulletin").cast(pl.String).is_in(old.implode())).sample(60, seed=7, shuffle=True)
if not (GOLD / "free3.csv").exists():                # never overwrite labels
    s.select("bulletin").write_csv(GOLD / "free3.csv")
for i, r in enumerate(s.iter_rows(named=True)):
    print(i, r["document"], "|", r["type"], "|", r["summary"][:230])
