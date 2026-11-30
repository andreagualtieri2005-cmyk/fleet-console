"""Saved runs on disk: which ones exist, and loading each once."""

import json
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any

from engine.results import Run, load_run
from engine.score import PERIOD_COLUMNS

RUN_FILES = ["config.json", "summary.json", "fleet.parquet", "daily.parquet", "slots.parquet"]


class RunNotFound(KeyError):
    """No complete run folder with this id."""


class RunOutdated(ValueError):
    """Run written by an older engine: its daily rows lack columns the period totals need."""


class RunStore:
    """Run folders under `results_dir`. A run id is the folder name; only listed ids are read,
    so a request can never reach paths outside the folder. Loaded runs stay in memory (a
    full-year run is ~12 MB of half-hourly data, read once); beyond `max_loaded` the least
    recently used is dropped."""

    def __init__(self, results_dir: Path, max_loaded: int = 64) -> None:
        self.results_dir = results_dir
        self.max_loaded = max_loaded
        self._loaded: OrderedDict[str, Run] = OrderedDict()
        self._lock = Lock()

    def ids(self) -> list[str]:
        """Complete run folders, sorted (oldest first, as ids start with a timestamp)."""
        if not self.results_dir.is_dir():
            return []
        return sorted(
            d.name
            for d in self.results_dir.iterdir()
            if d.is_dir()
            and not d.name.endswith(".partial")
            and all((d / f).is_file() for f in RUN_FILES)
        )

    def _dir(self, run_id: str) -> Path:
        if run_id not in self.ids():
            raise RunNotFound(run_id)
        return self.results_dir / run_id

    def meta(self, run_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """Config and summary only (fast: no parquet)."""
        run_dir = self._dir(run_id)
        return (
            json.loads((run_dir / "config.json").read_text()),
            json.loads((run_dir / "summary.json").read_text()),
        )

    def run(self, run_id: str) -> Run:
        """The whole run, loaded on first use."""
        run_dir = self._dir(run_id)
        with self._lock:
            if run_id not in self._loaded:
                run = load_run(run_dir)
                missing = [c for c in PERIOD_COLUMNS if c not in run.daily]
                if missing:
                    raise RunOutdated(f"Run {run_id!r} lacks {missing}: re-run it")
                self._loaded[run_id] = run
                while len(self._loaded) > self.max_loaded:
                    self._loaded.popitem(last=False)
            self._loaded.move_to_end(run_id)
            return self._loaded[run_id]
