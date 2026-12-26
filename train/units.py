"""Every candidate fault at the start of every quarter since 2008, with what was public then and what followed."""
import concurrent.futures as cf

from common import WORK, pl

from precall import forecast

SPANS = [(2008, 2015), (2016, 2020), (2021, 2025)]      # about equal work

if __name__ == "__main__":
    with cf.ProcessPoolExecutor(3) as pool:
        parts = list(pool.map(forecast.build, *zip(*SPANS), [None] * 3, ["2200MB"] * 3))
    pl.concat(parts).write_parquet(WORK / "units.parquet")
