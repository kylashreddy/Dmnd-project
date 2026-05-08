"""
run_pipeline.py
===============
One-command entry point for the full healthcare data pipeline.

Steps
-----
  1. Generate synthetic sensor data
  2. Run ETL (extract / transform / load to SQLite)
  3. Export cleaned CSV & daily summary
  4. Render analytics dashboard (PNG)

Usage
-----
  python run_pipeline.py [--records N] [--skip-dashboard]
"""

import argparse
import logging
import os
import sys
import time

# Ensure scripts/ is on the path when run from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "scripts"))

from data_generator import generate_records, save_csv, save_json   # noqa: E402
from database_loader import run_pipeline                             # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
)
logger = logging.getLogger(__name__)

BASE = os.path.dirname(__file__)


def main(n_records: int = 10_000, skip_dashboard: bool = False) -> None:
    t0 = time.time()
    os.makedirs(os.path.join(BASE, "logs"),   exist_ok=True)
    os.makedirs(os.path.join(BASE, "data"),   exist_ok=True)
    os.makedirs(os.path.join(BASE, "output"), exist_ok=True)

    # ── Step 1 : Generate data ────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("  STEP 1 / 3  —  Data Generation")
    logger.info("=" * 60)
    records = generate_records(n_records=n_records, span_hours=48)
    save_csv(records,  os.path.join(BASE, "data/raw_sensor_data.csv"))
    save_json(records, os.path.join(BASE, "data/raw_sensor_sample.json"))

    # ── Step 2 : ETL → SQLite ─────────────────────────────────────────────────
    logger.info("=" * 60)
    logger.info("  STEP 2 / 3  —  ETL Pipeline → SQLite")
    logger.info("=" * 60)
    run_pipeline(
        raw_csv=os.path.join(BASE, "data/raw_sensor_data.csv"),
        db_path=os.path.join(BASE, "output/healthcare.db"),
    )

    # ── Step 3 : Dashboard ────────────────────────────────────────────────────
    if not skip_dashboard:
        logger.info("=" * 60)
        logger.info("  STEP 3 / 3  —  Dashboard Generation")
        logger.info("=" * 60)
        try:
            from dashboard import generate_dashboard  # noqa: E402
            generate_dashboard(
                db_path=os.path.join(BASE, "output/healthcare.db"),
                output_path=os.path.join(BASE, "output/healthcare_dashboard.png"),
            )
        except ImportError as exc:
            logger.warning("Dashboard skipped (matplotlib not available): %s", exc)

    elapsed = time.time() - t0
    logger.info("")
    logger.info("✅  Pipeline complete in %.1f s", elapsed)
    logger.info("    Raw CSV        → data/raw_sensor_data.csv")
    logger.info("    Raw JSON       → data/raw_sensor_sample.json")
    logger.info("    Database       → output/healthcare.db")
    logger.info("    Dashboard      → output/healthcare_dashboard.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Healthcare Data Pipeline Runner")
    parser.add_argument("--records",          type=int,  default=10_000,
                        help="Number of sensor records to generate (default: 10000)")
    parser.add_argument("--skip-dashboard",   action="store_true",
                        help="Skip matplotlib dashboard generation")
    args = parser.parse_args()
    main(n_records=args.records, skip_dashboard=args.skip_dashboard)
