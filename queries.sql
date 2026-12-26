-- Zippto Night Owl: SQL Queries for all 12 Business Questions
-- Database: zippto_night_owl.db (SQLite)
-- Definitions:
--   Night = 00:00 <= IST time < 04:00 (order_hour_ist IN (0, 1, 2, 3), is_night = 1)
--   Since launch = created_at_ist >= '2026-09-28 00:00:00' (since_launch = 1)
--   Cleaned data = deduplicated on order_id, test orders removed, cities standardized,
--                  timestamps converted to IST, status = 'DELIVERED'.
--   Refunds = separate negative rows with status = 'REFUNDED', linked via base_order_id = order_id.

-- Q1: How many delivered orders are there after cleaning (all 16 weeks)?
SELECT
    COUNT(*) AS delivered_orders
FROM clean_orders
WHERE status = 'DELIVERED';

-- Q2: What is the net GMV (GMV minus refunds) by city since launch? Rank the cities.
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

-- Q3: What share of orders since launch are night orders (%)?
SELECT
    SUM(is_night) AS night_orders,
    SUM(CASE WHEN is_night = 0 THEN 1 ELSE 0 END) AS day_orders,
    COUNT(*) AS total_orders,
    ROUND(100.0 * SUM(is_night) / COUNT(*), 4) AS night_share_pct
FROM clean_orders
WHERE status = 'DELIVERED'
  AND since_launch = 1;

-- Q4: What is the average order value (GMV) of night orders and of day orders since launch?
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

-- Q5: What is the on-time % (delivered within the promised minutes) for night and for day orders since launch?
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

-- Q6: What is the contribution margin per order for night and for day orders since launch
--     (net revenue after discounts, minus rider cost, packaging and night store cost,
--      including store-nights with no orders)?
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

-- Q7: Which city has the most negative contribution margin per night order?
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

-- Q8: What is the night repeat rate: of customers with at least one night order since launch,
--     what % placed 2 or more?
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

-- Q9: What is the refund rate (refunded GMV as % of GMV) for night and for day orders since launch?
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

-- Q10: How many duplicate order rows did you remove?
SELECT
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_order_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_utc_rows
FROM raw_orders
WHERE created_at LIKE '%Z';

-- Q12: Experiment: how many night orders per assigned user did the free-delivery group
--      and the control group place since launch, and what is the % lift?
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
