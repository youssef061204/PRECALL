"""Cases for every car, and the files the site reads.

vectors/   complaints, bulletins, recalls: one unit row of 256 numbers each, in arrival order
cases/     label.npy: the case of every complaint, numbered within its model
"""
import concurrent.futures as cf
import datetime as dt
import json
import shutil

import numpy as np
import polars as pl

from . import cases, field, graph, names, publish, text
from .db import sql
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


def complaints():
    """Every complaint with a vector, its row number, and the cars it names. A complaint that names several cars counts for each."""
    ids = pl.read_parquet(VECTORS / "complaints.parquet").with_row_index("row")
    cars = sql("""select odi, vehicle_id, split_part(vehicle_id, '|', 1) || '|' || split_part(vehicle_id, '|', 2) as line
                  from complaint_vehicles where split_part(vehicle_id, '|', 3)::int >= 1980""")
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


def write_site(today=None, only=None):
    """Car files, the list of cars and the lamp field. `only` limits the car files, for development."""
    today = today or dt.date.today()
    mean, store = np.load(VECTORS / "mean.npy"), np.load(VECTORS / "complaints.npy", mmap_mode="r")
    big, centre = pl.read_parquet(CASES / "cases.parquet"), np.load(CASES / "centre.npy").astype(np.float32)
    label = pl.read_parquet(CASES / "label.parquet")
    every = complaints().join(label, on=["line", "row"]).filter(pl.col("vehicle_id").str.split("|").list.last().cast(pl.Int32) >= OLDEST)
    count = every.group_by("vehicle_id").agg(pl.len().alias("n"))
    pages = count.filter(pl.col("n") >= PAGE)["vehicle_id"].sort().to_list()
    has_page, listed, latest = set(pages), {}, {}
    for vehicle, n in count.sort("vehicle_id").iter_rows():
        make, model, year = vehicle.split("|")
        listed.setdefault(publish.title_case(make), {}).setdefault(publish.title_case(model), {})[year] = n if n >= PAGE else -n
    out = SITE / "car"
    if not only:
        shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    (SITE / "cars.json").write_bytes(publish.dump(listed))
    info = {(r["line"], r["case"]): r for r in big.iter_rows(named=True)}
    kin = relatives(big, centre, graph.build())
    per_car = {(v, k): n for v, k, n in every.join(big.select("line", "case", "k"), on=["line", "case"]).group_by("vehicle_id", "k").agg(pl.len().alias("n")).iter_rows()}
    details = sql("select odi, received, miles, severe::int as severe, crash, fire, injured, deaths, groups, text from complaints")
    bulletins = publish.bulletins_with_flags(sql("select bulletin, document, added, type, summary, groups from bulletins where length(summary) > 10")).join(
        pl.read_parquet(VECTORS / "bulletins.parquet").with_row_index("at"), on="bulletin")
    recalls = sql("""select r.*, vehicle_id, groups from recalls r join (select action, vehicle_id, list(distinct component_group order by component_group) as groups
                     from actions where kind = 'recall' group by all) g on campaign = action""").join(pl.read_parquet(VECTORS / "recalls.parquet").with_row_index("at"), on="campaign")
    looks = sql("""select distinct vehicle_id, i.action, i.stage, i.opened, i.closed, i.subject from investigations i join actions a on a.action = i.action and a.kind = 'investigation'""")
    bv, rv = np.load(VECTORS / "bulletins.npy", mmap_mode="r"), np.load(VECTORS / "recalls.npy", mmap_mode="r")
    links = sql("select vehicle_id, bulletin from bulletin_vehicles")
    makes, slugs, sizes = sorted({p.split("|")[0] for p in pages}), {}, []
    for make in makes:                                   # one make at a time keeps memory low
        mine = [p for p in pages if p.split("|")[0] == make and (not only or p in only)]
        if not mine:
            continue
        rows = every.filter(pl.col("vehicle_id").is_in(mine)).join(details, on="odi").sort("vehicle_id", "row")
        by_car = {k[0]: g for k, g in rows.group_by("vehicle_id")}
        b_car = {k[0]: g for k, g in links.filter(pl.col("vehicle_id").is_in(mine)).join(bulletins, on="bulletin").sort("added", "bulletin").group_by("vehicle_id", maintain_order=True)}
        r_car = {k[0]: g for k, g in recalls.filter(pl.col("vehicle_id").is_in(mine)).sort("received", "campaign").group_by("vehicle_id", maintain_order=True)}
        i_car = {k[0]: g for k, g in looks.filter(pl.col("vehicle_id").is_in(mine)).sort("opened", "action").group_by("vehicle_id", maintain_order=True)}
        for vehicle in mine:
            g, line, year = by_car[vehicle], vehicle.rsplit("|", 1)[0], int(vehicle.rsplit("|", 1)[1])
            named = {c: info[line, c] for c in g["case"].unique().to_list() if (line, c) in info and info[line, c]["name"]}
            also = {}
            for c, r in named.items():
                near = [(b + f"|{year}", k) for b, k, years in kin.get(r["k"], []) if year in years]
                near = sorted(((per_car.get((v, k), 0), v) for v, k in near), reverse=True)
                also[c] = [dict(car=" ".join([str(year), *map(publish.title_case, v.split("|")[:2])]), slug=publish.slug(v), n=n) for n, v in near if n and v in has_page][:8]
            b, r = b_car.get(vehicle, bulletins.head(0)), r_car.get(vehicle, recalls.head(0))
            b = b.unique("summary", keep="last", maintain_order=True)
            put = lambda f, v: f.with_columns(vector=pl.Series(list(centred(v[f["at"].to_numpy()], mean)) if f.height else [], dtype=pl.List(pl.Float32)))      # noqa: E731
            built = publish.car(vehicle, g.with_columns(vector=pl.Series(list(centred(store[g["row"].to_numpy()], mean)))), put(b, bv), put(r, rv),
                                [dict(action=i["action"], stage=i["stage"], opened=str(i["opened"]), closed=str(i["closed"]) if i["closed"] else None, subject=i["subject"])
                                 for i in i_car.get(vehicle, looks.head(0)).iter_rows(named=True)], named, also, today)
            data, name = publish.dump(built), publish.slug(vehicle)
            if name in slugs:
                raise ValueError(f"{vehicle} and {slugs[name]} would share a page")
            slugs[name] = vehicle
            sizes.append(len(data))
            latest[name] = [built["n"], len(built["recalls"]), len(built["bulletins"])]
            (out / f"{name}.json").write_bytes(data)
        print(f"{make}: {len(mine)} cars", flush=True)
    (SITE / "latest.json").write_bytes(publish.dump(dict(day=str(today), cars=latest)))
    print(f"{len(sizes):,} cars, {sum(sizes) / 2**20:,.0f} MB, largest {max(sizes) / 2**20:.1f} MB")


def write_field(today=None, least=12):
    """One lamp per case. Its link goes to the model year with the most of its reports."""
    today = today or dt.date.today()
    big = pl.read_parquet(CASES / "cases.parquet").filter((pl.col("n") >= least) & pl.col("name").is_not_null())
    rows = complaints().join(pl.read_parquet(CASES / "label.parquet"), on=["line", "row"]).join(big, on=["line", "case"])
    rows = rows.join(sql("select odi, received, groups from complaints where received >= '2000-01-01'"), on="odi").sort("k", "received", "odi")
    shown = {p.stem for p in (SITE / "car").glob("*.json")}
    lamps, side, epoch = [], [], dt.date(1970, 1, 1)
    for _, g in rows.group_by("k", maintain_order=True):
        once = g.unique("odi", keep="first", maintain_order=True)
        if once.height < least:
            continue
        parts = once["groups"].explode().value_counts(sort=True)
        main = next((p for p, _ in parts.iter_rows() if p != "other"), "other") if parts["count"][0] else "other"
        dates = once["received"].to_list()
        car = g["vehicle_id"].value_counts(sort=True).sort(["count", "vehicle_id"], descending=[True, False])["vehicle_id"][0]
        name = publish.slug(car)
        lamps.append(dict(days=np.array([(d - epoch).days for d in dates]), group=main, flags=int(publish.rising(dates, today))))
        side.append([publish.title_case(g["line"][0].replace("|", " ")), g["name"][0], *([name, g["case"][0]] if name in shown else [])])
    extra = field.write(SITE / "field.bin", lamps)
    (SITE / "field.json").write_bytes(json.dumps(extra | dict(cases=side), separators=(",", ":"), default=float).encode())
    print(f"{len(lamps):,} lamps, {sum(len(x['days']) for x in lamps):,} points")
