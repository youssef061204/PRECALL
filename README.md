# PRECALL

**Is it just me, or is my car defective?**

Describe what your car is doing. PRECALL finds the other owners who reported the same fault to the US safety regulator, what the manufacturer told its dealers, and whether a free repair exists.

> In development. Reports are not proof of a defect.

## Run it

Needs [uv](https://docs.astral.sh/uv/), about 3 GB of disk and 4 GB of free memory.

```
uv sync
uv run precall ingest   # download and check NHTSA's files
uv run precall build    # build and test the tables
uv run precall check    # every test group at once
```

Counts quoted anywhere come from [`evidence/`](evidence/). The full specification is in [MASTER_PROMPT.md](MASTER_PROMPT.md), and progress is in [STATE.md](STATE.md).
