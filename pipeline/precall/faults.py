"""Cases for every car, and the files the site reads.

vectors/   complaints, bulletins, recalls: one unit row of 256 numbers each, in arrival order
cases/     label.npy: the case of every complaint, numbered within its model
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import shutil

import numpy as np
import polars as pl

from . import cases, field, graph, names, publish, text
from .db import copy, sql
from .paths import DATA, ROOT

VECTORS, CASES = DATA / "vectors", DATA / "cases"
SITE = ROOT / "web" / "public" / "data"
PAGE = 20                 # complaints a car needs for a page of its own
OLDEST = 1995
JOIN, MERGE = 0.35, 0.65  # chosen on hand-labelled complaints, see evidence/cases.json


def centred(vectors, mean):
    v = np.asarray(vectors, np.float32) - mean
    return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)


def _group(line, rows):
    mean = np.load(VECTORS / "mean.npy")
    store = np.load(VECTORS / "complaints.npy", mmap_mode="r")
    return line, rows, cases.group(centred(store[rows], mean), JOIN, MERGE)


def spellings():
    """NHTSA writes some models two ways ("3 SERIES", "3-SERIES"). Each spelling maps to the one with the most complaints."""
    n = sql("select split_part(vehicle_id, '|', 1) || '|' || split_part(vehicle_id, '|', 2) as line, count(*) as n from complaint_vehicles group by 1 order by n desc, line")
    n = n.with_columns(key=pl.col("line").str.to_lowercase().str.replace_all(r"[^a-z0-9]+", "-").str.strip_chars("-"))
    return n.with_columns(main=pl.col("line").first().over("key")).filter(pl.col("line") != pl.col("main")).select("line", "main")


def respell(frame):
    """Vehicle ids in their main spelling. Rows that become the same are kept once."""
    parts = pl.col("vehicle_id").str.split("|")
    line, year = pl.concat_str([parts.list.get(0), parts.list.get(1)], separator="|"), parts.list.get(2)
    frame = frame.with_columns(line=line, year_=year).join(spellings(), on="line", how="left").with_columns(line=pl.coalesce("main", "line"))
    return frame.with_columns(vehicle_id=pl.concat_str(["line", "year_"], separator="|")).drop("main", "year_")


def complaints():
    """Every complaint with a vector, its row number, and the cars it names. A complaint that names several cars counts for each."""
    ids = pl.read_parquet(VECTORS / "complaints.parquet").with_row_index("row")
    cars = respell(sql("select odi, vehicle_id from complaint_vehicles where split_part(vehicle_id, '|', 3)::int >= 1980")).unique()
    return ids.join(cars, on="odi", how="inner")


def assign():
    """A case for every complaint within its model. Returns rows: line, row, case."""
    pairs = complaints().select("line", "row").unique().sort("line", "row")
    jobs = [(line[0], g["row"].to_numpy()) for line, g in pairs.group_by("line", maintain_order=True)]
    jobs.sort(key=lambda j: -len(j[1]))
    out = []
    with cf.ProcessPoolExecutor(6) as pool:
        for line, rows, label in pool.map(_group, *zip(*jobs), chunksize=8):
            out.append(pl.DataFrame(dict(line=[line] * len(rows), row=rows, case=label)))
    frame = pl.concat(out)
    CASES.mkdir(exist_ok=True)
    frame.write_parquet(CASES / "label.parquet", compression="zstd")
    return frame


def _own_words(line):
    """Every way owners write the car's name: cr-v, crv, model 3."""
    words = names.WORD.findall(line.lower())
    return [*words, *(w.replace("-", "") for w in words), "".join(words[-2:])]


def _phrases(texts):
    return names.phrases(texts, least=2 if len(texts) < 12 else 3, most=120)


def summarise(encode, least=4):
    """Name, size and average of every case. encode(texts) gives unit vectors for short phrases."""
    label = pl.read_parquet(CASES / "label.parquet")
    mean, store = np.load(VECTORS / "mean.npy"), np.load(VECTORS / "complaints.npy", mmap_mode="r")
    big = label.group_by("line", "case").agg(pl.len().alias("n")).filter(pl.col("n") >= least).sort("line", "case").with_row_index("k")
    members = label.join(big, on=["line", "case"]).sort("k", "row")
    row, k = members["row"].to_numpy(), members["k"].to_numpy()
    centre = np.zeros((big.height, 256), np.float32)
    for at in range(0, len(row), 200000):
        np.add.at(centre, k[at:at + 200000], centred(store[row[at:at + 200000]], mean))
    centre /= np.linalg.norm(centre, axis=1, keepdims=True)
    # Phrases come from at most 400 members, the ones nearest the average.
    ids = pl.read_parquet(VECTORS / "complaints.parquet").with_row_index("row")
    pick = members.group_by("k", maintain_order=True).agg(pl.col("row").sample(fraction=1, shuffle=True, seed=1).head(400)).explode("row")
    words = sql("select odi, text from complaints").with_columns(text.fault("text")).select("odi", "fault")
    pick = pick.join(ids, on="row").join(words, on="odi").sort("k", "row")
    texts = [g["fault"].to_list() for _, g in pick.group_by("k", maintain_order=True)]
    with cf.ProcessPoolExecutor(6) as pool:
        found = list(pool.map(_phrases, texts, chunksize=200))
    start = np.cumsum([0] + [len(f) for f in found])
    options = [p for f in found for p in f]
    unique = sorted({p for p, _ in options})
    print(f"{big.height:,} cases, {len(unique):,} phrases", flush=True)
    vector, where = centred(encode(unique), mean), {p: i for i, p in enumerate(unique)}
    named, used = [None] * big.height, {}
    for i in np.argsort(-big["n"].to_numpy(), kind="stable"):                    # larger cases pick their names first
        mine, line = options[start[i]:start[i + 1]], big["line"][int(i)]
        if mine:
            name = names.choose(mine, vector[[where[p] for p, _ in mine]], centre[i], min(400, big["n"][int(i)]), _own_words(line), used.setdefault(line, set()))
            if name:
                used[line].add(name)
                named[i] = names.tidy(name)
    big = big.with_columns(name=pl.Series(named, dtype=pl.String))
    big.write_parquet(CASES / "cases.parquet")
    np.save(CASES / "centre.npy", centre.astype(np.float16))
    return big


def relatives(big, centre, edges):
    """For each case, cases of other models that share parts and look the same."""
    order = {line[0]: g["k"].to_numpy() for line, g in big.filter(pl.col("name").is_not_null() & (pl.col("n") >= 8)).group_by("line", maintain_order=True)}
    out = {}
    pairs = edges.group_by("a", "b").agg(pl.col("year")).filter(pl.col("a") != pl.col("b"))
    for a, b, years in pairs.iter_rows():
        if a not in order or b not in order:
            continue
        s = centre[order[a]] @ centre[order[b]].T
        for i, j in np.argwhere((s >= MERGE - .04) & (s == s.max(1, keepdims=True))):
            out.setdefault(int(order[a][i]), []).append((b, int(order[b][j]), years))
        for i, j in np.argwhere((s >= MERGE - .04) & (s == s.max(0, keepdims=True))):
            out.setdefault(int(order[b][j]), []).append((a, int(order[a][i]), years))
    return out


def _pages(job):
    """Write the files for some cars. Loads only what those cars need, so several can run side by side."""
    number, mine, today, named_cases, kin, near_count, has_page = job
    mean = np.load(VECTORS / "mean.npy")
    store, bv, rv = (np.load(VECTORS / f"{n}.npy", mmap_mode="r") for n in ("complaints", "bulletins", "recalls"))
    wanted = pl.DataFrame({"vehicle_id": mine})
    rows = pl.read_parquet(CASES / "chunks" / f"job={number}" / "*.parquet", hive_partitioning=False)
    links = pl.scan_parquet(CASES / "links.parquet").join(wanted.lazy(), on="vehicle_id", how="semi").collect()
    ids = links.select("bulletin").unique()                                                                                    # noqa: F841
    bulletins = publish.bulletins_with_flags(sql("select bulletin, document, added, type, summary, groups from bulletins semi join ids using (bulletin) where length(summary) > 10", ids=ids)).join(
        pl.read_parquet(VECTORS / "bulletins.parquet").with_row_index("at"), on="bulletin")
    recalls = pl.read_parquet(CASES / "recalls.parquet").join(wanted, on="vehicle_id", how="semi")
    looks = pl.read_parquet(CASES / "looks.parquet").join(wanted, on="vehicle_id", how="semi")
    split = lambda f, *by: {k[0]: g for k, g in f.sort(*by).group_by("vehicle_id", maintain_order=True)}                        # noqa: E731
    by_car, b_car, r_car, i_car = split(rows, "vehicle_id", "row"), split(links.join(bulletins, on="bulletin"), "added", "bulletin"), split(recalls, "received", "campaign"), split(looks, "opened", "action")

    def put(frame, vectors):
        return frame.with_columns(vector=pl.Series(list(centred(vectors[frame["at"].to_numpy()], mean)) if frame.height else [], dtype=pl.List(pl.Float32)))
    latest = {}
    for vehicle in mine:
        g, (line, year) = by_car[vehicle], vehicle.rsplit("|", 1)
        named = {c: named_cases[line, c] for c in g["case"].unique().to_list() if (line, c) in named_cases}
        also = {}
        for c, r in named.items():
            near = {(b + f"|{year}", k) for b, k, years in kin.get(r["k"], []) if int(year) in years}
            near = sorted(((near_count.get(x, 0), x[0]) for x in near), reverse=True)
            also[c] = [dict(car=" ".join([year, *map(publish.title_case, v.split("|")[:2])]), slug=publish.slug(v), n=n) for n, v in near if n and v in has_page][:8]
        b = b_car[vehicle].unique("summary", keep="last", maintain_order=True) if vehicle in b_car else bulletins.head(0)
        built = publish.car(vehicle, g.with_columns(vector=pl.Series(list(centred(store[g["row"].to_numpy()], mean)))), put(b, bv), put(r_car.get(vehicle, recalls.head(0)), rv),
                            [dict(action=i["action"], stage=i["stage"], opened=str(i["opened"]), closed=str(i["closed"]) if i["closed"] else None, subject=i["subject"])
                             for i in i_car.get(vehicle, looks.head(0)).iter_rows(named=True)], named, also, today)
        data, name = gzip.compress(publish.dump(built), 9, mtime=0), publish.slug(vehicle)
        (SITE / "car" / f"{name}.gz").write_bytes(data)
        latest[name] = [built["n"], len(built["recalls"]), len(built["bulletins"]), len(data)]
    return latest


def write_site(today=None, only=None):
    """Car files and the list of cars. `only` limits the car files, for development."""
    today = today or dt.date.today()
    big, centre = pl.read_parquet(CASES / "cases.parquet"), np.load(CASES / "centre.npy").astype(np.float32)
    every = complaints().join(pl.read_parquet(CASES / "label.parquet"), on=["line", "row"]).filter(pl.col("vehicle_id").str.split("|").list.last().cast(pl.Int32) >= OLDEST)
    count = every.group_by("vehicle_id").agg(pl.len().alias("n")).sort("vehicle_id")
    pages = count.filter(pl.col("n") >= PAGE)["vehicle_id"].to_list()
    if len({publish.slug(p) for p in pages}) != len(pages):
        raise ValueError("two cars would share a page")
    listed = {}
    for vehicle, n in count.iter_rows():
        make, model, year = vehicle.split("|")
        listed.setdefault(publish.title_case(make), {}).setdefault(publish.title_case(model), {})[year] = n if n >= PAGE else -n
    out = SITE / "car"
    if not only:
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    (SITE / "cars.json").write_bytes(publish.dump(listed))
    # What the workers read, in the main spelling of each car.
    respell(sql("select vehicle_id, bulletin from bulletin_vehicles where split_part(vehicle_id, '|', 3)::int >= 1995")).select("vehicle_id", "bulletin").unique().sort("vehicle_id", "bulletin").write_parquet(CASES / "links.parquet")
    filed = respell(sql("select action as campaign, vehicle_id, component_group from actions where kind = 'recall'")).group_by("campaign", "vehicle_id").agg(pl.col("component_group").unique().sort().alias("groups"))
    filed.join(sql("select campaign, received, defect, remedy, do_not_drive, park_outside from recalls"), on="campaign").join(
        pl.read_parquet(VECTORS / "recalls.parquet").with_row_index("at"), on="campaign").write_parquet(CASES / "recalls.parquet")
    respell(sql("""select distinct vehicle_id, i.action, i.stage, i.opened, i.closed, i.subject from investigations i join actions a on a.action = i.action and a.kind = 'investigation'""")).drop("line").unique().write_parquet(CASES / "looks.parquet")
    info = {(r["line"], r["case"]): r for r in big.iter_rows(named=True) if r["name"]}
    kin, has_page = relatives(big, centre, graph.build()), set(pages)
    near_count = {}
    for v, k, n in every.join(big.select("line", "case", "k"), on=["line", "case"]).group_by("vehicle_id", "k").agg(pl.len().alias("n")).iter_rows():
        near_count[v, k] = n
    build, jobs = [p for p in pages if not only or p in only], []
    for at in range(0, len(build), 150):
        mine = build[at:at + 150]
        lines = {p.rsplit("|", 1)[0] for p in mine}
        cases_ = {key: r for key, r in info.items() if key[0] in lines}
        family = {r["k"]: kin[r["k"]] for r in cases_.values() if r["k"] in kin}
        relevant = {(f"{b}|{y}", k) for links in family.values() for b, k, years in links for y in years}
        jobs.append((len(jobs), mine, today, cases_, family, {x: near_count[x] for x in relevant if x in near_count}, has_page))
    place = pl.DataFrame(dict(vehicle_id=build, job=[i // 150 for i in range(len(build))]), schema_overrides=dict(job=pl.Int32))
    chunks = CASES / "chunks"
    shutil.rmtree(chunks, ignore_errors=True)
    copy(f"""select job, vehicle_id, row, "case", odi, received, miles, severe::int as severe, crash, fire, injured, deaths, groups, text from wanted join complaints using (odi)""",
         chunks, "job", wanted=every.select("vehicle_id", "row", "odi", "case").join(place, on="vehicle_id"))
    latest = {}
    with cf.ProcessPoolExecutor(min(5, len(jobs))) as pool:
        for i, part in enumerate(pool.map(_pages, jobs)):
            latest |= part
            if i % 10 == 9:
                print(f"{len(latest):,}/{len(build):,} cars", flush=True)
    sizes = [v.pop() for v in latest.values()]
    (SITE / "latest.json").write_bytes(publish.dump(dict(day=str(today), cars=latest)))
    print(f"{len(sizes):,} cars, {sum(sizes) / 2**20:,.0f} MB, largest {max(sizes) / 2**20:.1f} MB")


def write_field(today=None, least=12):
    """One lamp per case. Its link goes to the model year with the most of its reports."""
    today = today or dt.date.today()
    big = pl.read_parquet(CASES / "cases.parquet").filter((pl.col("n") >= least) & pl.col("name").is_not_null())
    rows = complaints().join(pl.read_parquet(CASES / "label.parquet"), on=["line", "row"]).join(big, on=["line", "case"])
    rows = rows.join(sql("select odi, received, groups from complaints where received >= '2000-01-01'"), on="odi").sort("k", "received", "odi")
    shown = {p.stem for p in (SITE / "car").glob("*.gz")}
    # Several cars can be named in one report: each report is one point, each car named is one vote for the link.
    once = rows.unique(["k", "odi"], keep="first", maintain_order=True).filter(pl.len().over("k") >= least)

    def commonest(frame, column):
        return frame.group_by("k", column).len().sort(["k", "len", column], descending=[False, True, False]).unique("k", keep="first", maintain_order=True).drop("len")
    cases_ = (once.group_by("k", maintain_order=True).agg("received", pl.col("line", "name", "case").first())
              .join(commonest(once.select("k", "groups").explode("groups").filter(pl.col("groups") != "other"), "groups"), on="k", how="left", maintain_order="left")
              .join(commonest(rows, "vehicle_id"), on="k", how="left", maintain_order="left"))
    lamps, side = [], []
    for c in cases_.with_columns(days=pl.col("received").list.eval(pl.element().to_physical())).iter_rows(named=True):
        lamps.append(dict(days=np.array(c["days"]), group=c["groups"] or "other", flags=int(publish.rising(c["received"], today))))
        name = publish.slug(c["vehicle_id"])
        side.append([publish.title_case(c["line"].replace("|", " ")), c["name"], *([name, c["case"]] if name in shown else [])])
    extra = field.write(SITE / "field.bin", lamps)
    (SITE / "field.json").write_bytes(json.dumps(extra | dict(cases=side), separators=(",", ":"), default=float).encode())
    print(f"{len(lamps):,} lamps, {sum(len(x['days']) for x in lamps):,} points")
