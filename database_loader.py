"""
database_loader.py
==================
Loads transformed healthcare data into a SQLite database using a STAR schema.

Schema
------
  Fact  : fact_patient_vitals
  Dims  : dim_patient, dim_device, dim_location, dim_time

Also creates and populates:
  - daily_patient_summary  (pre-aggregated analytics table)

Author : Healthcare Pipeline Project (Siemens-Oriented)
Date   : December 2025
"""

import logging
import os
import sqlite3

import pandas as pd

from etl_pipeline import (
    build_daily_summary,
    build_dim_device,
    build_dim_location,
    build_dim_patient,
    build_dim_time,
    extract,
    transform,
)

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(os.path.dirname(__file__), "../logs/database_loader.log"), mode="a"
        ),
    ],
)
logger = logging.getLogger(__name__)

# ── SQL DDL ────────────────────────────────────────────────────────────────────
DDL = """
-- ─────────────────────────────────────────────
--  DIMENSION TABLES
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS dim_patient (
    patient_id   TEXT PRIMARY KEY,
    patient_name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_device (
    device_id   TEXT PRIMARY KEY,
    device_type TEXT NOT NULL,
    firmware    TEXT
);

CREATE TABLE IF NOT EXISTS dim_location (
    location_id TEXT PRIMARY KEY,
    hospital    TEXT NOT NULL,
    city        TEXT NOT NULL,
    ward        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_time (
    time_id  INTEGER PRIMARY KEY,
    date     TEXT NOT NULL,
    year     INTEGER,
    month    INTEGER,
    day      INTEGER,
    week     INTEGER,
    hour     INTEGER
);

-- ─────────────────────────────────────────────
--  FACT TABLE
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS fact_patient_vitals (
    record_id            TEXT    PRIMARY KEY,
    patient_id           TEXT    REFERENCES dim_patient(patient_id),
    device_id            TEXT    REFERENCES dim_device(device_id),
    location_id          TEXT    REFERENCES dim_location(location_id),
    time_id              INTEGER REFERENCES dim_time(time_id),
    timestamp            TEXT    NOT NULL,

    -- Vitals
    heart_rate_bpm       REAL,
    systolic_bp_mmhg     REAL,
    diastolic_bp_mmhg    REAL,
    spo2_pct             REAL,
    temperature_c        REAL,
    temperature_f        REAL,
    pulse_pressure_mmhg  REAL,
    map_mmhg             REAL,

    -- Classification
    risk_level           TEXT,
    is_critical_flag     INTEGER DEFAULT 0
);

-- ─────────────────────────────────────────────
--  SUMMARY TABLE  (pre-aggregated)
-- ─────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS daily_patient_summary (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id         TEXT,
    date               TEXT,
    reading_count      INTEGER,
    avg_heart_rate     REAL,
    min_heart_rate     REAL,
    max_heart_rate     REAL,
    avg_systolic_bp    REAL,
    avg_diastolic_bp   REAL,
    avg_spo2           REAL,
    min_spo2           REAL,
    avg_temperature_c  REAL,
    max_temperature_c  REAL,
    avg_map            REAL,
    critical_readings  INTEGER
);
"""


# ── Loader ─────────────────────────────────────────────────────────────────────
class DatabaseLoader:
    """Manages connection and loading for the healthcare SQLite DB."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.execute("PRAGMA foreign_keys = OFF;")   # enabled after load
        self.conn.execute("PRAGMA journal_mode = WAL;")
        logger.info("Connected to SQLite DB → %s", db_path)

    # ── Schema creation ────────────────────────────────────────────────────────
    def create_schema(self) -> None:
        """Execute DDL to create all tables."""
        logger.info("Creating STAR schema tables …")
        self.conn.executescript(DDL)
        self.conn.commit()
        logger.info("Schema created / verified.")

    # ── Generic upsert helper ──────────────────────────────────────────────────
    def _load_df(self, df: pd.DataFrame, table: str, if_exists: str = "append") -> int:
        """Write a DataFrame to the DB table. Returns row count inserted."""
        df.to_sql(table, self.conn, if_exists=if_exists, index=False, method="multi", chunksize=500)
        count = pd.read_sql(f"SELECT COUNT(*) AS n FROM {table}", self.conn).iloc[0, 0]
        logger.info("  %-30s → %d rows total.", table, count)
        return count

    # ── Individual loaders ─────────────────────────────────────────────────────
    def load_dimensions(
        self,
        dim_patient: pd.DataFrame,
        dim_device: pd.DataFrame,
        dim_location: pd.DataFrame,
        dim_time: pd.DataFrame,
    ) -> None:
        logger.info("LOAD — dimension tables …")
        # Replace ensures idempotent re-runs
        self._load_df(dim_patient,  "dim_patient",  if_exists="replace")
        self._load_df(dim_device,   "dim_device",   if_exists="replace")
        self._load_df(dim_location, "dim_location", if_exists="replace")
        self._load_df(dim_time,     "dim_time",     if_exists="replace")

    def load_fact(self, fact_df: pd.DataFrame) -> None:
        """Load the main fact table (patient vitals)."""
        logger.info("LOAD — fact_patient_vitals (%d rows) …", len(fact_df))
        # Map timestamp + patient → time_id
        time_map = pd.read_sql(
            "SELECT time_id, date, hour FROM dim_time", self.conn
        )
        merged = fact_df.merge(
            time_map, on=["date", "hour"], how="left"
        )

        cols = [
            "record_id", "patient_id", "device_id", "location_id", "time_id",
            "timestamp", "heart_rate_bpm", "systolic_bp_mmhg", "diastolic_bp_mmhg",
            "spo2_pct", "temperature_c", "temperature_f",
            "pulse_pressure_mmhg", "map_mmhg", "risk_level", "is_critical_flag",
        ]
        self._load_df(merged[cols], "fact_patient_vitals", if_exists="replace")

    def load_summary(self, summary_df: pd.DataFrame) -> None:
        logger.info("LOAD — daily_patient_summary …")
        self._load_df(summary_df, "daily_patient_summary", if_exists="replace")

    def close(self) -> None:
        self.conn.close()
        logger.info("DB connection closed.")


# ══════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
def run_pipeline(raw_csv: str, db_path: str) -> None:
    """Full ETL → DB pipeline in one call."""
    # 1. Extract & Transform
    raw_df   = extract(raw_csv)
    clean_df = transform(raw_df)

    # 2. Build dimension frames
    dim_patient  = build_dim_patient(clean_df)
    dim_device   = build_dim_device(clean_df)
    dim_location = build_dim_location(clean_df)
    dim_time     = build_dim_time(clean_df)
    summary_df   = build_daily_summary(clean_df)

    # 3. Load into DB
    loader = DatabaseLoader(db_path)
    loader.create_schema()
    loader.load_dimensions(dim_patient, dim_device, dim_location, dim_time)
    loader.load_fact(clean_df)
    loader.load_summary(summary_df)
    loader.close()

    logger.info("✅  Full pipeline finished. DB → %s", db_path)


if __name__ == "__main__":
    BASE    = os.path.join(os.path.dirname(__file__), "..")
    raw_csv = os.path.join(BASE, "data/raw_sensor_data.csv")
    db_path = os.path.join(BASE, "output/healthcare.db")

    run_pipeline(raw_csv, db_path)

    print(f"\n✅  Database ready → {db_path}")
    print("    Tables: dim_patient, dim_device, dim_location, dim_time,")
    print("            fact_patient_vitals, daily_patient_summary")
