"""
Zippto Night Owl - Data Cleaning & SQLite Database Builder

Reads raw CSV/JSON files from the current workspace, performs documented
data cleaning, validates integrity, and writes `zippto_night_owl.db` plus
`cleaning_audit.json`.
"""

import json
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto_night_owl.db"
AUDIT_PATH = BASE_DIR / "cleaning_audit.json"

LAUNCH_TS = pd.Timestamp("2026-09-28 00:00:00")

CITY_MAP = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
}


def main() -> None:
    print("Loading raw files...")
    raw_orders = pd.read_csv(BASE_DIR / "orders.csv", dtype=str, keep_default_na=False)
    customers = pd.read_csv(BASE_DIR / "customers.csv", dtype=str, keep_default_na=False)
    stores = pd.read_csv(BASE_DIR / "stores.csv", dtype=str, keep_default_na=False)
    riders = pd.read_csv(BASE_DIR / "riders.csv", dtype=str, keep_default_na=False)
    experiment = pd.read_csv(BASE_DIR / "experiment_assignment.csv", dtype=str, keep_default_na=False)
    cost_rider = pd.read_csv(BASE_DIR / "cost_rider_by_hour.csv")
    with open(BASE_DIR / "cost_sheet.json", "r", encoding="utf-8") as f:
        cost_sheet = json.load(f)

    # Raw audit counts
    n_raw = len(raw_orders)
    is_utc_mask = raw_orders["created_at"].str.endswith("Z")
    assert (is_utc_mask == (raw_orders["source_system"] == "legacy_pos")).all(), (
        "Mismatch between trailing 'Z' timestamp and source_system == 'legacy_pos'"
    )
    n_utc_raw = int(is_utc_mask.sum())
    n_exact_full_dups = int(raw_orders.duplicated(keep="first").sum())
    n_order_id_dups = int(raw_orders.duplicated(subset=["order_id"], keep="first").sum())

    # Convert timestamps to IST (naive YYYY-MM-DD HH:MM:SS)
    orders = raw_orders.copy()
    ts_utc = (
        pd.to_datetime(orders.loc[is_utc_mask, "created_at"], format="%Y-%m-%dT%H:%M:%SZ", utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.tz_localize(None)
    )
    ts_ist = pd.to_datetime(orders.loc[~is_utc_mask, "created_at"], format="%Y-%m-%d %H:%M:%S")
    orders["created_at_ist_dt"] = pd.NaT
    orders.loc[is_utc_mask, "created_at_ist_dt"] = ts_utc
    orders.loc[~is_utc_mask, "created_at_ist_dt"] = ts_ist
    assert orders["created_at_ist_dt"].notna().all(), "Null timestamps after IST conversion"

    # Standardize city spellings
    orders["city_raw"] = orders["city"]
    orders["city"] = orders["city"].str.strip().str.lower().map(CITY_MAP)
    assert orders["city"].notna().all(), "Unmapped city spelling encountered"
    n_city_standardized = int((orders["city_raw"] != orders["city"]).sum())

    # Validate city matches store master
    store_city_map = dict(zip(stores["store_id"], stores["city"]))
    assert (orders["store_id"].map(store_city_map) == orders["city"]).all(), (
        "Cleaned city does not match stores.csv"
    )

    # Verify duplicate order_ids match across all cleaned fields before deduplicating
    orders["created_at_ist"] = orders["created_at_ist_dt"].dt.strftime("%Y-%m-%d %H:%M:%S")
    dup_groups = orders[orders.duplicated(subset=["order_id"], keep=False)]
    compare_cols = [
        "customer_id", "store_id", "rider_id", "city", "created_at_ist",
        "status", "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes", "is_test",
    ]
    n_unique_mismatch = int(
        (dup_groups.groupby("order_id")[compare_cols].nunique() > 1).any().any()
    )
    assert n_unique_mismatch == 0, "Duplicate order_id rows differ after standardization!"

    # Duplicate breakdown by status & is_test
    dup_mask = orders.duplicated(subset=["order_id"], keep="first")
    dup_by_status = orders.loc[dup_mask, "status"].value_counts().to_dict()
    dup_test_rows = int((dup_mask & (orders["is_test"] == "True")).sum())

    # Deduplicate on order_id (preserving canonical record)
    deduped = orders.drop_duplicates(subset=["order_id"], keep="first").copy()
    n_after_dedup = len(deduped)

    # Remove test orders
    n_test_removed_after_dedup = int((deduped["is_test"] == "True").sum())
    n_test_raw = int((raw_orders["is_test"] == "True").sum())
    clean = deduped[deduped["is_test"] == "False"].copy()
    n_after_test_removal = len(clean)

    # Numeric conversions
    clean["gmv"] = clean["gmv"].astype(float)
    clean["discount"] = clean["discount"].astype(float)
    clean["delivery_fee"] = clean["delivery_fee"].astype(float)
    clean["promised_minutes"] = clean["promised_minutes"].astype(int)
    clean["delivered_minutes"] = pd.to_numeric(clean["delivered_minutes"], errors="coerce")
    clean["order_date_ist"] = clean["created_at_ist_dt"].dt.strftime("%Y-%m-%d")
    clean["order_hour_ist"] = clean["created_at_ist_dt"].dt.hour.astype(int)
    clean["is_night"] = (clean["order_hour_ist"] < 4).astype(int)
    clean["since_launch"] = (clean["created_at_ist_dt"] >= LAUNCH_TS).astype(int)
    clean["base_order_id"] = clean["order_id"].str.replace(r"-R$", "", regex=True)

    # Keep tidy column order
    clean_cols = [
        "order_id", "base_order_id", "customer_id", "store_id", "rider_id",
        "city", "created_at_ist", "order_date_ist", "order_hour_ist",
        "is_night", "since_launch", "source_system", "status",
        "gmv", "discount", "delivery_fee", "promo_code",
        "promised_minutes", "delivered_minutes",
    ]
    clean = clean[clean_cols].copy()

    # Check status counts
    status_counts = clean["status"].value_counts().to_dict()
    assert status_counts["DELIVERED"] == 316981, f"Unexpected delivered count: {status_counts}"

    # Verify every refund maps to a delivered order
    deliv_ids = set(clean.loc[clean["status"] == "DELIVERED", "order_id"])
    refund_rows = clean[clean["status"] == "REFUNDED"].copy()
    assert refund_rows["base_order_id"].isin(deliv_ids).all(), "Orphan refund rows found!"
    assert refund_rows["base_order_id"].is_unique, "Multiple refunds per order_id found!"

    # Build store-nights dimension (all calendar dates from launch through max delivered date)
    deliv_since = clean[(clean["status"] == "DELIVERED") & (clean["since_launch"] == 1)]
    max_date = deliv_since["order_date_ist"].max()
    all_night_dates = pd.DataFrame({
        "night_date": pd.date_range("2026-09-28", max_date, freq="D").strftime("%Y-%m-%d")
    })

    # Convert stores.night_enabled to int (0/1) for clean SQLite filtering
    stores_db = stores.copy()
    stores_db["night_enabled"] = (stores_db["night_enabled"] == "True").astype(int)

    # Cost sheet single-row table
    cost_sheet_df = pd.DataFrame([{
        "gross_margin_on_goods": float(cost_sheet["gross_margin_on_goods"]),
        "packaging_cost_per_order": float(cost_sheet["packaging_cost_per_order"]),
        "night_store_cost_per_store_per_night_inr": float(
            cost_sheet["night_store_cost_per_store_per_night_inr"]
        ),
        "notes": str(cost_sheet["notes"]),
    }])

    # Clean up existing DB file for reproducible rebuild
    if DB_PATH.exists():
        DB_PATH.unlink()

    print(f"Writing SQLite database to {DB_PATH}...")
    with sqlite3.connect(DB_PATH) as conn:
        raw_orders.to_sql("raw_orders", conn, index=False, if_exists="replace")
        clean.to_sql("clean_orders", conn, index=False, if_exists="replace")
        customers.to_sql("customers", conn, index=False, if_exists="replace")
        stores_db.to_sql("stores", conn, index=False, if_exists="replace")
        riders.to_sql("riders", conn, index=False, if_exists="replace")
        experiment.to_sql("experiment_assignment", conn, index=False, if_exists="replace")
        cost_rider.to_sql("cost_rider_by_hour", conn, index=False, if_exists="replace")
        cost_sheet_df.to_sql("cost_sheet", conn, index=False, if_exists="replace")
        all_night_dates.to_sql("night_dates", conn, index=False, if_exists="replace")

        # Helpful indexes for snappy analytical queries
        conn.execute("CREATE INDEX idx_clean_status ON clean_orders(status)")
        conn.execute("CREATE INDEX idx_clean_base_oid ON clean_orders(base_order_id)")
        conn.execute("CREATE INDEX idx_clean_order_id ON clean_orders(order_id)")
        conn.execute("CREATE INDEX idx_clean_cust ON clean_orders(customer_id)")
        conn.execute("CREATE INDEX idx_clean_store_date ON clean_orders(store_id, order_date_ist)")
        conn.execute("CREATE INDEX idx_exp_cust ON experiment_assignment(customer_id)")
        conn.execute("CREATE INDEX idx_raw_oid ON raw_orders(order_id)")

    # Write cleaning audit JSON
    audit = {
        "raw_rows": n_raw,
        "raw_utc_rows": n_utc_raw,
        "raw_ist_rows": n_raw - n_utc_raw,
        "exact_full_row_duplicates": n_exact_full_dups,
        "duplicate_order_id_rows_removed": n_order_id_dups,
        "duplicate_rows_by_status": {k: int(v) for k, v in dup_by_status.items()},
        "duplicate_test_rows": dup_test_rows,
        "duplicate_non_test_rows": n_order_id_dups - dup_test_rows,
        "city_spellings_standardized_raw_rows": n_city_standardized,
        "rows_after_deduplication": n_after_dedup,
        "test_rows_raw": n_test_raw,
        "test_rows_removed_after_dedup": n_test_removed_after_dedup,
        "clean_rows_all_statuses": n_after_test_removal,
        "clean_status_counts": {k: int(v) for k, v in status_counts.items()},
        "date_range_delivered_ist": {
            "min": clean.loc[clean["status"] == "DELIVERED", "created_at_ist"].min(),
            "max": clean.loc[clean["status"] == "DELIVERED", "created_at_ist"].max(),
            "total_days": int(clean.loc[clean["status"] == "DELIVERED", "order_date_ist"].nunique()),
            "launch_ts_ist": "2026-09-28 00:00:00",
            "nights_since_launch": len(all_night_dates),
            "night_enabled_stores": int((stores_db["night_enabled"] == 1).sum()),
            "total_store_nights_since_launch": int(
                (stores_db["night_enabled"] == 1).sum() * len(all_night_dates)
            ),
        },
    }
    with open(AUDIT_PATH, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)

    print("Done! Cleaning audit summary:")
    print(json.dumps(audit, indent=2))


if __name__ == "__main__":
    main()
