"""
data_generator.py
=================
Simulates real-world healthcare sensor data for hospital patients.
Generates heart rate, blood pressure, SpO2, and temperature readings
across multiple patients, devices, and hospital locations.

Author : Healthcare Pipeline Project (Siemens-Oriented)
Date   : December 2025
"""

import csv
import json
import logging
import os
import random
from datetime import datetime, timedelta

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  [%(levelname)s]  %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(os.path.join(os.path.dirname(__file__), "../logs/data_generator.log"), mode="a"),
    ],
)
logger = logging.getLogger(__name__)

# ── Reference data ─────────────────────────────────────────────────────────────
HOSPITAL_LOCATIONS = [
    {"location_id": "LOC001", "hospital": "Siemens City Hospital",    "city": "Munich",    "ward": "ICU"},
    {"location_id": "LOC002", "hospital": "Siemens City Hospital",    "city": "Munich",    "ward": "General"},
    {"location_id": "LOC003", "hospital": "Healthtech Medical Center", "city": "Berlin",   "ward": "Cardiology"},
    {"location_id": "LOC004", "hospital": "Healthtech Medical Center", "city": "Berlin",   "ward": "Emergency"},
    {"location_id": "LOC005", "hospital": "NovaCare Institute",        "city": "Hamburg",  "ward": "Pediatrics"},
]

DEVICES = [
    {"device_id": "DEV-A01", "device_type": "Siemens Healthineers SC2000", "firmware": "v3.2.1"},
    {"device_id": "DEV-A02", "device_type": "Siemens Healthineers SC2000", "firmware": "v3.2.1"},
    {"device_id": "DEV-B01", "device_type": "Philips IntelliVue MX800",    "firmware": "v5.1.0"},
    {"device_id": "DEV-B02", "device_type": "Philips IntelliVue MX800",    "firmware": "v5.0.3"},
    {"device_id": "DEV-C01", "device_type": "GE CARESCAPE B650",           "firmware": "v2.8.7"},
]

PATIENT_NAMES = [
    ("P001", "Aria Schmidt"),    ("P002", "Lukas Weber"),
    ("P003", "Emma Müller"),     ("P004", "Noah Fischer"),
    ("P005", "Mia Hoffmann"),    ("P006", "Liam Braun"),
    ("P007", "Sophia Klein"),    ("P008", "Elias Wolf"),
    ("P009", "Hannah Schäfer"),  ("P010", "Leon Richter"),
]

# Normal physiological ranges
VITALS_CONFIG = {
    "normal": {
        "heart_rate":      (60,  100),   # bpm
        "systolic_bp":     (100, 130),   # mmHg
        "diastolic_bp":    (65,  85),    # mmHg
        "spo2":            (95,  100),   # %
        "temperature_c":   (36.1, 37.2), # °C
    },
    "critical": {
        "heart_rate":      (35,  160),
        "systolic_bp":     (70,  180),
        "diastolic_bp":    (40,  110),
        "spo2":            (70,  94),
        "temperature_c":   (34.0, 39.5),
    },
}

MISSING_VALUE_RATE  = 0.03   # 3 % of readings have a missing value
ANOMALY_RATE        = 0.05   # 5 % of readings are critical/anomalous


# ── Helper functions ───────────────────────────────────────────────────────────
def _rand_vital(key: str, is_critical: bool) -> float:
    """Return a random vital measurement for the given key."""
    mode   = "critical" if is_critical else "normal"
    lo, hi = VITALS_CONFIG[mode][key]
    value  = round(random.uniform(lo, hi), 1)
    return value


def _maybe_missing(value, rate: float = MISSING_VALUE_RATE):
    """Randomly replace a value with None to simulate sensor dropout."""
    return None if random.random() < rate else value


def generate_records(
    n_records: int = 10_000,
    start_dt: datetime | None = None,
    span_hours: int = 48,
) -> list[dict]:
    """
    Generate *n_records* synthetic sensor readings spread over *span_hours*.

    Parameters
    ----------
    n_records   : total number of readings to produce
    start_dt    : starting datetime (defaults to 48 h before now)
    span_hours  : time window in hours

    Returns
    -------
    List of dicts, each representing one sensor reading.
    """
    if start_dt is None:
        start_dt = datetime.now() - timedelta(hours=span_hours)

    records = []
    total_seconds = span_hours * 3600

    logger.info("Generating %d synthetic sensor records …", n_records)

    for i in range(n_records):
        patient_id, patient_name = random.choice(PATIENT_NAMES)
        device     = random.choice(DEVICES)
        location   = random.choice(HOSPITAL_LOCATIONS)
        is_critical = random.random() < ANOMALY_RATE

        ts = start_dt + timedelta(seconds=random.randint(0, total_seconds))

        record = {
            # Identifiers
            "record_id":    f"REC{i+1:07d}",
            "patient_id":   patient_id,
            "patient_name": patient_name,
            "device_id":    device["device_id"],
            "device_type":  device["device_type"],
            "firmware":     device["firmware"],
            "location_id":  location["location_id"],
            "hospital":     location["hospital"],
            "city":         location["city"],
            "ward":         location["ward"],
            "timestamp":    ts.strftime("%Y-%m-%d %H:%M:%S"),

            # Vitals (with deliberate missing-value injection)
            "heart_rate_bpm":   _maybe_missing(_rand_vital("heart_rate",    is_critical)),
            "systolic_bp_mmhg": _maybe_missing(_rand_vital("systolic_bp",   is_critical)),
            "diastolic_bp_mmhg":_maybe_missing(_rand_vital("diastolic_bp",  is_critical)),
            "spo2_pct":         _maybe_missing(_rand_vital("spo2",          is_critical)),
            "temperature_c":    _maybe_missing(_rand_vital("temperature_c", is_critical)),

            # Meta
            "is_critical_flag": int(is_critical),
        }
        records.append(record)

    records.sort(key=lambda r: r["timestamp"])
    logger.info("Record generation complete.")
    return records


def save_csv(records: list[dict], path: str) -> None:
    """Write records to a CSV file."""
    if not records:
        logger.warning("No records to write.")
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=records[0].keys())
        writer.writeheader()
        writer.writerows(records)
    logger.info("CSV saved → %s  (%d rows)", path, len(records))


def save_json(records: list[dict], path: str, batch_size: int = 1000) -> None:
    """
    Write records to a JSON file as a list of objects.
    Also creates a sample JSONL file (one JSON object per line) to simulate
    a streaming / event-hub format.
    """
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(records[:batch_size], fh, indent=2)
    logger.info("JSON (sample %d) saved → %s", batch_size, path)

    jsonl_path = path.replace(".json", ".jsonl")
    with open(jsonl_path, "w", encoding="utf-8") as fh:
        for rec in records[:batch_size]:
            fh.write(json.dumps(rec) + "\n")
    logger.info("JSONL (streaming format) saved → %s", jsonl_path)


# ── Entry point ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    BASE = os.path.join(os.path.dirname(__file__), "..")

    records = generate_records(n_records=10_000, span_hours=48)

    save_csv(records,  os.path.join(BASE, "data/raw_sensor_data.csv"))
    save_json(records, os.path.join(BASE, "data/raw_sensor_sample.json"))

    print(f"\n✅  Generated {len(records):,} records successfully.")
    print("    CSV  → data/raw_sensor_data.csv")
    print("    JSON → data/raw_sensor_sample.json")
    print("    JSONL→ data/raw_sensor_sample.jsonl")
