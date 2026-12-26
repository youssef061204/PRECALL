"""Download NHTSA's files, check them, and write clean Parquet.

    raw/<file>.zip          exact copy of what NHTSA served (never published)
    clean/<kind>/<file>.parquet
    state/manifest.json     size, hash, ETag and row counts of every file
"""
import concurrent.futures as cf
import datetime as dt
import hashlib
import io
import json
import os
import time
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

import polars as pl

from . import contracts, scrub
from .contracts import ContractError
from .paths import CLEAN, RAW, STATE

BASE = "https://static.nhtsa.gov/odi/ffdd/"
AGENT = {"User-Agent": "Mozilla/5.0 (compatible; precall-pipeline)"}
SPLIT = dict(complaints="cmpl/COMPLAINTS_RECEIVED_{}-{}.zip", bulletins="tsbs/TSBS_RECEIVED_{}-{}.zip")
WHOLE = dict(recalls=("rcl/FLAT_RCL_PRE_2010.zip", "rcl/FLAT_RCL_POST_2010.zip"),
             investigations=("inv/FLAT_INV.zip",))
FIRST = 1995
# Files are converted again when the code that cleans them changes.
CODE = hashlib.sha256(b"".join(Path(m.__file__).read_bytes().replace(b"\r\n", b"\n")
                               for m in (contracts, scrub))).hexdigest()[:16]


def request(url, headers=None, method="GET"):
    return urllib.request.Request(url, headers=AGENT | (headers or {}), method=method)


def exists(path):
    try:
        with urllib.request.urlopen(request(BASE + path, method="HEAD"), timeout=30):
            return True
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return False
        raise


def discover(kind, today, exists=exists):
    """Every file for this kind. The newest file's name contains the current year, so
    it changes each January while the old name may stay online, frozen. Look for the
    latest end year first and never trust a remembered name."""
    if kind in WHOLE:
        return list(WHOLE[kind])
    found = []
    for start in range(FIRST, today.year + 1, 5):
        for end in range(min(start + 4, today.year), start - 1, -1):
            if exists(path := SPLIT[kind].format(start, end)):
                found.append(path)
                break
        else:
            # On 1 January of a new five-year period its file may not exist yet.
            if start != today.year:
                raise ContractError(f"{kind}: no file covers {start} onwards")
    return found


def write_atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_bytes(data)
    os.replace(part, path)


def download(path, known):
    """Fetch only when NHTSA's copy changed. Returns the manifest entry."""
    target = RAW / path.rsplit("/", 1)[-1]
    headers = {"If-None-Match": known["etag"]} if known.get("etag") and target.exists() else {}
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request(BASE + path, headers), timeout=180) as response:
                data, etag = response.read(), response.headers.get("ETag")
                modified = response.headers.get("Last-Modified")
            zipfile.ZipFile(io.BytesIO(data)).infolist()   # a truncated body fails here
            write_atomic(target, data)
            return dict(path=path, etag=etag, modified=modified, bytes=len(data),
                        sha256=hashlib.sha256(data).hexdigest())
        except urllib.error.HTTPError as error:
            if error.code == 304:
                return known
            if error.code < 500 or attempt == 3:
                raise
        except (OSError, zipfile.BadZipFile):
            if attempt == 3:
                raise
        time.sleep(5 * 2 ** attempt)


def parse(name, layout, data):
    """Rows with the wrong number of columns are set aside and counted, never guessed at."""
    lines = data.split(b"\n")
    if lines and not lines[-1].strip():
        lines.pop()
    tabs = [line.count(b"\t") + 1 for line in lines]
    width = contracts.check_width(name, layout, Counter(tabs))
    good = b"\n".join(line.rstrip(b"\r") for line, n in zip(lines, tabs) if n == width)
    bad = [line for line, n in zip(lines, tabs) if n != width]
    frame = pl.read_csv(good, separator="\t", has_header=False, quote_char=None, encoding="utf8-lossy",
                        infer_schema=False, columns=[i - 1 for i in layout.keep.values()])
    # Polars returns columns in file order; keep is written in file order too.
    frame.columns = list(layout.keep)
    contracts.check_values(name, layout, frame)
    return frame, bad


def tidy(kind, layout, frame):
    text = [c for c, t in frame.schema.items() if t == pl.String]
    frame = frame.with_columns(pl.col(text).str.strip_chars().replace("", None))
    dates = [c for c in ("received", "added", "fail_date", "opened", "closed", "issued", "notified",
                         "built_from", "built_to") if c in frame.columns]
    frame = frame.with_columns(pl.col(dates).str.to_date("%Y%m%d", strict=False))
    frame = frame.with_columns(pl.col("make", "model", "component").str.to_uppercase(),
                               pl.col("year").cast(pl.Int16, strict=False).replace(9999, None))
    if kind == "complaints":
        frame = frame.with_columns(
            pl.col("miles", "injured", "deaths", "speed").cast(pl.Int32, strict=False),
            pl.col("crash", "fire") == "Y", scrub.column("text"))
    if kind == "bulletins":
        frame = scrub.mojibake(frame, "summary")
    if kind == "recalls":
        frame = frame.with_columns(pl.col("affected").cast(pl.Int64, strict=False),
                                   pl.col("do_not_drive", "park_outside").fill_null("").str.to_uppercase()
                                   .str.starts_with("Y"))
    return frame


def convert(kind, path):
    name = path.rsplit("/", 1)[-1]
    layout = contracts.LAYOUTS[kind]
    with zipfile.ZipFile(RAW / name) as archive:
        members = [m for m in archive.namelist() if m.lower().endswith((".txt", ".tsv"))]
        if len(members) != 1:
            raise ContractError(f"{name}: expected one text file, found {archive.namelist()}")
        frame, bad = parse(name, layout, archive.read(members[0]))
    frame = tidy(kind, layout, frame)
    out = CLEAN / kind / name.replace(".zip", ".parquet")
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + ".part")
    frame.write_parquet(part, compression="zstd")
    os.replace(part, out)
    if bad:
        write_atomic(STATE / "quarantine" / name.replace(".zip", ".txt"), b"\n".join(bad))
    newest = frame[{"investigations": "opened", "bulletins": "added"}.get(kind, "received")].max()
    return dict(rows=frame.height, set_aside=len(bad), newest=str(newest))


def load_manifest():
    path = STATE / "manifest.json"
    return json.loads(path.read_text("utf8")) if path.exists() else {}


def run(today=None, only=None):
    today = today or dt.date.today()
    old, new = load_manifest(), {}
    kinds = [k for k in contracts.LAYOUTS if not only or k in only]
    with cf.ThreadPoolExecutor(6) as pool:
        plan = {k: pool.submit(discover, k, today) for k in kinds}
        jobs = {(k, p): pool.submit(download, p, old.get(p, {})) for k in kinds for p in plan[k].result()}
        fetched = {key: job.result() for key, job in jobs.items()}
    todo = []
    for (kind, path), entry in fetched.items():
        name = path.rsplit("/", 1)[-1].replace(".zip", ".parquet")
        if entry.get("code") == CODE and (CLEAN / kind / name).exists():
            new[path] = entry
        else:
            todo.append((kind, path, entry))
    # Two at a time: each large file needs over 1 GB while it is parsed.
    with cf.ProcessPoolExecutor(min(2, max(1, len(todo)))) as pool:
        results = pool.map(convert, *zip(*[(k, p) for k, p, _ in todo])) if todo else ()
        for (kind, path, entry), result in zip(todo, results):
            new[path] = entry | dict(kind=kind, code=CODE) | result
            before, rows = old.get(path, {}).get("rows"), result["rows"]
            if before and rows < before * 0.98:
                raise ContractError(f"{path}: rows fell from {before} to {rows}")
            print(f"{path}: {rows:,} rows, newest {result['newest']}, set aside {result['set_aside']}", flush=True)
    for kind in kinds:                                  # a renamed file must not be counted twice
        current = {p.rsplit("/", 1)[-1].replace(".zip", ".parquet") for k, p in fetched if k == kind}
        for leftover in (CLEAN / kind).glob("*.parquet"):
            if leftover.name not in current:
                leftover.unlink()
    if "complaints" in kinds:
        newest = max(dt.date.fromisoformat(e["newest"]) for e in new.values() if e["kind"] == "complaints")
        contracts.check_fresh("complaints", newest, today)
    write_atomic(STATE / "manifest.json", json.dumps(old | new if only else new, indent=1).encode())
    return new
