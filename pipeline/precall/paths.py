"""Where things live. Set PRECALL_DATA to keep the data somewhere else."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("PRECALL_DATA", ROOT / "data"))
RAW, CLEAN, STATE = DATA / "raw", DATA / "clean", DATA / "state"
EVIDENCE = ROOT / "evidence"
