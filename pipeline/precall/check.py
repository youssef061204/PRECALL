"""Run every group of tests at the same time and report each one."""
import concurrent.futures as cf
import shutil
import subprocess
import sys
import time

from .paths import DATA, ROOT


def groups():
    found = {"pipeline": [sys.executable, "-m", "pytest", "-q"]}
    if (DATA / "clean").exists():
        found["tables"] = [sys.executable, "-m", "precall.cli", "build"]
    npm, npx = shutil.which("npm"), shutil.which("npx")
    if npm and npx and (ROOT / "web/node_modules").exists():
        found["web"] = [npm, "--prefix", "web", "test"]
        found["pages"] = [npx, "--prefix", "web", "astro", "check", "--root", "web"]
    return found


def _one(item):
    name, command = item
    start = time.time()
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return name, done.returncode, time.time() - start, done.stdout + done.stderr


def run():
    failed = 0
    with cf.ThreadPoolExecutor() as pool:
        for name, code, seconds, output in pool.map(_one, groups().items()):
            print(f"{'ok  ' if code == 0 else 'FAIL'} {name} ({seconds:.0f} s)")
            if code:
                failed = 1
                print(output)
    return failed
