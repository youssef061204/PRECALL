import numpy as np
import polars as pl

from precall import encode


def test_new_rows_are_added_after_the_old_ones(tmp_path, monkeypatch):
    monkeypatch.setattr(encode, "VECTORS", tmp_path)
    old = np.arange(3 * 256, dtype=np.float16).reshape(3, 256)
    np.save(tmp_path / "c.npy", old)
    pl.DataFrame({"odi": [1, 2, 3]}).write_parquet(tmp_path / "c.parquet")
    encode._append("c", pl.DataFrame({"odi": [4, 5]}), np.ones((2, 256), np.float32))
    stored = np.load(tmp_path / "c.npy")
    assert stored.shape == (5, 256) and (stored[:3] == old).all() and (stored[3:] == 1).all()
    assert pl.read_parquet(tmp_path / "c.parquet")["odi"].to_list() == [1, 2, 3, 4, 5]
