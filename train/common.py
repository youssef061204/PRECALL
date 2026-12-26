import sys
from pathlib import Path

import polars as pl

from precall import text
from precall.db import sql
from precall.paths import DATA, EVIDENCE, ROOT

sys.stdout.reconfigure(encoding="utf-8")
WORK = DATA / "train"
WORK.mkdir(parents=True, exist_ok=True)
GOLD = ROOT / "train" / "gold"
TEACHER = "Qwen/Qwen3-Embedding-0.6B"

__all__ = ["pl", "sql", "text", "DATA", "EVIDENCE", "ROOT"]
