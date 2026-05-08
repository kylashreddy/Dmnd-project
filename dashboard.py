"""
dashboard.py
============
Generates a multi-panel analytics dashboard from the processed healthcare
SQLite database.  Saves the figure as output/healthcare_dashboard.png.

Author : Healthcare Pipeline Project (Siemens-Oriented)
Date   : December 2025
"""

import logging
import os
import sqlite3

import matplotlib
matplotlib.use("Agg")   # headless (no display required)
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import pandas as pd
import numpy as np

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s  [%(levelname)s]  %(message)s")
logger = logging.getLogger(__name__)

# ── Colour palette (Siemens-inspired teal / dark) ─────────────────────────────
TEAL      = "#00A3A3"
TEAL_DARK = "#007070"
RED       = "#E05A5A"
AMBER     = "#E8A838"
GREEN     = "#5ABF8A"
BG        = "#0D1B2A"
PANEL_BG  = "#142433"
TEXT      = "#E8EFF5"
GRID      = "#1F3248"

RISK_COLORS = {"Low": GREEN, "Medium": AMBER, "High": AMBER, "Critical": RED}


def _connect(db_path: str) -> sqlite3.Connection:
    if not os.path.exists(db_path):
        raise FileNotFoundError(f"Database not found: {db_path}")
    return sqlite3.connect(db_path)


def _style_ax(ax, title: str, xlabel: str = "", ylabel: str = "") -> None:
    ax.set_facecolor(PANEL_BG)
    ax.tick_params(colors=TEXT, labelsize=8)
    for spine in ax.spines.values():
        spine.set_edgecolor(GRID)
    ax.xaxis.label.set_color(TEXT)
    ax.yaxis.label.set_color(TEXT)
    ax.set_title(title, color=TEXT, fontsize=10, fontweight="bold", pad=8)
    ax.set_xlabel(xlabel, color=TEXT, fontsize=8)
    ax.set_ylabel(ylabel, color=TEXT, fontsize=8)
    ax.grid(True, color=GRID, linewidth=0.5, alpha=0.7)


def generate_dashboard(db_path: str, output_path: str) -> None:
    conn = _connect(db_path)
    logger.info("Generating dashboard from %s …", db_path)

    # ── Data queries ───────────────────────────────────────────────────────────
    avg_hr_df = pd.read_sql("""
        SELECT p.patient_name, ROUND(AVG(f.heart_rate_bpm),1) AS avg_hr
        FROM fact_patient_vitals f
        JOIN dim_patient p ON f.patient_id = p.patient_id
        GROUP BY p.patient_name ORDER BY avg_hr DESC
    """, conn)

    risk_df = pd.read_sql("""
        SELECT risk_level, COUNT(*) AS count
        FROM fact_patient_vitals
        GROUP BY risk_level
    """, conn)

    spo2_df = pd.read_sql("""
        SELECT p.patient_name,
               ROUND(AVG(f.spo2_pct),1)  AS avg_spo2,
               ROUND(MIN(f.spo2_pct),1)  AS min_spo2
        FROM fact_patient_vitals f
        JOIN dim_patient p ON f.patient_id = p.patient_id
        GROUP BY p.patient_name ORDER BY avg_spo2 ASC
    """, conn)

    hourly_df = pd.read_sql("""
        SELECT t.hour, COUNT(*) AS readings, SUM(f.is_critical_flag) AS critical
        FROM fact_patient_vitals f
        JOIN dim_time t ON f.time_id = t.time_id
        GROUP BY t.hour ORDER BY t.hour
    """, conn)

    ward_df = pd.read_sql("""
        SELECT l.ward,
               SUM(f.is_critical_flag) AS critical,
               COUNT(*) AS total
        FROM fact_patient_vitals f
        JOIN dim_location l ON f.location_id = l.location_id
        GROUP BY l.ward ORDER BY critical DESC
    """, conn)

    bp_df = pd.read_sql("""
        SELECT ROUND(AVG(f.systolic_bp_mmhg),1)  AS systolic,
               ROUND(AVG(f.diastolic_bp_mmhg),1) AS diastolic,
               t.date
        FROM fact_patient_vitals f
        JOIN dim_time t ON f.time_id = t.time_id
        GROUP BY t.date ORDER BY t.date
    """, conn)

    conn.close()

    # ── Figure layout ──────────────────────────────────────────────────────────
    fig = plt.figure(figsize=(18, 11), facecolor=BG)
    fig.suptitle(
        "SIEMENS HEALTHINEERS  ·  Healthcare Data Pipeline Dashboard  ·  Dec 2025",
        color=TEXT, fontsize=14, fontweight="bold", y=0.98
    )

    gs = gridspec.GridSpec(3, 3, figure=fig,
                           hspace=0.52, wspace=0.38,
                           left=0.06, right=0.97,
                           top=0.92, bottom=0.06)

    # ── Panel 1 : Average Heart Rate per Patient ───────────────────────────────
    ax1 = fig.add_subplot(gs[0, :2])
    colors_hr = [TEAL if hr <= 100 else RED for hr in avg_hr_df["avg_hr"]]
    bars = ax1.barh(avg_hr_df["patient_name"], avg_hr_df["avg_hr"],
                    color=colors_hr, edgecolor=BG, linewidth=0.5)
    ax1.axvline(60,  color=GREEN, linestyle="--", linewidth=0.8, alpha=0.7, label="Normal min (60)")
    ax1.axvline(100, color=RED,   linestyle="--", linewidth=0.8, alpha=0.7, label="Normal max (100)")
    ax1.legend(fontsize=7, facecolor=PANEL_BG, labelcolor=TEXT, framealpha=0.8)
    for bar, val in zip(bars, avg_hr_df["avg_hr"]):
        ax1.text(val + 0.5, bar.get_y() + bar.get_height() / 2,
                 f"{val}", va="center", ha="left", fontsize=7, color=TEXT)
    _style_ax(ax1, "Average Heart Rate per Patient (bpm)", "Heart Rate (bpm)", "Patient")

    # ── Panel 2 : Risk Level Distribution ─────────────────────────────────────
    ax2 = fig.add_subplot(gs[0, 2])
    risk_order = ["Low", "Medium", "High", "Critical"]
    risk_df["risk_level"] = pd.Categorical(risk_df["risk_level"], categories=risk_order, ordered=True)
    risk_df = risk_df.sort_values("risk_level")
    wedge_colors = [RISK_COLORS.get(r, TEAL) for r in risk_df["risk_level"]]
    wedges, texts, autotexts = ax2.pie(
        risk_df["count"],
        labels=risk_df["risk_level"],
        autopct="%1.1f%%",
        colors=wedge_colors,
        startangle=140,
        wedgeprops={"edgecolor": BG, "linewidth": 1.5},
        textprops={"color": TEXT, "fontsize": 8},
    )
    for at in autotexts:
        at.set_fontsize(7)
        at.set_color(BG)
    ax2.set_facecolor(PANEL_BG)
    ax2.set_title("Risk Level Distribution", color=TEXT, fontsize=10, fontweight="bold", pad=8)

    # ── Panel 3 : SpO2 per Patient ────────────────────────────────────────────
    ax3 = fig.add_subplot(gs[1, :2])
    x     = np.arange(len(spo2_df))
    width = 0.35
    ax3.bar(x - width/2, spo2_df["avg_spo2"], width, label="Avg SpO2", color=TEAL,  edgecolor=BG)
    ax3.bar(x + width/2, spo2_df["min_spo2"], width, label="Min SpO2", color=AMBER, edgecolor=BG)
    ax3.axhline(94, color=RED, linestyle="--", linewidth=0.8, label="Alert threshold (94%)")
    ax3.set_xticks(x)
    ax3.set_xticklabels(spo2_df["patient_name"], rotation=30, ha="right", fontsize=7)
    ax3.legend(fontsize=7, facecolor=PANEL_BG, labelcolor=TEXT, framealpha=0.8)
    ax3.set_ylim(60, 105)
    _style_ax(ax3, "Blood Oxygen (SpO2) per Patient (%)", "", "SpO2 (%)")

    # ── Panel 4 : Hourly Reading Volume ───────────────────────────────────────
    ax4 = fig.add_subplot(gs[1, 2])
    ax4.fill_between(hourly_df["hour"], hourly_df["readings"],
                     color=TEAL, alpha=0.6, linewidth=0)
    ax4.plot(hourly_df["hour"], hourly_df["readings"], color=TEAL, linewidth=1.5)
    ax4.fill_between(hourly_df["hour"], hourly_df["critical"],
                     color=RED, alpha=0.5, linewidth=0)
    ax4.plot(hourly_df["hour"], hourly_df["critical"], color=RED, linewidth=1.2, label="Critical")
    ax4.set_xticks(range(0, 24, 3))
    ax4.legend(fontsize=7, facecolor=PANEL_BG, labelcolor=TEXT)
    _style_ax(ax4, "Hourly Reading Volume", "Hour of Day", "Readings")

    # ── Panel 5 : Blood Pressure Trend ────────────────────────────────────────
    ax5 = fig.add_subplot(gs[2, :2])
    dates = range(len(bp_df))
    ax5.plot(dates, bp_df["systolic"],  color=RED,  linewidth=2, label="Avg Systolic")
    ax5.plot(dates, bp_df["diastolic"], color=TEAL, linewidth=2, label="Avg Diastolic")
    ax5.fill_between(dates, bp_df["diastolic"], bp_df["systolic"], alpha=0.15, color=TEAL)
    ax5.axhline(130, color=RED,   linestyle="--", linewidth=0.7, alpha=0.6)
    ax5.axhline(80,  color=GREEN, linestyle="--", linewidth=0.7, alpha=0.6)
    tick_step = max(1, len(bp_df) // 6)
    ax5.set_xticks(dates[::tick_step])
    ax5.set_xticklabels(bp_df["date"].iloc[::tick_step], rotation=30, ha="right", fontsize=7)
    ax5.legend(fontsize=7, facecolor=PANEL_BG, labelcolor=TEXT)
    _style_ax(ax5, "Average Blood Pressure Trend (mmHg)", "Date", "Blood Pressure (mmHg)")

    # ── Panel 6 : Critical Alerts by Ward ─────────────────────────────────────
    ax6 = fig.add_subplot(gs[2, 2])
    bar_colors = [RED if c > 40 else AMBER if c > 20 else TEAL for c in ward_df["critical"]]
    ax6.barh(ward_df["ward"], ward_df["critical"], color=bar_colors, edgecolor=BG)
    for i, (crit, total) in enumerate(zip(ward_df["critical"], ward_df["total"])):
        ax6.text(crit + 0.3, i, f"{crit} / {total}", va="center", fontsize=7, color=TEXT)
    _style_ax(ax6, "Critical Alerts by Ward", "Critical Readings", "Ward")

    # ── Save ───────────────────────────────────────────────────────────────────
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig.savefig(output_path, dpi=150, bbox_inches="tight", facecolor=BG)
    logger.info("Dashboard saved → %s", output_path)
    plt.close(fig)


if __name__ == "__main__":
    BASE    = os.path.join(os.path.dirname(__file__), "..")
    db_path = os.path.join(BASE, "output/healthcare.db")
    out_png = os.path.join(BASE, "output/healthcare_dashboard.png")
    generate_dashboard(db_path, out_png)
    print(f"\n✅  Dashboard saved → {out_png}")
