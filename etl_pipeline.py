"""
etl_pipeline.py
===============
Extract → Transform → Load pipeline for healthcare sensor data.

Steps
-----
1. EXTRACT  : Read raw CSV (or JSON) sensor data from disk.
2. TRANSFORM:
     - Drop fully-empty rows
     - Impute missing vitals with patient-level medians
     - Flag and clamp physiologically impossible values
     - Normalise temperature  (°C → rounded 2 dp)
     - Derive extra columns   (MAP, pulse pressure, risk_level)
     - Build daily-summary aggregates per patient
3. LOAD     : Hand off clean DataFrames to database_loader.py

Author : Healthcare Pipeline Project (Siemens-Oriented)
Date   : December 2025
"""

import logging
import os

import pandas as pd

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(os.path.dirname(__file__), "../logs/etl_pipeline.log"), mode="a"
        ),
    ],
)
logger = logging.getLogger(__name__)

# ── Physiological guard-rails (values outside → treated as sensor error) ───────
VALID_RANGES = {
    "heart_rate_bpm":    (20,  250),
    "systolic_bp_mmhg":  (50,  250),
    "diastolic_bp_mmhg": (30,  150),
    "spo2_pct":          (50,  100),
    "temperature_c":     (30.0, 42.0),
}

VITAL_COLS = list(VALID_RANGES.keys())


# ══════════════════════════════════════════════════════════════════════════════
#  EXTRACT
# ══════════════════════════════════════════════════════════════════════════════
def extract(csv_path: str) -> pd.DataFrame:
    """Read raw CSV sensor data and return a DataFrame."""
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"Raw data file not found: {csv_path}")

    logger.info("EXTRACT — reading %s", csv_path)
    df = pd.read_csv(csv_path, parse_dates=["timestamp"])
    logger.info("  Loaded %d rows × %d cols", *df.shape)
    return df


# ══════════════════════════════════════════════════════════════════════════════
#  TRANSFORM
# ══════════════════════════════════════════════════════════════════════════════
def _drop_empty_rows(df: pd.DataFrame) -> pd.DataFrame:
    """Remove rows where ALL vital columns are NaN (device completely offline)."""
    before = len(df)
    df = df.dropna(subset=VITAL_COLS, how="all")
    dropped = before - len(df)
    if dropped:
        logger.warning("  Dropped %d fully-empty rows (device offline).", dropped)
    return df.reset_index(drop=True)


def _clamp_outliers(df: pd.DataFrame) -> pd.DataFrame:
    """
    Replace physiologically impossible values with NaN so they are later
    imputed rather than polluting aggregations.
    """
    flagged = 0
    for col, (lo, hi) in VALID_RANGES.items():
        mask = df[col].notna() & ((df[col] < lo) | (df[col] > hi))
        flagged += mask.sum()
        df.loc[mask, col] = float("nan")
    if flagged:
        logger.warning("  Clamped %d out-of-range vital readings → NaN.", flagged)
    return df


def _impute_missing(df: pd.DataFrame) -> pd.DataFrame:
    """
    Impute remaining NaNs with the per-patient median for each vital.
    Any patient with no valid readings for a vital gets the global median.
    """
    for col in VITAL_COLS:
        # Per-patient median
        patient_medians = df.groupby("patient_id")[col].transform("median")
        global_median   = df[col].median()

        before = df[col].isna().sum()
        df[col] = df[col].fillna(patient_medians).fillna(global_median)
        after  = df[col].isna().sum()
        logger.info("  Imputed %s: %d NaNs filled (global median = %.1f).",
                    col, before - after, global_median)
    return df


def _derive_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add clinically meaningful derived columns:
      - MAP  : Mean Arterial Pressure  = diastolic + (pulse_pressure / 3)
      - pulse_pressure : systolic - diastolic
      - risk_level     : categorical ('Low', 'Medium', 'High', 'Critical')
    """
    df["pulse_pressure_mmhg"] = (
        df["systolic_bp_mmhg"] - df["diastolic_bp_mmhg"]
    ).round(1)

    df["map_mmhg"] = (
        df["diastolic_bp_mmhg"] + df["pulse_pressure_mmhg"] / 3
    ).round(1)

    # Temperature in Fahrenheit for US-format export
    df["temperature_f"] = (df["temperature_c"] * 9 / 5 + 32).round(1)

    # Risk classification (simple rule-based)
    def _classify_risk(row) -> str:
        if (row["heart_rate_bpm"] > 130 or row["heart_rate_bpm"] < 40
                or row["spo2_pct"] < 90
                or row["systolic_bp_mmhg"] > 170 or row["systolic_bp_mmhg"] < 80
                or row["temperature_c"] > 38.5):
            return "Critical"
        if (row["heart_rate_bpm"] > 110 or row["heart_rate_bpm"] < 50
                or row["spo2_pct"] < 94
                or row["systolic_bp_mmhg"] > 145 or row["systolic_bp_mmhg"] < 90):
            return "High"
        if (row["heart_rate_bpm"] > 100
                or row["systolic_bp_mmhg"] > 135
                or row["temperature_c"] > 37.5):
            return "Medium"
        return "Low"

    df["risk_level"] = df.apply(_classify_risk, axis=1)

    # Date parts (useful for time-dimension table)
    df["date"]  = df["timestamp"].dt.date.astype(str)
    df["hour"]  = df["timestamp"].dt.hour
    df["year"]  = df["timestamp"].dt.year
    df["month"] = df["timestamp"].dt.month
    df["day"]   = df["timestamp"].dt.day
    df["week"]  = df["timestamp"].dt.isocalendar().week.astype(int)

    logger.info("  Derived columns added: pulse_pressure, MAP, temperature_f, risk_level, date parts.")
    return df


def _round_vitals(df: pd.DataFrame) -> pd.DataFrame:
    """Round all numeric vital columns to 1 decimal place."""
    for col in VITAL_COLS:
        df[col] = df[col].round(1)
    return df


def transform(df: pd.DataFrame) -> pd.DataFrame:
    """Run the full transform chain and return a clean DataFrame."""
    logger.info("TRANSFORM — starting …")
    df = _drop_empty_rows(df)
    df = _clamp_outliers(df)
    df = _impute_missing(df)
    df = _round_vitals(df)
    df = _derive_columns(df)
    logger.info("TRANSFORM — complete. Output shape: %d rows × %d cols.", *df.shape)
    return df


# ══════════════════════════════════════════════════════════════════════════════
#  AGGREGATION  (separate helper, called by database_loader)
# ══════════════════════════════════════════════════════════════════════════════
def build_daily_summary(df: pd.DataFrame) -> pd.DataFrame:
    """
    Produce a daily per-patient summary:
      - average / min / max of each vital
      - dominant risk level
      - reading count
    """
    logger.info("AGGREGATE — building daily summary …")

    agg = df.groupby(["patient_id", "date"]).agg(
        reading_count      =("record_id",          "count"),
        avg_heart_rate     =("heart_rate_bpm",      "mean"),
        min_heart_rate     =("heart_rate_bpm",      "min"),
        max_heart_rate     =("heart_rate_bpm",      "max"),
        avg_systolic_bp    =("systolic_bp_mmhg",    "mean"),
        avg_diastolic_bp   =("diastolic_bp_mmhg",   "mean"),
        avg_spo2           =("spo2_pct",            "mean"),
        min_spo2           =("spo2_pct",            "min"),
        avg_temperature_c  =("temperature_c",       "mean"),
        max_temperature_c  =("temperature_c",       "max"),
        avg_map            =("map_mmhg",            "mean"),
        critical_readings  =("is_critical_flag",    "sum"),
    ).reset_index()

    # Round aggregated vitals
    float_cols = [c for c in agg.columns if agg[c].dtype == float]
    agg[float_cols] = agg[float_cols].round(2)

    logger.info("AGGREGATE — daily summary: %d rows.", len(agg))
    return agg


# ══════════════════════════════════════════════════════════════════════════════
#  DIMENSION TABLE BUILDERS
# ══════════════════════════════════════════════════════════════════════════════
def build_dim_patient(df: pd.DataFrame) -> pd.DataFrame:
    return (df[["patient_id", "patient_name"]]
            .drop_duplicates()
            .sort_values("patient_id")
            .reset_index(drop=True))


def build_dim_device(df: pd.DataFrame) -> pd.DataFrame:
    return (df[["device_id", "device_type", "firmware"]]
            .drop_duplicates()
            .sort_values("device_id")
            .reset_index(drop=True))


def build_dim_location(df: pd.DataFrame) -> pd.DataFrame:
    return (df[["location_id", "hospital", "city", "ward"]]
            .drop_duplicates()
            .sort_values("location_id")
            .reset_index(drop=True))


def build_dim_time(df: pd.DataFrame) -> pd.DataFrame:
    time_df = (df[["date", "year", "month", "day", "week", "hour"]]
               .drop_duplicates()
               .sort_values(["date", "hour"])
               .reset_index(drop=True))
    time_df.insert(0, "time_id", range(1, len(time_df) + 1))
    return time_df


# ══════════════════════════════════════════════════════════════════════════════
#  STAND-ALONE ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    BASE    = os.path.join(os.path.dirname(__file__), "..")
    raw_csv = os.path.join(BASE, "data/raw_sensor_data.csv")
    out_csv = os.path.join(BASE, "data/cleaned_sensor_data.csv")

    raw_df   = extract(raw_csv)
    clean_df = transform(raw_df)
    clean_df.to_csv(out_csv, index=False)

    summary_df = build_daily_summary(clean_df)
    summary_df.to_csv(os.path.join(BASE, "data/daily_summary.csv"), index=False)

    print(f"\n✅  ETL complete.")
    print(f"    Cleaned data  → data/cleaned_sensor_data.csv  ({len(clean_df):,} rows)")
    print(f"    Daily summary → data/daily_summary.csv  ({len(summary_df):,} rows)")
