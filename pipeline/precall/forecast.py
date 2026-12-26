"""Rank faults by the chance that NHTSA acts on them within 12 months.

unit      one model year and one part group, with at least 3 distinct complaints in the past year
target    a new investigation, or a recall NHTSA pushed for, on that unit in the next 365 days.
          Units NHTSA already acted on in the past year are left out: calling those is no forecast.
as of     only what was public on the day. Complaints count from 14 days after NHTSA received them.
"""
import datetime as dt
import os

import duckdb
import numpy as np
import polars as pl

from . import graph
from .paths import DATA

DELAY, HORIZON, LEAST = 14, 365, 3
WORDS = dict(fire=r"\bfire|flame|smok|burn", stall="stall|shut ?off|shuts off|lost power|loss of power|loss of motive|died", warned="without warning|no warning",
             steer="steering (?:wheel )?(?:lock|stiff|fail)|power steering", brake="brakes? (?:fail|went|pedal)|unable to stop|failed to stop",
             crash="crash|accident|collision", highway="highway|freeway|interstate", replaced="replac", recall="recall", parts="parts? (?:are|is|were|was)? ?not (?:yet )?available")


def connect(cut=None, memory="4GB"):
    """cut: physically drop everything after this day, to prove that nothing later is used."""
    db = duckdb.connect()
    db.execute(f"set memory_limit='{memory}'")
    db.execute("set threads=4")
    spill = DATA / "tmp" / str(os.getpid())                                  # lets large steps use the disk
    spill.mkdir(parents=True, exist_ok=True)
    db.execute(f"set temp_directory='{spill.as_posix()}'")
    t = (DATA / "tables").as_posix()
    late = f"where received <= '{cut}'" if cut else ""
    flags = ", ".join(f"regexp_matches(lower(text), '{p}')::tinyint as w_{k}" for k, p in WORDS.items())
    db.execute(f"""create table c as
      with one as (select odi, received, miles, severe, crash, fire, injured, deaths, text_key, unnest(groups) as g, {flags} from '{t}/complaints.parquet' {late}),
      named as (select one.*, vehicle_id from one join '{t}/complaint_vehicles.parquet' using (odi) where split_part(vehicle_id, '|', 3)::int >= 1990)
      select * exclude (k) from (select *, row_number() over (partition by vehicle_id, g, text_key order by received, odi) as k from named) where k = 1""")
    late = f"where date <= '{cut}'" if cut else ""
    db.execute(f"create table a as select * from '{t}/actions.parquet' {late}")
    late = f"where added <= '{cut}'" if cut else ""
    db.execute(f"""create table b as select vehicle_id, g, added, bulletin from (select bulletin, added, unnest(groups) as g from '{t}/bulletins.parquet' {late})
      join '{t}/bulletin_vehicles.parquet' using (bulletin)""")
    return db


def features(db, day, edges):
    """One row per unit, from what was public on the day."""
    seen = day - dt.timedelta(days=DELAY)
    db.register("edges", pl.concat([edges, edges.select("year", pl.col("b").alias("a"), pl.col("a").alias("b"), "similarity")]))
    ago = lambda n: f"date '{seen}' - {n}"                                            # noqa: E731
    w = ", ".join(f"avg(w_{k}) filter (received > {ago(730)}) as w_{k}" for k in WORDS)
    frame = pl.from_arrow(db.sql(f"""
      with now as (select * from c where received <= '{seen}'),
      u as (select vehicle_id, g,
          count(*) filter (received > {ago(91)}) as n3, count(*) filter (received > {ago(182)}) as n6, count(*) filter (received > {ago(365)}) as n12,
          count(*) filter (received > {ago(730)} and received <= {ago(365)}) as n24, count(*) as n_all,
          count(*) filter (severe and received > {ago(730)}) as severe, count(*) filter (fire and received > {ago(730)}) as fires,
          count(*) filter (crash and received > {ago(730)}) as crashes, coalesce(sum(injured) filter (received > {ago(730)}), 0) as hurt,
          median(miles) filter (received > {ago(730)}) as miles, avg((miles < 36000)::int) filter (received > {ago(730)}) as young, {w}
        from now group by all),
      v as (select vehicle_id, count(distinct odi) filter (received > {ago(365)}) as car12 from now group by 1),
      acts as (select vehicle_id, component_group as g, date, action, kind, government, split_part(vehicle_id, '|', 1) || '|' || split_part(vehicle_id, '|', 2) as line,
          split_part(vehicle_id, '|', 3)::int as y from a where date <= '{day}'),
      past as (select vehicle_id, g, count(distinct action) filter (government) as gov_ever, count(distinct action) filter (not government) as own_ever,
          bool_or(government and date > date '{day}' - 365) as active, count(distinct action) filter (not government and date > date '{day}' - 365) as own12 from acts group by all),
      line as (select line, g, count(distinct action) filter (government and date > date '{day}' - 1095) as line_gov36, count(distinct action) filter (government and date > date '{day}' - 365) as line_gov12,
          count(distinct action) filter (not government and date > date '{day}' - 365) as line_own12 from acts group by all),
      make as (select split_part(line, '|', 1) as make, count(distinct action) filter (government) as make_gov36 from acts where date > date '{day}' - 1095 group by 1),
      bl as (select vehicle_id, g, count(distinct bulletin) filter (added > date '{day}' - 365) as b12, count(distinct bulletin) as b_all from b where added <= '{day}' group by all),
      near as (select x.vehicle_id, x.g, sum(o.n12) as near12, sum(o.n24) as near24 from u x join u o on o.g = x.g and o.vehicle_id <> x.vehicle_id
          and split_part(o.vehicle_id, '|', 1) = split_part(x.vehicle_id, '|', 1) and split_part(o.vehicle_id, '|', 2) = split_part(x.vehicle_id, '|', 2)
          and abs(split_part(o.vehicle_id, '|', 3)::int - split_part(x.vehicle_id, '|', 3)::int) <= 2 where x.n12 >= {LEAST} group by all),
      kin as (select x.vehicle_id, x.g, sum(o.n12 * e.similarity) as kin12, coalesce(max(p.active::int), 0) as kin_active, coalesce(sum(p.gov_ever), 0) as kin_gov from u x
          join edges e on e.a = split_part(x.vehicle_id, '|', 1) || '|' || split_part(x.vehicle_id, '|', 2) and e.year = split_part(x.vehicle_id, '|', 3)::int
          join u o on o.vehicle_id = e.b || '|' || e.year and o.g = x.g left join past p on p.vehicle_id = o.vehicle_id and p.g = o.g where x.n12 >= {LEAST} group by all)
      select u.*, car12, year(date '{day}') - split_part(u.vehicle_id, '|', 3)::int as age,
        n12 / (n24 + 3.0) as growth, n6 / (n12 - n6 + 2.0) as surge, n12 / car12 as focus,
        coalesce(gov_ever, 0) as gov_ever, coalesce(own_ever, 0) as own_ever, coalesce(own12, 0) as own12, coalesce(active, false) as active,
        coalesce(line_gov36, 0) as line_gov36, coalesce(line_gov12, 0) as line_gov12, coalesce(line_own12, 0) as line_own12, coalesce(make_gov36, 0) as make_gov36,
        coalesce(b12, 0) as b12, coalesce(b_all, 0) as b_all, coalesce(near12, 0) as near12, coalesce(near24, 0) as near24,
        coalesce(kin12, 0) as kin12, coalesce(kin_active, 0) as kin_active, coalesce(kin_gov, 0) as kin_gov
      from u join v using (vehicle_id) left join past using (vehicle_id, g)
        left join line on line.line = split_part(u.vehicle_id, '|', 1) || '|' || split_part(u.vehicle_id, '|', 2) and line.g = u.g
        left join make on make.make = split_part(u.vehicle_id, '|', 1) left join bl on bl.vehicle_id = u.vehicle_id and bl.g = u.g
        left join near on near.vehicle_id = u.vehicle_id and near.g = u.g left join kin on kin.vehicle_id = u.vehicle_id and kin.g = u.g
      where n12 >= {LEAST} order by u.vehicle_id, u.g""").to_arrow_table())
    # Sums of floats can differ in the last digit with row order, so round before anyone compares or trains.
    return frame.with_columns(pl.selectors.float().cast(pl.Float64).round(6)).with_columns(day=pl.lit(day))


def outcomes(db, day):
    """First government action on each unit in the year after the day."""
    return pl.from_arrow(db.sql(f"""select vehicle_id, component_group as g, arg_min(action, (date, action)) as action, min(date) as acted from a
      where government and date > '{day}' and date <= date '{day}' + {HORIZON} group by all""").to_arrow_table())


def quarters(first, last):
    return [dt.date(y, m, 1) for y in range(first, last + 1) for m in (1, 4, 7, 10)]


KEYS = ("vehicle_id", "g", "day", "active", "action", "acted", "hit")


def columns(frame):
    return [c for c in frame.columns if c not in KEYS]


def build(first=2008, last=2025, today=None, memory="4GB"):
    db, out, edges = connect(memory=memory), [], None
    for day in quarters(first, last):
        if today and day + dt.timedelta(days=HORIZON) > today:
            break                                      # its year is not over, so it cannot be scored
        if edges is None or day.month == 1:
            edges = graph.build(before=day)
        frame = features(db, day, edges).join(outcomes(db, day), on=["vehicle_id", "g"], how="left")
        out.append(frame.with_columns(hit=pl.col("action").is_not_null()))
        print(day, frame.height, round(out[-1]["hit"].mean(), 4), flush=True)
    return pl.concat(out)


RULE = "prior_action"      # the best simple rule on 2013-2022; no trained model beat it, see evidence/backtest.json


def rules(frame, seed=0):
    """Score every unit by each simple rule. The published Watchlist uses RULE; the others are its rivals."""
    f = lambda c: frame[c].to_numpy().astype(float)                                   # noqa: E731
    # The 2026 ESV paper's indicator as we read it: log of the count, times how far this part's share of the
    # car's reports stands from the same part's share over all cars, in standard deviations.
    share = frame.select(pl.col("n12").sum().over("day", "g") / pl.col("n12").sum().over("day")).to_series().to_numpy()
    return dict(prior_action=f("line_gov12") + f("n12") / 1e5, growth=f("growth"), raw_count=f("n12"), surge=f("surge"), severe=f("severe"),
                paper_2026=np.log(f("n12")) * (f("focus") - share) / np.sqrt(share * (1 - share)), random=np.random.default_rng(seed).random(frame.height))


def pick(frame, k=50):
    """The k highest per forecast, one per model and part group."""
    return (frame.sort(["day", "s", "vehicle_id", "g"], descending=[False, True, False, False])
            .unique(["day", "line", "g"], keep="first", maintain_order=True).group_by("day", maintain_order=True).head(k))
