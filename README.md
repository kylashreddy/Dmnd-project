# Cloud-Based Healthcare Data Pipeline
### Siemens-Oriented Project  ·  December 2025

---

## Overview

A complete, end-to-end **healthcare analytics pipeline** that simulates real-world
hospital sensor data, processes it through an ETL pipeline, loads it into a
relational database with a STAR schema, and produces analytics dashboards and SQL
reports — all structured around the kind of architecture used by
**Siemens Healthineers** and similar medical-technology companies.

```
data_generator.py
      │
      ▼  raw CSV / JSON
etl_pipeline.py  (Extract → Transform → Aggregate)
      │
      ▼  clean DataFrames
database_loader.py  (STAR Schema → SQLite)
      │
      ▼
dashboard.py  →  healthcare_dashboard.png
```

---

## Project Structure

```
healthcare_pipeline/
│
├── run_pipeline.py          ← One-command entry point
│
├── scripts/
│   ├── data_generator.py    ← Synthetic sensor data generator
│   ├── etl_pipeline.py      ← Extract / Transform / Aggregate
│   ├── database_loader.py   ← Load into SQLite (STAR schema)
│   └── dashboard.py         ← Matplotlib analytics dashboard
│
├── sql/
│   └── healthcare_schema_and_queries.sql  ← DDL + 10 analytics queries
│
├── data/                    ← (auto-created) raw & cleaned datasets
├── output/                  ← (auto-created) DB + dashboard PNG
├── logs/                    ← (auto-created) per-module log files
│
└── README.md
```

---

## Quick Start

### 1 — Install dependencies

```bash
pip install pandas matplotlib
```

> Python 3.10+ required. No external DB server needed (uses SQLite).

### 2 — Run the full pipeline

```bash
# From the project root
python run_pipeline.py

# Generate a larger dataset
python run_pipeline.py --records 50000

# Skip dashboard (headless servers)
python run_pipeline.py --skip-dashboard
```

### 3 — Run individual steps

```bash
cd scripts

# Generate data only
python data_generator.py

# ETL only (needs raw_sensor_data.csv)
python etl_pipeline.py

# Load to DB (runs ETL internally)
python database_loader.py

# Render dashboard (needs healthcare.db)
python dashboard.py
```

---

## Data Model — STAR Schema

```
                    ┌────────────────┐
                    │  dim_patient   │
                    │  patient_id PK │
                    │  patient_name  │
                    └───────┬────────┘
                            │
 ┌──────────────┐   ┌───────▼──────────────────┐   ┌──────────────────┐
 │  dim_device  │   │  fact_patient_vitals      │   │  dim_location    │
 │  device_id PK│◄──│  record_id   PK           │──►│  location_id PK  │
 │  device_type │   │  patient_id  FK           │   │  hospital        │
 │  firmware    │   │  device_id   FK           │   │  city            │
 └──────────────┘   │  location_id FK           │   │  ward            │
                    │  time_id     FK           │   └──────────────────┘
 ┌──────────────┐   │                           │
 │  dim_time    │   │  heart_rate_bpm           │
 │  time_id  PK │◄──│  systolic_bp_mmhg         │
 │  date        │   │  diastolic_bp_mmhg        │
 │  year/month  │   │  spo2_pct                 │
 │  day/week    │   │  temperature_c / _f       │
 │  hour        │   │  pulse_pressure_mmhg      │
 └──────────────┘   │  map_mmhg                 │
                    │  risk_level               │
                    │  is_critical_flag         │
                    └───────────────────────────┘
```

**Additional table:** `daily_patient_summary` — pre-aggregated daily stats per patient
(speeds up dashboard and reporting queries).

---

## Simulated Data

| Field               | Description                         | Range / Values               |
|---------------------|-------------------------------------|------------------------------|
| `heart_rate_bpm`    | Heart rate                          | 60–100 normal; 35–160 critical |
| `systolic_bp_mmhg`  | Systolic blood pressure             | 100–130 normal; 70–180 critical |
| `diastolic_bp_mmhg` | Diastolic blood pressure            | 65–85 normal; 40–110 critical |
| `spo2_pct`          | Blood oxygen saturation             | 95–100 normal; 70–94 critical |
| `temperature_c`     | Body temperature (°C)               | 36.1–37.2 normal; 34–39.5 critical |
| `risk_level`        | Derived classification              | Low / Medium / High / Critical |

- **10 patients**, 5 hospital locations, 5 device types
- **3% missing-value rate** (sensor dropout simulation)
- **5% anomaly/critical rate**

---

## ETL Transform Steps

1. **Drop** rows where all vitals are NULL (device completely offline)
2. **Clamp** physiologically impossible values → replace with NaN
3. **Impute** remaining NaNs with per-patient median → fallback to global median
4. **Round** all vitals to 1 decimal place
5. **Derive** `pulse_pressure`, `MAP`, `temperature_f`, `risk_level`
6. **Extract** date parts for time-dimension table

---

## SQL Analytics Included

| # | Query                                   |
|---|-----------------------------------------|
| 1 | Average heart rate per patient          |
| 2 | Abnormal readings detection (alerts)    |
| 3 | Daily health summary per patient        |
| 4 | Weekly summary with trend              |
| 5 | Top 10 most critical patients           |
| 6 | 6-hour rolling health trend             |
| 7 | Ward-level critical alert counts        |
| 8 | Device reliability stats                |
| 9 | Patients with consistently low SpO2     |
|10 | Hourly reading volume                   |

---

## Azure Conceptual Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        AZURE CLOUD PLATFORM                         │
│                                                                     │
│  Hospital Sensors / IoT Devices                                     │
│       │                                                             │
│       ▼                                                             │
│  ┌──────────────────┐    ┌─────────────────────────────────┐        │
│  │  Azure IoT Hub   │───►│  Azure Blob Storage             │        │
│  │  (device ingress)│    │  (raw CSV / JSON landing zone)  │        │
│  └──────────────────┘    └──────────────┬──────────────────┘        │
│                                         │                           │
│                          ┌──────────────▼──────────────────┐        │
│                          │  Azure Data Factory              │        │
│                          │  ETL Orchestration               │        │
│                          │  (maps to etl_pipeline.py)       │        │
│                          └──────────────┬──────────────────┘        │
│                                         │                           │
│               ┌─────────────────────────┼──────────────────┐        │
│               ▼                         ▼                  ▼        │
│  ┌────────────────────┐  ┌─────────────────────┐  ┌──────────────┐  │
│  │  Azure SQL Database│  │  Azure Synapse      │  │  Power BI    │  │
│  │  (STAR schema,     │  │  Analytics          │  │  (dashboards)│  │
│  │   processed data)  │  │  (large-scale SQL)  │  │              │  │
│  └────────────────────┘  └─────────────────────┘  └──────────────┘  │
│                                                                     │
│  ── REAL-TIME PATH (optional) ────────────────────────────────────  │
│  IoT Hub ──► Azure Event Hubs ──► Azure Stream Analytics            │
│                                       │                             │
│                                       ▼                             │
│                               Real-time alerts / Power BI           │
│                               streaming dashboard                   │
└─────────────────────────────────────────────────────────────────────┘
```

### Azure Service Mapping

| Azure Service          | Role in Pipeline                                  | Local Equivalent           |
|------------------------|---------------------------------------------------|----------------------------|
| Azure IoT Hub          | Ingests streaming sensor data from devices        | `data_generator.py` JSONL  |
| Azure Blob Storage     | Raw data landing zone (CSV / JSON)                | `data/` folder             |
| Azure Data Factory     | Orchestrates ETL pipelines, scheduling, monitoring| `run_pipeline.py`          |
| Azure SQL Database     | Stores processed STAR-schema data                 | SQLite `healthcare.db`     |
| Azure Synapse Analytics| Large-scale SQL analytics on processed data       | `sql/` query files         |
| Azure Stream Analytics | Real-time SQL over streaming sensor events        | JSONL streaming simulation |
| Power BI               | Interactive dashboards and reports                | `dashboard.py` (matplotlib)|
| Azure Monitor          | Logging, alerting, pipeline health                | Python `logging` module    |

---

## Dashboard Panels

The generated `output/healthcare_dashboard.png` contains:

1. **Average Heart Rate per Patient** — horizontal bar chart
2. **Risk Level Distribution** — donut pie chart
3. **SpO2 per Patient** — grouped bars (avg vs min)
4. **Hourly Reading Volume** — area chart (total + critical overlay)
5. **Blood Pressure Trend** — line chart over time
6. **Critical Alerts by Ward** — horizontal bar chart

---

## Logging

Each script writes to its own log file in `logs/`:

| File                        | Contents                           |
|-----------------------------|------------------------------------|
| `logs/data_generator.log`   | Generation stats, record counts    |
| `logs/etl_pipeline.log`     | Missing-value counts, imputation   |
| `logs/database_loader.log`  | Row counts per table loaded        |

---

## Industry Relevance — Siemens Context

This project mirrors real workflows used in Siemens Healthineers products:

- **STAR schema** is the standard for medical-device data warehouses
- **Sensor dropout handling** and imputation reflect real ICU monitor behavior
- **Mean Arterial Pressure (MAP)** is a standard derived clinical metric
- **Risk classification** mimics early-warning score systems (NEWS2, MEWS)
- **Azure Data Factory** is widely used for hospital data integration
- **Azure IoT Hub** powers real-time telemetry for Siemens MAGNETOM / SOMATOM devices

---

*Project for academic and portfolio demonstration purposes.  
Patient data is entirely synthetic; no real patient information is used.*
