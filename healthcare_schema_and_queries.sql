-- =============================================================================
--  healthcare_schema_and_queries.sql
--  Cloud-Based Healthcare Data Pipeline — Siemens-Oriented Project
--  December 2025
-- =============================================================================

-- ─────────────────────────────────────────────────────────────────────────────
--  SECTION 1 : STAR SCHEMA DDL
-- ─────────────────────────────────────────────────────────────────────────────

-- DIMENSION : Patient
CREATE TABLE IF NOT EXISTS dim_patient (
    patient_id   TEXT PRIMARY KEY,        -- e.g. 'P001'
    patient_name TEXT NOT NULL            -- Full name
);

-- DIMENSION : Device
CREATE TABLE IF NOT EXISTS dim_device (
    device_id   TEXT PRIMARY KEY,         -- e.g. 'DEV-A01'
    device_type TEXT NOT NULL,            -- Manufacturer / model string
    firmware    TEXT                      -- Firmware version
);

-- DIMENSION : Location
CREATE TABLE IF NOT EXISTS dim_location (
    location_id TEXT PRIMARY KEY,         -- e.g. 'LOC001'
    hospital    TEXT NOT NULL,
    city        TEXT NOT NULL,
    ward        TEXT NOT NULL             -- ICU, General, Cardiology …
);

-- DIMENSION : Time
CREATE TABLE IF NOT EXISTS dim_time (
    time_id  INTEGER PRIMARY KEY,
    date     TEXT NOT NULL,              -- 'YYYY-MM-DD'
    year     INTEGER,
    month    INTEGER,
    day      INTEGER,
    week     INTEGER,                    -- ISO week number
    hour     INTEGER
);

-- FACT : Patient Vitals  (central table of the star)
CREATE TABLE IF NOT EXISTS fact_patient_vitals (
    record_id            TEXT    PRIMARY KEY,
    patient_id           TEXT    REFERENCES dim_patient(patient_id),
    device_id            TEXT    REFERENCES dim_device(device_id),
    location_id          TEXT    REFERENCES dim_location(location_id),
    time_id              INTEGER REFERENCES dim_time(time_id),
    timestamp            TEXT    NOT NULL,

    -- Raw sensor measurements
    heart_rate_bpm       REAL,
    systolic_bp_mmhg     REAL,
    diastolic_bp_mmhg    REAL,
    spo2_pct             REAL,
    temperature_c        REAL,
    temperature_f        REAL,

    -- Derived clinical metrics
    pulse_pressure_mmhg  REAL,           -- systolic − diastolic
    map_mmhg             REAL,           -- Mean Arterial Pressure

    -- Classification
    risk_level           TEXT,           -- 'Low' | 'Medium' | 'High' | 'Critical'
    is_critical_flag     INTEGER DEFAULT 0
);

-- PRE-AGGREGATED summary table (speeds up dashboard queries)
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


-- ─────────────────────────────────────────────────────────────────────────────
--  SECTION 2 : ANALYTICS QUERIES
-- ─────────────────────────────────────────────────────────────────────────────

-- ── Q1 : Average heart rate per patient (all time) ────────────────────────────
SELECT
    p.patient_id,
    p.patient_name,
    ROUND(AVG(f.heart_rate_bpm), 1)  AS avg_heart_rate_bpm,
    ROUND(MIN(f.heart_rate_bpm), 1)  AS min_heart_rate_bpm,
    ROUND(MAX(f.heart_rate_bpm), 1)  AS max_heart_rate_bpm,
    COUNT(*)                          AS total_readings
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id = p.patient_id
GROUP BY p.patient_id, p.patient_name
ORDER BY avg_heart_rate_bpm DESC;


-- ── Q2 : Abnormal readings detection ─────────────────────────────────────────
--   Abnormal thresholds:
--     Heart rate  : < 50 or > 120 bpm
--     SpO2        : < 92 %
--     Systolic BP : < 90 or > 160 mmHg
--     Temperature : > 38.0 °C
SELECT
    f.record_id,
    f.timestamp,
    p.patient_name,
    l.hospital,
    l.ward,
    f.heart_rate_bpm,
    f.spo2_pct,
    f.systolic_bp_mmhg,
    f.temperature_c,
    f.risk_level,
    CASE
        WHEN f.heart_rate_bpm  < 50  OR f.heart_rate_bpm  > 120 THEN 'Abnormal HR'
        WHEN f.spo2_pct        < 92                              THEN 'Low SpO2'
        WHEN f.systolic_bp_mmhg < 90  OR f.systolic_bp_mmhg > 160 THEN 'Abnormal BP'
        WHEN f.temperature_c   > 38.0                            THEN 'Fever'
        ELSE 'Multiple Flags'
    END AS alert_reason
FROM fact_patient_vitals f
JOIN dim_patient  p ON f.patient_id  = p.patient_id
JOIN dim_location l ON f.location_id = l.location_id
WHERE
    f.heart_rate_bpm   < 50  OR f.heart_rate_bpm  > 120
    OR f.spo2_pct      < 92
    OR f.systolic_bp_mmhg < 90 OR f.systolic_bp_mmhg > 160
    OR f.temperature_c > 38.0
ORDER BY f.timestamp DESC
LIMIT 100;


-- ── Q3 : Daily health summary per patient ────────────────────────────────────
SELECT
    p.patient_name,
    t.date,
    ROUND(AVG(f.heart_rate_bpm),   1)  AS avg_hr,
    ROUND(AVG(f.systolic_bp_mmhg), 1)  AS avg_systolic,
    ROUND(AVG(f.diastolic_bp_mmhg),1)  AS avg_diastolic,
    ROUND(AVG(f.spo2_pct),         1)  AS avg_spo2,
    ROUND(AVG(f.temperature_c),    1)  AS avg_temp_c,
    SUM(f.is_critical_flag)             AS critical_count,
    COUNT(*)                            AS total_readings
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id  = p.patient_id
JOIN dim_time    t ON f.time_id     = t.time_id
GROUP BY p.patient_name, t.date
ORDER BY t.date, p.patient_name;


-- ── Q4 : Weekly summary with trend direction ──────────────────────────────────
SELECT
    p.patient_name,
    t.year,
    t.week,
    ROUND(AVG(f.heart_rate_bpm),   1)  AS avg_weekly_hr,
    ROUND(AVG(f.spo2_pct),         1)  AS avg_weekly_spo2,
    ROUND(AVG(f.systolic_bp_mmhg), 1)  AS avg_weekly_systolic,
    SUM(f.is_critical_flag)             AS critical_episodes,
    COUNT(*)                            AS readings
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id = p.patient_id
JOIN dim_time    t ON f.time_id    = t.time_id
GROUP BY p.patient_name, t.year, t.week
ORDER BY t.year, t.week, p.patient_name;


-- ── Q5 : Top 10 most critical patients ───────────────────────────────────────
SELECT
    p.patient_id,
    p.patient_name,
    COUNT(*)                                     AS total_readings,
    SUM(f.is_critical_flag)                      AS critical_count,
    ROUND(100.0 * SUM(f.is_critical_flag)
          / COUNT(*), 2)                         AS critical_pct,
    ROUND(AVG(f.heart_rate_bpm),   1)            AS avg_hr,
    ROUND(MIN(f.spo2_pct),         1)            AS min_spo2,
    ROUND(MAX(f.systolic_bp_mmhg), 1)            AS max_systolic
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id = p.patient_id
GROUP BY p.patient_id, p.patient_name
ORDER BY critical_pct DESC
LIMIT 10;


-- ── Q6 : Patient health trend over time (rolling 6-hour window concept) ────────
--   Shows readings per patient grouped by date and 6-hour block
SELECT
    p.patient_name,
    t.date,
    (t.hour / 6) * 6              AS hour_block_start,
    ROUND(AVG(f.heart_rate_bpm),  1) AS avg_hr,
    ROUND(AVG(f.spo2_pct),        1) AS avg_spo2,
    ROUND(AVG(f.map_mmhg),        1) AS avg_map,
    COUNT(*)                          AS readings
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id = p.patient_id
JOIN dim_time    t ON f.time_id    = t.time_id
GROUP BY p.patient_name, t.date, hour_block_start
ORDER BY p.patient_name, t.date, hour_block_start;


-- ── Q7 : Ward-level critical alert counts ─────────────────────────────────────
SELECT
    l.hospital,
    l.city,
    l.ward,
    COUNT(*)                    AS total_readings,
    SUM(f.is_critical_flag)     AS critical_alerts,
    ROUND(100.0 * SUM(f.is_critical_flag) / COUNT(*), 2) AS alert_rate_pct
FROM fact_patient_vitals f
JOIN dim_location l ON f.location_id = l.location_id
GROUP BY l.hospital, l.city, l.ward
ORDER BY alert_rate_pct DESC;


-- ── Q8 : Device reliability (null / missing reading rate) ─────────────────────
--   (NULLs were imputed in ETL; this queries the raw pre-imputation backup
--    — adapt table name if you preserve a raw table)
SELECT
    d.device_id,
    d.device_type,
    d.firmware,
    COUNT(*)          AS readings_produced,
    SUM(f.is_critical_flag) AS critical_events
FROM fact_patient_vitals f
JOIN dim_device d ON f.device_id = d.device_id
GROUP BY d.device_id, d.device_type, d.firmware
ORDER BY critical_events DESC;


-- ── Q9 : Patients with consistently low SpO2 (risk of hypoxia) ────────────────
SELECT
    p.patient_name,
    ROUND(AVG(f.spo2_pct), 1)  AS avg_spo2,
    ROUND(MIN(f.spo2_pct), 1)  AS min_spo2,
    SUM(CASE WHEN f.spo2_pct < 94 THEN 1 ELSE 0 END) AS low_spo2_readings,
    COUNT(*)                    AS total_readings
FROM fact_patient_vitals f
JOIN dim_patient p ON f.patient_id = p.patient_id
GROUP BY p.patient_name
HAVING avg_spo2 < 96
ORDER BY avg_spo2 ASC;


-- ── Q10 : Hourly reading volume (system load / scheduling insight) ─────────────
SELECT
    t.hour,
    COUNT(*)                    AS total_readings,
    SUM(f.is_critical_flag)     AS critical_readings,
    ROUND(AVG(f.heart_rate_bpm),1) AS avg_hr
FROM fact_patient_vitals f
JOIN dim_time t ON f.time_id = t.time_id
GROUP BY t.hour
ORDER BY t.hour;
