"""Analytical storage: Parquet datasets queried through DuckDB. Separate from
the structured application database; local research remains accessible offline."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path


class AnalyticsStore:
    def __init__(self, directory: str):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self._con = None

    @property
    def con(self):
        import duckdb

        if self._con is None:
            self._con = duckdb.connect(str(self.directory / "hail_analytics.duckdb"))
        return self._con

    def save(self, name: str, df) -> dict:
        import pandas as pd

        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        path = self.directory / f"{name}__{ts}.parquet"
        df.to_parquet(path)
        return {"name": name, "path": str(path), "rows": int(len(df))}

    def query(self, sql: str):
        return self.con.execute(sql).fetchall()

    def datasets(self) -> list[dict]:
        return [{"name": p.stem.split("__")[0], "file": p.name}
                for p in sorted(self.directory.glob("*.parquet"))]

    def close(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None
