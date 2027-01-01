"""Time the home page's panel step against an earlier version of the code, and check that both write the same files.

    uv run python train/field_bench.py 84afdcc        needs the tables, vectors and cases of a finished run
"""
import datetime as dt
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from precall import faults
from precall.paths import DATA, ROOT

RUNS = 3
CODE = """
import datetime as dt, multiprocessing, sys, time
from pathlib import Path
if __name__ == "__main__":
    multiprocessing.set_start_method("spawn", force=True)
    sys.path.insert(0, sys.argv[1])
    from precall import faults
    faults.SITE = Path(sys.argv[2])
    start = time.perf_counter()
    faults.write_field(dt.date.fromisoformat(sys.argv[3]))
    print(time.perf_counter() - start)
"""


def main(revision):
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        (folder / "run.py").write_text(CODE, "utf8")
        archive = subprocess.run(["git", "archive", revision, "pipeline"], cwd=ROOT, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-xf", "-"], cwd=folder, input=archive, check=True)
        code, seconds, written = dict(old=folder / "pipeline", new=ROOT / "pipeline"), dict(old=[], new=[]), {}
        for _ in range(RUNS):
            for name in code:
                site = folder / name
                (site / "car").mkdir(parents=True, exist_ok=True)
                for path in (faults.SITE / "car").glob("*.gz"):      # only the names are read
                    (site / "car" / path.name).touch()
                done = subprocess.run([sys.executable, folder / "run.py", code[name], site, str(dt.date.today())], env=os.environ | dict(PRECALL_DATA=str(DATA)),
                                      capture_output=True, text=True, check=True)
                seconds[name].append(float(done.stdout.split()[-1]))
                written[name] = [(site / f).read_bytes() for f in ("field.bin", "field.json")]
                print(f"{name}: {seconds[name][-1]:.1f} s", flush=True)
                time.sleep(1)
    middle = {name: statistics.median(times) for name, times in seconds.items()}
    print(f"median: old {middle['old']:.1f} s, new {middle['new']:.1f} s, {middle['old'] / middle['new']:.0f} times faster, files {'the same' if written['old'] == written['new'] else 'DIFFERENT'}")


if __name__ == "__main__":
    main(sys.argv[1])
