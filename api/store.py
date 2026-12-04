"""Saved runs on disk: which ones exist, and loading each once."""

import json
from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Any

from engine.results import Run, load_run
from engine.run import is_complete
from engine.score import PERIOD_COLUMNS


class RunNotFound(KeyError):
    """No complete run folder with this id."""


class RunOutdated(ValueError):
    """Run written by an older engine: its daily rows lack columns the period totals need."""


class RunStore:
    """Run folders under `results_dir`. A run id is a plain folder name directly inside it
    (no separators, not starting with a dot), so a request can never reach paths outside the
    folder. Loaded runs stay in memory (a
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
        return sorted(d.name for d in self.results_dir.iterdir() if self._is_run(d))

    @staticmethod
    def _is_run(run_dir: Path) -> bool:
        return not run_dir.name.endswith(".partial") and is_complete(run_dir)

    def _dir(self, run_id: str) -> Path:
        """The folder of `run_id`, checked on its own (no listing of every run)."""
        run_dir = self.results_dir / run_id
        if (
            run_id.startswith(".")
            or run_dir.parent != self.results_dir
            or not self._is_run(run_dir)
        ):
            raise RunNotFound(run_id)
        return run_dir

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
