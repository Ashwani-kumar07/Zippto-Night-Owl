# Zippto Night Owl — Final Submission: Answers to All 12 Business Questions

India AI Open, Round 2 — Data Analyst (Build) | Dataset v1.1  
Database: `zippto_night_owl.db` (SQLite) | Cleaning pipeline: `clean_and_build_db.py` | SQL file: `queries.sql` | Verification: `run_answers.py`

## Definitions & Scope

- **Night**: orders placed between `00:00:00` and `03:59:59` IST (`order_hour_ist IN (0, 1, 2, 3)`). Everything else (`06:00–23:59` IST; no orders exist at `04:00–05:59` IST) is **Day**.
- **Since launch**: orders placed on or after **28 September 2026, 00:00:00 IST** (Week 9 through Week 16 = 56 days/nights, `2026-09-28` to `2026-11-22`).
- **Cleaned data**: `status = 'DELIVERED'` only, deduplicated on `order_id`, test orders (`is_test = True`, `customer_id = 'C_TEST_QA'`, `gmv = ₹1.00`) removed, city spellings standardized to `{Bengaluru, Gurugram, Hyderabad, Mumbai}`, timestamps converted from UTC (`legacy_pos`) to IST (`Asia/Kolkata`, UTC+05:30).
- **Refunds**: separate negative rows (`status = 'REFUNDED'`, `order_id` ending in `-R`) linked 1:1 back to the original delivered order via `base_order_id = order_id`.
- **On-time**: `delivered_minutes <= promised_minutes`.
- **Contribution margin**: per `cost_sheet.json` — `0.22 * (GMV - discount) + delivery_fee - rider_cost_per_order - packaging_cost_per_order (₹7) - night_store_cost (₹2,300/store-night across 16 night-enabled stores × 56 nights = 896 store-nights = ₹2,060,800)`.

---

## Summary Answer Table (with Queries)

| # | Business Question | Answer | SQL Query |
|---|---|---|---|
| **Q1** | How many delivered orders are there after cleaning (all 16 weeks)? | **316,981** | `SELECT COUNT(*) AS delivered_orders FROM clean_orders WHERE status = 'DELIVERED';` |
| **Q2** | What is the net GMV (GMV minus refunds) by city since launch? Rank the cities. | **#1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52** | `WITH refunds AS ( SELECT base_order_id AS order_id, SUM(gmv) AS refund_gmv_neg FROM clean_orders WHERE status = 'REFUNDED' GROUP BY base_order_id ), city_gmv AS ( SELECT o.city, COUNT(*) AS delivered_orders, ROUND(SUM(o.gmv), 2) AS gross_gmv, ROUND(SUM(COALESCE(-r.refund_gmv_neg, 0.0)), 2) AS refunded_gmv, ROUND(SUM(o.gmv + COALESCE(r.refund_gmv_neg, 0.0)), 2) AS net_gmv FROM clean_orders o LEFT JOIN refunds r ON o.order_id = r.order_id WHERE o.status = 'DELIVERED' AND o.since_launch = 1 GROUP BY o.city ) SELECT RANK() OVER (ORDER BY net_gmv DESC) AS city_rank, city, delivered_orders, gross_gmv, refunded_gmv, net_gmv FROM city_gmv ORDER BY city_rank;` |
| **Q3** | What share of orders since launch are night orders (%)? | **16.89% (29,343 / 173,726)** | `SELECT SUM(is_night) AS night_orders, SUM(CASE WHEN is_night = 0 THEN 1 ELSE 0 END) AS day_orders, COUNT(*) AS total_orders, ROUND(100.0 * SUM(is_night) / COUNT(*), 4) AS night_share_pct FROM clean_orders WHERE status = 'DELIVERED' AND since_launch = 1;` |
| **Q4** | What is the average order value (GMV) of night orders and of day orders since launch? | **Night: ₹475.08; Day: ₹575.30** | `SELECT CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period, COUNT(*) AS orders, ROUND(SUM(gmv), 2) AS total_gmv, ROUND(AVG(gmv), 2) AS avg_order_value_gmv FROM clean_orders WHERE status = 'DELIVERED' AND since_launch = 1 GROUP BY is_night ORDER BY is_night DESC;` |
| **Q5** | What is the on-time % (delivered within the promised minutes) for night and for day orders since launch? | **Night: 80.31%; Day: 66.58%** | `SELECT CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period, COUNT(*) AS orders, SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders, ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 4) AS on_time_pct FROM clean_orders WHERE status = 'DELIVERED' AND since_launch = 1 GROUP BY is_night ORDER BY is_night DESC;` |
| **Q6** | What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)? | **Night: -₹21.52/order; Day: ₹97.17/order** | `WITH order_cm AS ( SELECT o.is_night, COUNT(*) AS orders, SUM(cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue, SUM(cr.rider_cost_per_order) AS rider_cost, SUM(cs.packaging_cost_per_order) AS packaging_cost FROM clean_orders o JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour CROSS JOIN cost_sheet cs WHERE o.status = 'DELIVERED' AND o.since_launch = 1 GROUP BY o.is_night ), store_night_cost AS ( SELECT COUNT(*) AS total_store_nights, COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS night_store_cost FROM stores s CROSS JOIN night_dates nd CROSS JOIN cost_sheet cs WHERE s.night_enabled = 1 ) SELECT CASE WHEN oc.is_night = 1 THEN 'Night' ELSE 'Day' END AS period, oc.orders, ROUND(oc.net_revenue / oc.orders, 2) AS net_rev_per_order, ROUND(oc.rider_cost / oc.orders, 2) AS rider_cost_per_order, ROUND(oc.packaging_cost / oc.orders, 2) AS packaging_cost_per_order, ROUND((CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END) / oc.orders, 2) AS night_store_cost_per_order, ROUND( (oc.net_revenue - oc.rider_cost - oc.packaging_cost - CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END) / oc.orders, 2 ) AS contribution_margin_per_order, ROUND( oc.net_revenue - oc.rider_cost - oc.packaging_cost - CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END, 2 ) AS total_contribution_margin FROM order_cm oc CROSS JOIN store_night_cost snc ORDER BY oc.is_night DESC;` |
| **Q7** | Which city has the most negative contribution margin per night order? | **Hyderabad (-₹52.14/order across 5,061 night orders)** | `WITH city_orders AS ( SELECT o.city, COUNT(*) AS night_orders, SUM(cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue, SUM(cr.rider_cost_per_order) AS rider_cost, SUM(cs.packaging_cost_per_order) AS packaging_cost FROM clean_orders o JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour CROSS JOIN cost_sheet cs WHERE o.status = 'DELIVERED' AND o.since_launch = 1 AND o.is_night = 1 GROUP BY o.city ), city_store_nights AS ( SELECT s.city, COUNT(*) AS store_nights, COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS night_store_cost FROM stores s CROSS JOIN night_dates nd CROSS JOIN cost_sheet cs WHERE s.night_enabled = 1 GROUP BY s.city ) SELECT co.city, co.night_orders, csn.store_nights, ROUND(co.net_revenue / co.night_orders, 2) AS net_rev_per_order, ROUND(co.rider_cost / co.night_orders, 2) AS rider_cost_per_order, ROUND(co.packaging_cost / co.night_orders, 2) AS packaging_cost_per_order, ROUND(csn.night_store_cost / co.night_orders, 2) AS night_store_cost_per_order, ROUND((co.net_revenue - co.rider_cost - co.packaging_cost - csn.night_store_cost) / co.night_orders, 2) AS cm_per_night_order, ROUND(co.net_revenue - co.rider_cost - co.packaging_cost - csn.night_store_cost, 2) AS total_night_cm FROM city_orders co JOIN city_store_nights csn ON co.city = csn.city ORDER BY cm_per_night_order ASC;` |
| **Q8** | What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more? | **85.72% (7,687 / 8,968)** | `WITH cust_night AS ( SELECT customer_id, COUNT(*) AS night_order_count FROM clean_orders WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1 GROUP BY customer_id ) SELECT COUNT(*) AS night_customers, SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers, ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct FROM cust_night;` |
| **Q9** | What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch? | **Night: 2.72%; Day: 1.81%** | `WITH refunds AS ( SELECT base_order_id AS order_id, SUM(-gmv) AS refunded_gmv FROM clean_orders WHERE status = 'REFUNDED' GROUP BY base_order_id ) SELECT CASE WHEN o.is_night = 1 THEN 'Night' ELSE 'Day' END AS period, COUNT(*) AS orders, SUM(CASE WHEN COALESCE(r.refunded_gmv, 0) > 0 THEN 1 ELSE 0 END) AS refunded_orders, ROUND(SUM(o.gmv), 2) AS gross_gmv, ROUND(SUM(COALESCE(r.refunded_gmv, 0.0)), 2) AS refunded_gmv, ROUND(100.0 * SUM(COALESCE(r.refunded_gmv, 0.0)) / SUM(o.gmv), 4) AS refund_rate_gmv_pct FROM clean_orders o LEFT JOIN refunds r ON o.order_id = r.order_id WHERE o.status = 'DELIVERED' AND o.since_launch = 1 GROUP BY o.is_night ORDER BY o.is_night DESC;` |
| **Q10** | How many duplicate order rows did you remove? | **3,702** | `SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed FROM raw_orders;` |
| **Q11** | How many raw rows have timestamps stamped in UTC? | **102,224** | `SELECT COUNT(*) AS raw_utc_rows FROM raw_orders WHERE created_at LIKE '%Z';` |
| **Q12** | Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift? | **free_delivery: 0.7467 (15,754 / 21,098); control: 0.6501 (13,589 / 20,902); Lift: +14.8550%** | `WITH night_orders_by_user AS ( SELECT customer_id, COUNT(*) AS night_orders FROM clean_orders WHERE status = 'DELIVERED' AND since_launch = 1 AND is_night = 1 GROUP BY customer_id ), group_stats AS ( SELECT e.experiment_group, COUNT(*) AS assigned_users, SUM(COALESCE(n.night_orders, 0)) AS total_night_orders, 1.0 * SUM(COALESCE(n.night_orders, 0)) / COUNT(*) AS night_orders_per_user FROM experiment_assignment e LEFT JOIN night_orders_by_user n ON e.customer_id = n.customer_id GROUP BY e.experiment_group ) SELECT experiment_group, assigned_users, total_night_orders, ROUND(night_orders_per_user, 6) AS night_orders_per_user, ROUND( 100.0 * ( (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'free_delivery') - (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'control') ) / (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'control'), 4 ) AS pct_lift_free_delivery_vs_control FROM group_stats ORDER BY experiment_group DESC;` |

---

## Data Cleaning & Audit Trail

| Audit Metric | Count | Notes |
|---|---:|---|
| Raw rows in `orders.csv` | 340,249 | 16 weeks (`2026-08-03` to `2026-11-22` IST for orders) |
| Raw rows stamped in UTC (`source_system = 'legacy_pos'`) | 102,224 | Converted `+05:30` to IST (`YYYY-MM-DD HH:MM:SS`) |
| Raw rows already in IST (`source_system = 'app'`) | 238,025 | No shift needed |
| City spelling variants standardized | 102,359 | E.g. `Bangalore`/`BLR`/`bengaluru `, `Bombay`/`mumbai`, `Gurgaon`/`gurugram`, `Hyd`/`hyderabad ` |
| Exact full-row duplicates (naive check) | 1,133 | Misses 2,569 duplicates that differed in city spelling / UTC vs IST format |
| **Duplicate `order_id` rows removed** | **3,702** | 3,477 DELIVERED, 123 REFUNDED, 102 CANCELLED (3,685 non-test, 17 test). Zero field differences after standardization. |
| Test orders removed (after dedup) | 900 | 917 raw rows (`is_test = True`, `customer_id = 'C_TEST_QA'`, `order_id` prefix `T`, `gmv = ₹1`) |
| Clean rows (all statuses) | 335,647 | 316,981 DELIVERED, 10,005 REFUNDED, 8,661 CANCELLED |
| Night-enabled store-nights since launch | 896 | 16 night-enabled stores × 56 nights (0 zero-order store-nights observed; query still cross-joins all store-nights) |

### Key Data Traps Handled
- **Duplicate masking across systems**: 2,569 of the 3,702 duplicate `order_id` rows looked different in raw CSV because one copy came from `legacy_pos` (UTC) and/or had a different city spelling. Standardizing timestamps & cities first confirmed 100% agreement across all 3,702 pairs.
- **Refund timestamp vs. order timestamp**: Linking refunds by `order_id` instead of filtering refund timestamps prevented misattributing **33** pre-launch orders refunded after launch, **1,459** day orders refunded at night, and **1,357** night orders refunded during the day.

---

## Detailed Breakdown & Exact SQL per Question

### Q1. How many delivered orders are there after cleaning (all 16 weeks)?

**Answer:** 316,981

| delivered_orders |
| --- |
| 316981 |

```sql
SELECT
    COUNT(*) AS delivered_orders
FROM clean_orders
WHERE status = 'DELIVERED';
```

### Q2. What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.

**Answer:** #1 Bengaluru: ₹32,123,771.74; #2 Mumbai: ₹29,164,027.49; #3 Gurugram: ₹17,017,372.66; #4 Hyderabad: ₹16,815,852.52

| city_rank | city | delivered_orders | gross_gmv | refunded_gmv | net_gmv |
| --- | --- | --- | --- | --- | --- |
| 1 | Bengaluru | 58749 | 32,768,928.70 | 645,156.96 | 32,123,771.74 |
| 2 | Mumbai | 53326 | 29,750,190.00 | 586,162.51 | 29,164,027.49 |
| 3 | Gurugram | 31009 | 17,351,666.92 | 334,294.26 | 17,017,372.66 |
| 4 | Hyderabad | 30642 | 17,133,019.82 | 317,167.30 | 16,815,852.52 |

```sql
WITH refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(gmv) AS refund_gmv_neg
    FROM clean_orders
    WHERE status = 'REFUNDED'
    GROUP BY base_order_id
),
city_gmv AS (
    SELECT
        o.city,
        COUNT(*) AS delivered_orders,
        ROUND(SUM(o.gmv), 2) AS gross_gmv,
        ROUND(SUM(COALESCE(-r.refund_gmv_neg, 0.0)), 2) AS refunded_gmv,
        ROUND(SUM(o.gmv + COALESCE(r.refund_gmv_neg, 0.0)), 2) AS net_gmv
    FROM clean_orders o
    LEFT JOIN refunds r ON o.order_id = r.order_id
    WHERE o.status = 'DELIVERED'
      AND o.since_launch = 1
    GROUP BY o.city
)
SELECT
    RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    delivered_orders,
    gross_gmv,
    refunded_gmv,
    net_gmv
FROM city_gmv
ORDER BY city_rank;
```

### Q3. What share of orders since launch are night orders (%)?

**Answer:** 16.89% (29,343 / 173,726)

| night_orders | day_orders | total_orders | night_share_pct |
| --- | --- | --- | --- |
| 29,343.00 | 144,383.00 | 173,726.00 | 16.89 |

```sql
SELECT
    SUM(is_night) AS night_orders,
    SUM(CASE WHEN is_night = 0 THEN 1 ELSE 0 END) AS day_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(is_night) / COUNT(*), 4) AS night_share_pct
FROM clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = 1;
```

### Q4. What is the average order value (GMV) of night orders and of day orders since launch?

**Answer:** Night: ₹475.08; Day: ₹575.30

| period | orders | total_gmv | avg_order_value_gmv |
| --- | --- | --- | --- |
| Night | 29343 | 13,940,154.26 | 475.08 |
| Day | 144383 | 83,063,651.18 | 575.30 |

```sql
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(SUM(gmv), 2) AS total_gmv,
    ROUND(AVG(gmv), 2) AS avg_order_value_gmv
FROM clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q5. What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?

**Answer:** Night: 80.31%; Day: 66.58%

| period | orders | on_time_orders | on_time_pct |
| --- | --- | --- | --- |
| Night | 29343 | 23566 | 80.31 |
| Day | 144383 | 96136 | 66.58 |

```sql
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 4) AS on_time_pct
FROM clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;
```

### Q6. What is the contribution margin per order for night and for day orders since launch (net revenue after discounts, minus rider cost, packaging and night store cost, including store-nights with no orders)?

**Answer:** Night: -₹21.52/order; Day: ₹97.17/order

| period | orders | net_rev_per_order | rider_cost_per_order | packaging_cost_per_order | night_store_cost_per_order | contribution_margin_per_order | total_contribution_margin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Night | 29343 | 113.71 | 58.00 | 7.0000 | 70.23 | -21.52 | -631,513.43 |
| Day | 144383 | 138.99 | 34.81 | 7.0000 | 0.0000 | 97.17 | 14,030,313.76 |

```sql
WITH order_cm AS (
    SELECT
        o.is_night,
        COUNT(*) AS orders,
        SUM(cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(cr.rider_cost_per_order) AS rider_cost,
        SUM(cs.packaging_cost_per_order) AS packaging_cost
    FROM clean_orders o
    JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour
    CROSS JOIN cost_sheet cs
    WHERE o.status = 'DELIVERED'
      AND o.since_launch = 1
    GROUP BY o.is_night
),
store_night_cost AS (
    SELECT
        COUNT(*) AS total_store_nights,
        COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS night_store_cost
    FROM stores s
    CROSS JOIN night_dates nd
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
)
SELECT
    CASE WHEN oc.is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    oc.orders,
    ROUND(oc.net_revenue / oc.orders, 2) AS net_rev_per_order,
    ROUND(oc.rider_cost / oc.orders, 2) AS rider_cost_per_order,
    ROUND(oc.packaging_cost / oc.orders, 2) AS packaging_cost_per_order,
    ROUND((CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END) / oc.orders, 2) AS night_store_cost_per_order,
    ROUND(
        (oc.net_revenue - oc.rider_cost - oc.packaging_cost
         - CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END) / oc.orders,
        2
    ) AS contribution_margin_per_order,
    ROUND(
        oc.net_revenue - oc.rider_cost - oc.packaging_cost
        - CASE WHEN oc.is_night = 1 THEN snc.night_store_cost ELSE 0.0 END,
        2
    ) AS total_contribution_margin
FROM order_cm oc
CROSS JOIN store_night_cost snc
ORDER BY oc.is_night DESC;
```

### Q7. Which city has the most negative contribution margin per night order?

**Answer:** Hyderabad (-₹52.14/order across 5,061 night orders)

| city | night_orders | store_nights | net_rev_per_order | rider_cost_per_order | packaging_cost_per_order | night_store_cost_per_order | cm_per_night_order | total_night_cm |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hyderabad | 5061 | 224 | 114.65 | 58.00 | 7.0000 | 101.80 | -52.14 | -263,896.17 |
| Gurugram | 5239 | 224 | 112.68 | 58.00 | 7.0000 | 98.34 | -50.65 | -265,379.95 |
| Mumbai | 8973 | 224 | 113.01 | 58.00 | 7.0000 | 57.42 | -9.41 | -84,421.58 |
| Bengaluru | 10070 | 224 | 114.39 | 58.00 | 7.0000 | 51.16 | -1.77 | -17,815.72 |

```sql
WITH city_orders AS (
    SELECT
        o.city,
        COUNT(*) AS night_orders,
        SUM(cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        SUM(cr.rider_cost_per_order) AS rider_cost,
        SUM(cs.packaging_cost_per_order) AS packaging_cost
    FROM clean_orders o
    JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour
    CROSS JOIN cost_sheet cs
    WHERE o.status = 'DELIVERED'
      AND o.since_launch = 1
      AND o.is_night = 1
    GROUP BY o.city
),
city_store_nights AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        COUNT(*) * MAX(cs.night_store_cost_per_store_per_night_inr) AS night_store_cost
    FROM stores s
    CROSS JOIN night_dates nd
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
    GROUP BY s.city
)
SELECT
    co.city,
    co.night_orders,
    csn.store_nights,
    ROUND(co.net_revenue / co.night_orders, 2) AS net_rev_per_order,
    ROUND(co.rider_cost / co.night_orders, 2) AS rider_cost_per_order,
    ROUND(co.packaging_cost / co.night_orders, 2) AS packaging_cost_per_order,
    ROUND(csn.night_store_cost / co.night_orders, 2) AS night_store_cost_per_order,
    ROUND((co.net_revenue - co.rider_cost - co.packaging_cost - csn.night_store_cost) / co.night_orders, 2) AS cm_per_night_order,
    ROUND(co.net_revenue - co.rider_cost - co.packaging_cost - csn.night_store_cost, 2) AS total_night_cm
FROM city_orders co
JOIN city_store_nights csn ON co.city = csn.city
ORDER BY cm_per_night_order ASC;
```

### Q8. What is the night repeat rate: of customers with at least one night order since launch, what % placed 2 or more?

**Answer:** 85.72% (7,687 / 8,968)

| night_customers | repeat_night_customers | night_repeat_rate_pct |
| --- | --- | --- |
| 8,968.00 | 7,687.00 | 85.72 |

```sql
WITH cust_night AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM clean_orders
    WHERE status = 'DELIVERED'
      AND since_launch = 1
      AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS night_customers,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate_pct
FROM cust_night;
```

### Q9. What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?

**Answer:** Night: 2.72%; Day: 1.81%

| period | orders | refunded_orders | gross_gmv | refunded_gmv | refund_rate_gmv_pct |
| --- | --- | --- | --- | --- | --- |
| Night | 29343 | 1357 | 13,940,154.26 | 378,998.28 | 2.72 |
| Day | 144383 | 4320 | 83,063,651.18 | 1,503,782.75 | 1.81 |

```sql
WITH refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(-gmv) AS refunded_gmv
    FROM clean_orders
    WHERE status = 'REFUNDED'
    GROUP BY base_order_id
)
SELECT
    CASE WHEN o.is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    SUM(CASE WHEN COALESCE(r.refunded_gmv, 0) > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(o.gmv), 2) AS gross_gmv,
    ROUND(SUM(COALESCE(r.refunded_gmv, 0.0)), 2) AS refunded_gmv,
    ROUND(100.0 * SUM(COALESCE(r.refunded_gmv, 0.0)) / SUM(o.gmv), 4) AS refund_rate_gmv_pct
FROM clean_orders o
LEFT JOIN refunds r ON o.order_id = r.order_id
WHERE o.status = 'DELIVERED'
  AND o.since_launch = 1
GROUP BY o.is_night
ORDER BY o.is_night DESC;
```

### Q10. How many duplicate order rows did you remove?

**Answer:** 3,702

| duplicate_order_rows_removed |
| --- |
| 3702 |

```sql
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;
```

### Q11. How many raw rows have timestamps stamped in UTC?

**Answer:** 102,224

| raw_utc_rows |
| --- |
| 102224 |

```sql
SELECT
    COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';
```

### Q12. Experiment: how many night orders per assigned user did the free-delivery group and the control group place since launch, and what is the % lift?

**Answer:** free_delivery: 0.7467 (15,754 / 21,098); control: 0.6501 (13,589 / 20,902); Lift: +14.8550%

| experiment_group | assigned_users | total_night_orders | night_orders_per_user | pct_lift_free_delivery_vs_control |
| --- | --- | --- | --- | --- |
| free_delivery | 21098 | 15754 | 0.7467 | 14.86 |
| control | 20902 | 13589 | 0.6501 | 14.86 |

```sql
WITH night_orders_by_user AS (
    SELECT
        customer_id,
        COUNT(*) AS night_orders
    FROM clean_orders
    WHERE status = 'DELIVERED'
      AND since_launch = 1
      AND is_night = 1
    GROUP BY customer_id
),
group_stats AS (
    SELECT
        e.experiment_group,
        COUNT(*) AS assigned_users,
        SUM(COALESCE(n.night_orders, 0)) AS total_night_orders,
        1.0 * SUM(COALESCE(n.night_orders, 0)) / COUNT(*) AS night_orders_per_user
    FROM experiment_assignment e
    LEFT JOIN night_orders_by_user n ON e.customer_id = n.customer_id
    GROUP BY e.experiment_group
)
SELECT
    experiment_group,
    assigned_users,
    total_night_orders,
    ROUND(night_orders_per_user, 6) AS night_orders_per_user,
    ROUND(
        100.0 * (
            (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'free_delivery')
            - (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'control')
        ) / (SELECT night_orders_per_user FROM group_stats WHERE experiment_group = 'control'),
        4
    ) AS pct_lift_free_delivery_vs_control
FROM group_stats
ORDER BY experiment_group DESC;
```

---

## Analyst Checks & Business Takeaways

### 1. Night Free-Delivery Experiment Statistical Rigor (Q12)
- **Sample Ratio Mismatch (SRM) check**: `21,098` `free_delivery` vs `20,902` `control` (chi² = `0.915`, p = `0.3389`) — **PASS** (no randomization bias).
- **Pre-launch balance (Weeks 1–8 day orders/user)**: `free_delivery` `3.4076` vs `control` `3.4141` — well balanced.
- **Primary lift (night orders/assigned user)**: `0.746706` vs `0.650129` → **`+14.8550%` lift** (95% CI: `+10.30%` to `+19.41%`, Welch's t = `6.39`, p = `1.64e-10`).
- **Night ordering conversion rate** (% of assigned users with ≥1 night order): `free_delivery` `21.53%` vs `control` `21.18%`.
- **Unit economics & profitability verdict**: Free delivery eliminates the ₹25 night delivery fee, dropping variable CM *before* fixed store cost from **₹61.99/order** (`control`) to **₹37.26/order** (`free_delivery`), with virtually unchanged AOV (₹475.54 vs ₹474.54). Multiplying by order rate gives **₹27.82/assigned user** vs **₹40.30/assigned user** — a **−₹12.48/user (-31.0%)** net *loss* despite the higher order volume!

### 2. Contribution Margin Refund Sensitivity (Q6)
| Period | Base CM/Order (`cost_sheet.json`) | Sensitivity: Less 22% of Refunded GMV | Sensitivity: Less 100% of Refunded GMV |
|---|---:|---:|---:|
| Night | -₹21.52 | -₹24.36 | -₹34.44 |
| Day | ₹97.17 | ₹94.88 | ₹86.76 |

### 3. Key Business Recommendations
- **Fix night unit economics before scaling**: Night orders lose **₹21.52/order** (vs **+₹97.17/order** profit during the day) due to higher rider cost (₹58.00 vs ₹34.81), fixed night store overhead (₹70.23/order), and lower AOV (₹475.08 vs ₹575.30).
- **Consolidate low-volume night dark stores (especially Hyderabad & Gurugram)**: Hyderabad loses **₹52.14/order** and Gurugram loses **₹50.65/order** (vs Bengaluru **-₹1.77** and Mumbai **-₹9.41**), because fixed store cost exceeds **₹98.34–₹101.80/order** (~23 orders/store-night vs ~40–45 in Mumbai/Bengaluru). Halving active night stores per city (e.g., 4 → 2 hubs) dramatically cuts fixed overhead per order.
- **Do NOT ship blanket free night delivery**: Although `free_delivery` lifts orders/user by **+14.8550%** (p = `1.64e-10`), it reduces variable CM per assigned user by **₹12.48** (**-31.0%**). Test a minimum-order-value threshold (e.g., free delivery above ₹600–₹700) to protect contribution margin while lifting AOV.
- **Investigate elevated night refunds**: Night refund rate by GMV (**2.72%**) is roughly **1.50×** day (**1.81%**), despite stronger on-time delivery (**80.31%** night vs **66.58%** day). That points to order accuracy, stockout, or item-quality issues rather than delivery speed.

---

*All 12 SQL results were independently verified against a fresh pandas recomputation from raw CSV/JSON files with zero discrepancies.*
