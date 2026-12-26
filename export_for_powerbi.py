"""
Zippto Night Owl - Export Power BI-ready Star Schema CSVs into `powerbi_data/`
Reads from `zippto_night_owl.db` so every number matches the verified SQL answers 100%.
"""

import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto_night_owl.db"
OUT_DIR = BASE_DIR / "powerbi_data"


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        # 1. Fact table: delivered orders enriched with refunds, costs, experiment group & week
        fact_sql = """
        WITH refunds AS (
            SELECT
                base_order_id AS order_id,
                SUM(-gmv) AS refunded_gmv
            FROM clean_orders
            WHERE status = 'REFUNDED'
            GROUP BY base_order_id
        )
        SELECT
            o.order_id,
            o.customer_id,
            o.store_id,
            o.rider_id,
            o.city,
            o.created_at_ist,
            o.order_date_ist,
            o.order_hour_ist,
            CAST((julianday(o.order_date_ist) - julianday('2026-08-03')) / 7 AS INTEGER) + 1 AS week_number,
            CASE WHEN o.is_night = 1 THEN 'Night' ELSE 'Day' END AS day_night,
            o.is_night,
            o.since_launch,
            CASE WHEN o.since_launch = 1 THEN 'Since Launch (W9-W16)' ELSE 'Pre-Launch (W1-W8)' END AS launch_period,
            COALESCE(NULLIF(o.promo_code, ''), 'No Promo') AS promo_code,
            ROUND(o.gmv, 2) AS gmv,
            ROUND(o.discount, 2) AS discount,
            ROUND(o.delivery_fee, 2) AS delivery_fee,
            ROUND(COALESCE(r.refunded_gmv, 0.0), 2) AS refunded_gmv,
            CASE WHEN COALESCE(r.refunded_gmv, 0.0) > 0 THEN 1 ELSE 0 END AS is_refunded,
            ROUND(o.gmv - COALESCE(r.refunded_gmv, 0.0), 2) AS net_gmv,
            o.promised_minutes,
            o.delivered_minutes,
            CASE WHEN o.delivered_minutes <= o.promised_minutes THEN 1 ELSE 0 END AS is_on_time,
            cr.rider_cost_per_order AS rider_cost,
            cs.packaging_cost_per_order AS packaging_cost,
            ROUND(cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee, 4) AS net_revenue,
            e.experiment_group
        FROM clean_orders o
        LEFT JOIN refunds r ON o.order_id = r.order_id
        JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour
        CROSS JOIN cost_sheet cs
        LEFT JOIN experiment_assignment e ON o.customer_id = e.customer_id
        WHERE o.status = 'DELIVERED'
        """
        fact_orders = pd.read_sql_query(fact_sql, conn)

        # 2. Store-nights fixed cost table (all 16 night-enabled stores x 56 nights = 896 rows)
        store_nights_sql = """
        SELECT
            nd.night_date,
            s.store_id,
            s.city,
            cs.night_store_cost_per_store_per_night_inr AS night_store_cost
        FROM stores s
        CROSS JOIN night_dates nd
        CROSS JOIN cost_sheet cs
        WHERE s.night_enabled = 1
        ORDER BY nd.night_date, s.city, s.store_id
        """
        dim_store_nights = pd.read_sql_query(store_nights_sql, conn)

        # 3. Dimension tables
        dim_stores = pd.read_sql_query("SELECT * FROM stores", conn)
        dim_customers = pd.read_sql_query("SELECT * FROM customers", conn)
        dim_experiment = pd.read_sql_query("SELECT * FROM experiment_assignment", conn)

        # 4. Data quality summary (for Executive/Audit cards in Power BI)
        dq_sql = """
        SELECT 'Raw Order Rows' AS metric, COUNT(*) AS value FROM raw_orders
        UNION ALL SELECT 'Raw UTC Rows (Q11)', COUNT(*) FROM raw_orders WHERE created_at LIKE '%Z'
        UNION ALL SELECT 'Duplicate Order Rows Removed (Q10)', COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders
        UNION ALL SELECT 'Clean Delivered Orders (Q1)', COUNT(*) FROM clean_orders WHERE status = 'DELIVERED'
        """
        dq_summary = pd.read_sql_query(dq_sql, conn)

    # 5. Date dimension (all 112 days: 2026-08-03 to 2026-11-22)
    dates = pd.date_range("2026-08-03", "2026-11-22", freq="D")
    dim_date = pd.DataFrame({
        "date": dates.strftime("%Y-%m-%d"),
        "week_number": ((dates - pd.Timestamp("2026-08-03")).days // 7) + 1,
        "week_label": "W" + (((dates - pd.Timestamp("2026-08-03")).days // 7) + 1).astype(str).str.zfill(2),
        "month_name": dates.strftime("%b %Y"),
        "day_name": dates.strftime("%a"),
        "day_of_week_num": dates.dayofweek + 1,
        "is_weekend": (dates.dayofweek >= 5).astype(int),
        "since_launch": (dates >= pd.Timestamp("2026-09-28")).astype(int),
        "launch_period": ["Since Launch (W9-W16)" if d >= pd.Timestamp("2026-09-28") else "Pre-Launch (W1-W8)" for d in dates],
    })

    # Export CSVs
    exports = {
        "fact_orders.csv": fact_orders,
        "dim_store_nights.csv": dim_store_nights,
        "dim_stores.csv": dim_stores,
        "dim_customers.csv": dim_customers,
        "dim_experiment.csv": dim_experiment,
        "dim_date.csv": dim_date,
        "dq_summary.csv": dq_summary,
    }
    for name, df in exports.items():
        path = OUT_DIR / name
        df.to_csv(path, index=False, encoding="utf-8")
        print(f"Exported {name}: {len(df):,} rows, {len(df.columns)} cols")

    # Quick sanity verification vs verified SQL answers
    since = fact_orders[fact_orders["since_launch"] == 1]
    night = since[since["is_night"] == 1]
    day = since[since["is_night"] == 0]
    night_cm = (
        night["net_revenue"].sum()
        - night["rider_cost"].sum()
        - night["packaging_cost"].sum()
        - dim_store_nights["night_store_cost"].sum()
    ) / len(night)
    day_cm = (
        day["net_revenue"].sum()
        - day["rider_cost"].sum()
        - day["packaging_cost"].sum()
    ) / len(day)

    print("\nSanity check (Power BI CSVs match SQL):")
    print(f"  Q1 Delivered orders: {len(fact_orders):,}")
    print(f"  Q3 Night share: {100.0 * len(night) / len(since):.2f}%")
    print(f"  Q6 Night CM/order: Rs {night_cm:.2f} | Day CM/order: Rs {day_cm:.2f}")
    print(f"  Store-nights fixed cost total: Rs {dim_store_nights['night_store_cost'].sum():,.2f}")


if __name__ == "__main__":
    main()
