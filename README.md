# 🦉 Zippto Night Owl — Late-Night Unit Economics & Experiment Analysis

**India AI Open · Round 2 · Data Analyst (Gen AI) Build**

> **Executive Verdict:** Do **not** shut down Night Owl — **fix its economics.** Under the current 16-store footprint, late-night (`00:00–04:00 IST`) orders lose **-₹21.52/order (-₹6.32 lakh over 8 weeks)** while daytime orders earn **+₹97.17/order**. Sunset the blanket ₹0 delivery fee (whose +14.85% lift faded to **0.0% by Week 16** while destroying **-31.0% variable CM/user**) and consolidate night dark stores from **4 → 2 per city (16 → 8)** to swing Night Owl to **+₹13.59/order (+₹3.99 lakh / 8 weeks)**.

---

## 🔗 Key Submission Links

| Deliverable | Link |
|---|---|
| **Live Interactive Dashboard (Power BI — No Login)** | [Open Zippto Night Owl Dashboard](https://app.powerbi.com/view?r=eyJrIjoiY2U2NDdlYzgtNjI5ZC00NWJkLWI4NjAtZWI1NTljYjFjNWVmIiwidCI6ImUxNGU3M2ViLTUyNTEtNDM4OC04ZDY3LThmOWYyZTJkNWE0NiIsImMiOjEwfQ%3D%3D) |
| **Full Report + 1-Page CFO Memo (PDF)** | [Zippto_Night_Owl_Report.pdf](./Zippto_Night_Owl_Report.pdf) |
| **12 Business Questions + Exact SQL** | [answers.md](./answers.md) · [answers.csv](./answers.csv) · [queries.sql](./queries.sql) |
| **Original Dataset (v1.1)** | [Download from CloudFront](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) |

---

## 📊 Headline Snapshot (W9–W16 Since Launch: 28 Sep – 22 Nov 2026)

| Metric | Night (`00:00–04:00 IST`) | Day (`06:00–23:59 IST`) |
|---|---:|---:|
| **Orders (share)** | `29,343` (`16.89%`) | `144,383` (`83.11%`) |
| **AOV (GMV)** | `₹475.08` | `₹575.30` |
| **On-Time % (`≤ promised_minutes`)** | **`80.31%`** | `66.58%` |
| **Refund Rate (% of GMV)** | `2.72%` | `1.81%` |
| **Contribution Margin / Order** | **`-₹21.52`** | **`+₹97.17`** |
| **Total 8-Week CM** | **`-₹6.32 lakh`** | `+₹140.29 lakh` |
| **Night Repeat Rate (≥2 orders)** | **`85.72%`** (`7,687 / 8,968`) | — |

---

## ✅ The 12 Business Questions (Summary)

Full SQL queries and breakdown tables are in [answers.md](./answers.md) and [queries.sql](./queries.sql).

| # | Question | Verified Answer |
|---|---|---|
| **Q1** | Delivered orders after cleaning (all 16 weeks) | **316,981** |
| **Q2** | Net GMV (GMV − refunds) by city since launch, ranked | **#1 Bengaluru:** ₹32,123,771.74 · **#2 Mumbai:** ₹29,164,027.49 · **#3 Gurugram:** ₹17,017,372.66 · **#4 Hyderabad:** ₹16,815,852.52 |
| **Q3** | Night share of orders since launch (%) | **16.89%** (`29,343 / 173,726`) |
| **Q4** | Average order value (GMV) since launch | **Night:** ₹475.08 · **Day:** ₹575.30 |
| **Q5** | On-time % since launch | **Night:** 80.31% · **Day:** 66.58% |
| **Q6** | Contribution margin per order since launch | **Night:** -₹21.52/order · **Day:** ₹97.17/order |
| **Q7** | City with most negative CM per night order | **Hyderabad** (-₹52.14/order across 5,061 night orders) |
| **Q8** | Night repeat rate (≥2 night orders since launch) | **85.72%** (`7,687 / 8,968`) |
| **Q9** | Refund rate (refunded GMV as % of GMV) since launch | **Night:** 2.72% · **Day:** 1.81% |
| **Q10** | Duplicate order rows removed | **3,702** (2,569 masked across UTC/IST & city spellings!) |
| **Q11** | Raw rows with timestamps stamped in UTC | **102,224** (`source_system = 'legacy_pos'`) |
| **Q12** | Experiment: night orders / assigned user & % lift | **`free_delivery`:** 0.7467 · **`control`:** 0.6501 · **Lift: +14.8550%** (`p = 1.64e-10`) |

---

## 🔍 Key Analytical Highlights

1. **M1 — Data Quality (`clean_and_build_db.py`)**:
   - Converted **102,224** UTC (`legacy_pos`) timestamps to IST — preventing **15,602** Day↔Night misclassifications and **171** launch-boundary shifts.
   - Standardized **102,359** messy city spellings (`BLR`, `Bangalore`, `Bombay`, `Gurgaon`, `Hyd`, trailing spaces) → 4 canonical cities matching `stores.csv` 100%.
   - Deduplicated **3,702** duplicate `order_id` rows (naive full-row dedup catches only `1,133`), removed **900** post-dedup test orders (`is_test = True`), and linked **10,005** negative refund rows 1:1 by `base_order_id` (avoiding **2,849** timestamp-boundary misattributions).

2. **M2 — Unit Economics (`full_analysis_and_charts.py`)**:
   - Night orders earn **+₹48.71** variable CM before fixed store cost, but **₹70.23/order** of fixed dark-store overhead (`16 × 56 × ₹2,300 = ₹20.61L`) drives the loss.
   - Consolidating **4 → 2 night hubs per city** flips Night Owl from **`-₹21.52` → `+₹13.59/order`** (`+₹3.99L` / 8 weeks).

   ![Unit Economics Build-up](./charts/03_cm_buildup_night_vs_day.png)

3. **M4 — Free-Delivery Experiment & Novelty Decay**:
   - SRM passes overall (`χ² = 0.915, p = 0.339`) and within every city; pre-launch W1–W8 baselines are balanced.
   - Conversion lift is **not significant** (`+1.67%, p = 0.377`); volume lift came from repeat frequency among existing night users (`+12.97%, p = 2.17e-29`).
   - **Strong novelty effect:** weekly lift fell **-4.26%/week** (`p = 0.0022`), collapsing from **+31.9% (W9–W10)** to **+3.7% (W15–W16; 0.0% in W16)** — while cutting variable CM/assigned user by **`-30.96%` (`₹27.82 vs ₹40.30, p = 5.5e-48`)**.

   ![Novelty Effect Check](./charts/04_experiment_novelty_check.png)

4. **Bonus — Daytime Halo & 4-Week Demand Forecast**:
   - **Daytime halo test:** Causal randomized check (`free_delivery` vs `control` daytime orders) shows **no significant spillover** (`+0.95%, p = 0.275`; DiD `+0.039 orders/user, p = 0.125`).
   - **W17–W20 forecast:** **`13,433` night orders** (`3,436 → 3,384 → 3,332 → 3,281`). Status quo projects **`-₹3.76L` loss** vs. **`+₹1.39L` profit** with 8 consolidated hubs.

   ![Forecast and Daytime Halo](./charts/06_forecast_and_halo.png)

---

## 🗂️ Repository Structure

```text
├── Zippto_Night_Owl_Report.pdf   # Full executive report + standalone 1-page CFO Memo (M1–M7 + Bonus)
├── report.html                   # HTML source rendered into the PDF report
├── answers.md / answers.csv      # All 12 business questions with exact SQL queries & audit trail
├── queries.sql                   # Standalone, commented SQLite queries (Q1–Q12)
├── clean_and_build_db.py         # Data cleaning pipeline -> zippto_night_owl.db + cleaning_audit.json
├── run_answers.py                # Executes SQL, cross-checks in pandas, emits answers.md/.csv
├── full_analysis_and_charts.py   # M1–M4 & Bonus statistical analyses + 6 Matplotlib PNG charts
├── export_for_powerbi.py         # Exports star-schema CSVs powering the live Power BI dashboard
├── build_report_pdf.py           # Generates report.html & Zippto_Night_Owl_Report.pdf
├── cleaning_audit.json           # Machine-readable cleaning reconciliation counts
├── analysis_results.json         # Machine-readable M1–M4 & Bonus stats
├── charts/                       # 6 high-resolution analytical charts
├── cost_sheet.json               # Cost assumptions
├── cost_rider_by_hour.csv        # Hourly rider cost table
├── stores.csv / riders.csv       # Small dimension tables
└── questions.md                  # Official 12 business questions brief
```

*(Large raw files `orders.csv`, `customers.csv`, `experiment_assignment.csv`, generated `zippto_night_owl.db` [118.6 MB], and `powerbi_data/` are excluded via `.gitignore`.)*

---

## ▶️ How to Reproduce Locally

1. Download & unzip the [official dataset v1.1](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip) into the repository root.
2. Ensure Python 3.10+ is installed with `pandas`, `numpy`, `scipy`, and `matplotlib`.
3. Run the pipeline:

```bash
python clean_and_build_db.py       # Cleans raw data & builds zippto_night_owl.db
python run_answers.py              # Runs Q1–Q12 SQL, verifies in pandas, writes answers.md/.csv
python full_analysis_and_charts.py # Computes M1–M4 & Bonus metrics + charts/*.png
python export_for_powerbi.py       # Exports star-schema CSVs to powerbi_data/
python build_report_pdf.py         # Builds report.html & Zippto_Night_Owl_Report.pdf
```
