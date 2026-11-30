"""Service settings, read from environment variables."""

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from engine.config import SimConfig


@dataclass(frozen=True)
class Settings:
    """Where results live and who may call the API from a browser."""

    results_dir: Path = Path("outputs")
    cors_origins: tuple[str, ...] = ("http://localhost:3000",)  # Next.js dev server
    # Headline comparison across fleets: the full-year runs of the default fleet size.
    comparison_start: date = SimConfig.sim_start_date
    comparison_end: date = SimConfig.sim_end_date
    comparison_homes: int = SimConfig.fleet_homes
    comparison_baseline: str = "follow_plan, 4 wk"
    # Headline run for the web app: the latest comparison run of this setup and fleet (seed).
    headline_setup: str = "replan every 2 h, 8 wk"
    headline_seed: int = SimConfig.fleet_seed
    # Live sandbox: where its runs are saved, waiting runs allowed, saved runs kept.
    sandbox_dir: Path = Path("outputs/sandbox")
    sandbox_max_queue: int = 10
    sandbox_max_runs: int = 200

    @classmethod
    def from_env(cls) -> "Settings":
        """`FLEET_RESULTS_DIR`, `FLEET_SANDBOX_DIR` and `FLEET_CORS_ORIGINS` (comma-separated)
        override the defaults."""
        base = cls()
        origins = os.environ.get("FLEET_CORS_ORIGINS")
        return cls(
            results_dir=Path(os.environ.get("FLEET_RESULTS_DIR", base.results_dir)),
            sandbox_dir=Path(os.environ.get("FLEET_SANDBOX_DIR", base.sandbox_dir)),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip())
            if origins
            else base.cors_origins,
        )
