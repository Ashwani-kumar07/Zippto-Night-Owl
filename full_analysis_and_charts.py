"""
Zippto Night Owl - Comprehensive Analysis & Chart Generator
Computes M1 (UTC->IST boundary shifts), M2 (Unit Economics by Hour Band & City +
Hub Consolidation Scenarios), M4 (Experiment Readout + Guardrails + Novelty Effect),
Bonus 1 (Daytime Halo / Cannibalization DiD + Causal Experiment Day Spillover),
and Bonus 2 (4-Week Night Demand Forecast W17-W20 with 95% PI).

Outputs:
  - analysis_results.json
  - charts/*.png (high-res, dark-accent modern styling matching Night Owl theme)
"""

import json
import math
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "zippto_night_owl.db"
CHARTS_DIR = BASE_DIR / "charts"
RESULTS_JSON = BASE_DIR / "analysis_results.json"

CHARTS_DIR.mkdir(exist_ok=True)

# Clean modern executive palette
INDIGO = "#4F46E5"
SKY = "#0284C7"
TEAL = "#0D9488"
AMBER = "#D97706"
RED = "#DC2626"
SLATE = "#334155"
MUTED = "#64748B"
BG_LIGHT = "#F8FAFC"
GRID = "#E2E8F0"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.edgecolor": "#CBD5E1",
    "axes.labelcolor": SLATE,
    "axes.titlecolor": "#0F172A",
    "xtick.color": SLATE,
    "ytick.color": SLATE,
    "font.family": "DejaVu Sans",
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def hour_band(h: int) -> str:
    if 0 <= h < 4:
        return "00-04 Night"
    if 6 <= h < 12:
        return "06-12 Morning"
    if 12 <= h < 17:
        return "12-17 Afternoon"
    if 17 <= h < 22:
        return "17-22 Evening Peak"
    return "22-24 Late Evening"


def welch_diff_stats(a: pd.Series, b: pd.Series) -> dict:
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    ma, mb = a.mean(), b.mean()
    diff = ma - mb
    t_stat, p_val = stats.ttest_ind(a, b, equal_var=False)
    va, vb = a.var(ddof=1), b.var(ddof=1)
    se = math.sqrt(va / len(a) + vb / len(b))
    ci_low, ci_high = diff - 1.96 * se, diff + 1.96 * se
    lift_pct = 100.0 * diff / mb if mb != 0 else np.nan
    lift_ci_low = 100.0 * ci_low / mb if mb != 0 else np.nan
    lift_ci_high = 100.0 * ci_high / mb if mb != 0 else np.nan
    return {
        "treatment_mean": float(ma),
        "control_mean": float(mb),
        "diff": float(diff),
        "se": float(se),
        "ci_95_low": float(ci_low),
        "ci_95_high": float(ci_high),
        "lift_pct": float(lift_pct),
        "lift_ci_95_low_pct": float(lift_ci_low),
        "lift_ci_95_high_pct": float(lift_ci_high),
        "t_stat": float(t_stat),
        "p_val": float(p_val),
    }


def main() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        # Clean delivered orders + refunds + rider cost + exp group
        q_fact = """
        WITH refunds AS (
            SELECT base_order_id AS order_id, SUM(-gmv) AS refunded_gmv
            FROM clean_orders
            WHERE status = 'REFUNDED'
            GROUP BY base_order_id
        )
        SELECT
            o.order_id, o.customer_id, o.store_id, o.rider_id, o.city,
            o.created_at_ist, o.order_date_ist, o.order_hour_ist,
            o.is_night, o.since_launch, o.source_system, o.promo_code,
            o.gmv, o.discount, o.delivery_fee,
            COALESCE(r.refunded_gmv, 0.0) AS refunded_gmv,
            CASE WHEN COALESCE(r.refunded_gmv, 0.0) > 0 THEN 1 ELSE 0 END AS is_refunded,
            o.promised_minutes, o.delivered_minutes,
            CASE WHEN o.delivered_minutes <= o.promised_minutes THEN 1 ELSE 0 END AS is_on_time,
            cr.rider_cost_per_order AS rider_cost,
            cs.packaging_cost_per_order AS packaging_cost,
            cs.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
            e.experiment_group
        FROM clean_orders o
        LEFT JOIN refunds r ON o.order_id = r.order_id
        JOIN cost_rider_by_hour cr ON o.order_hour_ist = cr.hour
        CROSS JOIN cost_sheet cs
        LEFT JOIN experiment_assignment e ON o.customer_id = e.customer_id
        WHERE o.status = 'DELIVERED'
        """
        df = pd.read_sql_query(q_fact, conn)
        stores = pd.read_sql_query("SELECT * FROM stores", conn)
        exp = pd.read_sql_query("SELECT * FROM experiment_assignment", conn)
        cust = pd.read_sql_query("SELECT * FROM customers", conn)
        raw_orders = pd.read_sql_query("SELECT order_id, created_at, source_system, status, is_test, city FROM raw_orders", conn)
        night_dates = pd.read_sql_query("SELECT * FROM night_dates", conn)
        cs = pd.read_sql_query("SELECT * FROM cost_sheet", conn).iloc[0].to_dict()

    df["dt"] = pd.to_datetime(df["created_at_ist"])
    df["week_num"] = ((df["dt"].dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7) + 1
    df["hour_band"] = df["order_hour_ist"].apply(hour_band)
    df["var_cm"] = df["net_revenue"] - df["rider_cost"] - df["packaging_cost"]

    n_nights = len(night_dates)
    n_night_stores = int((stores["night_enabled"] == 1).sum())
    store_cost_per_night = float(cs["night_store_cost_per_store_per_night_inr"])
    total_night_store_cost = n_nights * n_night_stores * store_cost_per_night

    # ============================================================
    # M1: UTC -> IST MISCLASSIFICATION IMPACT (if forgotten!)
    # ============================================================
    raw_utc = raw_orders[raw_orders["source_system"] == "legacy_pos"].copy()
    raw_utc_dedup = raw_orders.drop_duplicates("order_id").copy()
    raw_utc_deliv = raw_utc_dedup[(raw_utc_dedup["status"] == "DELIVERED") & (raw_utc_dedup["is_test"] == "False")].copy()
    is_utc_d = raw_utc_deliv["source_system"] == "legacy_pos"
    raw_utc_deliv["naive_hour"] = pd.to_datetime(
        raw_utc_deliv["created_at"].str.replace("T", " ", regex=False).str.replace("Z", "", regex=False)
    ).dt.hour
    raw_utc_deliv["naive_ts"] = pd.to_datetime(
        raw_utc_deliv["created_at"].str.replace("T", " ", regex=False).str.replace("Z", "", regex=False)
    )
    ist_map = df.set_index("order_id")[["order_hour_ist", "is_night", "since_launch"]]
    raw_utc_deliv = raw_utc_deliv.join(ist_map, on="order_id")
    raw_utc_deliv["naive_is_night"] = (raw_utc_deliv["naive_hour"] < 4).astype(int)
    raw_utc_deliv["naive_since"] = (raw_utc_deliv["naive_ts"] >= pd.Timestamp("2026-09-28")).astype(int)

    # Specifically among UTC rows:
    u_only = raw_utc_deliv[is_utc_d]
    utc_day_misread_as_night = int(((u_only["naive_is_night"] == 1) & (u_only["is_night"] == 0)).sum())
    utc_night_misread_as_day = int(((u_only["naive_is_night"] == 0) & (u_only["is_night"] == 1)).sum())
    utc_launch_boundary_shifted = int((u_only["naive_since"] != u_only["since_launch"]).sum())

    # City spelling raw counts
    city_spelling_counts = raw_orders["city"].value_counts().to_dict()

    m1_extra = {
        "utc_day_misread_as_night_if_unfixed": utc_day_misread_as_night,
        "utc_night_misread_as_day_if_unfixed": utc_night_misread_as_day,
        "utc_total_night_day_misclassified": utc_day_misread_as_night + utc_night_misread_as_day,
        "utc_launch_boundary_shifted": utc_launch_boundary_shifted,
        "city_spelling_raw_counts": {str(k): int(v) for k, v in city_spelling_counts.items()},
    }

    # ============================================================
    # M2: UNIT ECONOMICS BY HOUR BAND & CITY + CONSOLIDATION
    # ============================================================
    since = df[df["since_launch"] == 1].copy()
    band_order = ["00-04 Night", "06-12 Morning", "12-17 Afternoon", "17-22 Evening Peak", "22-24 Late Evening"]
    hb_rows = []
    for band in band_order:
        sub = since[since["hour_band"] == band]
        is_n = band == "00-04 Night"
        sc = total_night_store_cost if is_n else 0.0
        n = len(sub)
        net_rev = sub["net_revenue"].sum()
        rider = sub["rider_cost"].sum()
        pack = sub["packaging_cost"].sum()
        cm_tot = net_rev - rider - pack - sc
        hb_rows.append({
            "hour_band": band,
            "orders": int(n),
            "avg_gmv": round(sub["gmv"].mean(), 2),
            "avg_discount": round(sub["discount"].mean(), 2),
            "avg_goods_margin": round((cs["gross_margin_on_goods"] * (sub["gmv"] - sub["discount"])).mean(), 2),
            "avg_delivery_fee": round(sub["delivery_fee"].mean(), 2),
            "avg_net_revenue": round(net_rev / n, 2),
            "avg_rider_cost": round(rider / n, 2),
            "avg_packaging_cost": round(pack / n, 2),
            "avg_store_cost": round(sc / n, 2),
            "cm_per_order": round(cm_tot / n, 2),
            "total_cm": round(cm_tot, 2),
            "on_time_pct": round(100.0 * sub["is_on_time"].mean(), 2),
            "refund_rate_gmv_pct": round(100.0 * sub["refunded_gmv"].sum() / sub["gmv"].sum(), 2),
        })

    # City x Day/Night unit economics + break-even orders per store-night
    city_ue = []
    city_night_stores = stores[stores["night_enabled"] == 1].groupby("city")["store_id"].count().to_dict()
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        sub_n = since[(since["city"] == city) & (since["is_night"] == 1)]
        sub_d = since[(since["city"] == city) & (since["is_night"] == 0)]
        ns = city_night_stores[city]
        sc_n = ns * n_nights * store_cost_per_night
        var_cm_n = sub_n["var_cm"].mean()
        breakeven_orders_per_sn = store_cost_per_night / var_cm_n
        current_orders_per_sn = len(sub_n) / (ns * n_nights)
        cm_n_per = (sub_n["var_cm"].sum() - sc_n) / len(sub_n)
        cm_d_per = sub_d["var_cm"].mean()
        city_ue.append({
            "city": city,
            "night_orders": int(len(sub_n)),
            "day_orders": int(len(sub_d)),
            "night_stores": int(ns),
            "store_nights": int(ns * n_nights),
            "orders_per_store_night": round(current_orders_per_sn, 2),
            "breakeven_orders_per_store_night": round(breakeven_orders_per_sn, 2),
            "night_var_cm_per_order": round(var_cm_n, 2),
            "night_store_cost_per_order": round(sc_n / len(sub_n), 2),
            "night_cm_per_order": round(cm_n_per, 2),
            "night_total_cm": round(sub_n["var_cm"].sum() - sc_n, 2),
            "day_cm_per_order": round(cm_d_per, 2),
            "day_total_cm": round(sub_d["var_cm"].sum(), 2),
            "night_on_time_pct": round(100.0 * sub_n["is_on_time"].mean(), 2),
            "night_refund_rate_pct": round(100.0 * sub_n["refunded_gmv"].sum() / sub_n["gmv"].sum(), 2),
        })

    # Hub consolidation scenario (assuming same demand redistributed cleanly, note SLA risk!)
    scenarios = []
    for k in [4, 3, 2, 1]:
        sc_tot = 4 * k * n_nights * store_cost_per_night
        n_night_tot = len(since[since["is_night"] == 1])
        var_tot = since[since["is_night"] == 1]["var_cm"].sum()
        cm_tot = var_tot - sc_tot
        scenarios.append({
            "night_stores_per_city": k,
            "total_night_stores": 4 * k,
            "total_fixed_store_cost": round(sc_tot, 2),
            "store_cost_per_order": round(sc_tot / n_night_tot, 2),
            "cm_per_order": round(cm_tot / n_night_tot, 2),
            "total_8wk_night_cm": round(cm_tot, 2),
        })

    # City x 2-hub scenario specifically
    night_all = since[since["is_night"] == 1].copy()

    # ============================================================
    # M4: EXPERIMENT READOUT (FULL RIGOR)
    # ============================================================
    night_u = night_all.groupby("customer_id").agg(
        night_orders=("order_id", "count"),
        night_gmv=("gmv", "sum"),
        night_var_cm=("var_cm", "sum"),
    )
    eu = exp.merge(cust[["customer_id", "city"]], on="customer_id").merge(night_u, on="customer_id", how="left")
    eu[["night_orders", "night_gmv", "night_var_cm"]] = eu[["night_orders", "night_gmv", "night_var_cm"]].fillna(0.0)
    eu["converted"] = (eu["night_orders"] > 0).astype(float)

    fd_u = eu[eu["experiment_group"] == "free_delivery"]
    ct_u = eu[eu["experiment_group"] == "control"]

    # SRM overall and by city
    chi2_all, p_srm_all = stats.chisquare([len(fd_u), len(ct_u)])
    srm_by_city = {}
    for city in ["Bengaluru", "Mumbai", "Gurugram", "Hyderabad"]:
        sub_c = eu[eu["city"] == city]
        vc = sub_c["experiment_group"].value_counts()
        c2, pv = stats.chisquare([vc.get("free_delivery", 0), vc.get("control", 0)])
        srm_by_city[city] = {
            "free_delivery": int(vc.get("free_delivery", 0)),
            "control": int(vc.get("control", 0)),
            "chi2": round(float(c2), 3),
            "p_val": round(float(pv), 4),
        }

    # Pre-launch balance (W1-W8)
    pre = df[df["since_launch"] == 0]
    pre_u = pre.groupby("customer_id").agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_refunded=("refunded_gmv", "sum"),
    )
    peu = exp.merge(pre_u, on="customer_id", how="left").fillna(0.0)
    pre_balance = {
        "orders_per_user": welch_diff_stats(
            peu.loc[peu["experiment_group"] == "free_delivery", "pre_orders"],
            peu.loc[peu["experiment_group"] == "control", "pre_orders"],
        ),
        "gmv_per_user": welch_diff_stats(
            peu.loc[peu["experiment_group"] == "free_delivery", "pre_gmv"],
            peu.loc[peu["experiment_group"] == "control", "pre_gmv"],
        ),
    }

    # Order-level metrics (Night orders since launch)
    n_fd = night_all[night_all["experiment_group"] == "free_delivery"]
    n_ct = night_all[night_all["experiment_group"] == "control"]

    # Frequency among converters only (intensive margin)
    fd_conv_freq = fd_u.loc[fd_u["converted"] == 1, "night_orders"]
    ct_conv_freq = ct_u.loc[ct_u["converted"] == 1, "night_orders"]

    exp_metrics = {
        "conversion_rate": welch_diff_stats(fd_u["converted"], ct_u["converted"]),
        "orders_per_assigned_user": welch_diff_stats(fd_u["night_orders"], ct_u["night_orders"]),
        "orders_per_converting_user": welch_diff_stats(fd_conv_freq, ct_conv_freq),
        "aov_gmv_per_order": welch_diff_stats(n_fd["gmv"], n_ct["gmv"]),
        "var_cm_per_order": welch_diff_stats(n_fd["var_cm"], n_ct["var_cm"]),
        "var_cm_per_assigned_user": welch_diff_stats(fd_u["night_var_cm"], ct_u["night_var_cm"]),
        "gmv_per_assigned_user": welch_diff_stats(fd_u["night_gmv"], ct_u["night_gmv"]),
        "on_time_rate": welch_diff_stats(n_fd["is_on_time"], n_ct["is_on_time"]),
        "refund_rate_order": welch_diff_stats(n_fd["is_refunded"], n_ct["is_refunded"]),
    }

    # Weekly Novelty Effect Check (W9-W16)
    weekly_exp = []
    for w in range(9, 17):
        nw = night_all[night_all["week_num"] == w]
        wu = nw.groupby("customer_id").size().rename("orders")
        emw = exp.merge(wu, on="customer_id", how="left").fillna(0.0)
        st_w = welch_diff_stats(
            emw.loc[emw["experiment_group"] == "free_delivery", "orders"],
            emw.loc[emw["experiment_group"] == "control", "orders"],
        )
        st_w["week"] = f"W{w:02d}"
        st_w["week_num"] = w
        st_w["fd_orders"] = int(len(nw[nw["experiment_group"] == "free_delivery"]))
        st_w["ct_orders"] = int(len(nw[nw["experiment_group"] == "control"]))
        weekly_exp.append(st_w)

    # Linear regression on weekly lift % to test novelty decay
    w_x = np.array([r["week_num"] for r in weekly_exp], dtype=float)
    w_y = np.array([r["lift_pct"] for r in weekly_exp], dtype=float)
    nov_slope, nov_intercept, nov_r, nov_p, nov_se = stats.linregress(w_x, w_y)
    novelty_test = {
        "lift_slope_pct_per_week": float(nov_slope),
        "lift_intercept": float(nov_intercept),
        "r_value": float(nov_r),
        "p_val": float(nov_p),
        "std_err": float(nov_se),
        "early_w9_w10_avg_lift_pct": float(np.mean(w_y[:2])),
        "late_w15_w16_avg_lift_pct": float(np.mean(w_y[-2:])),
    }

    # ============================================================
    # BONUS 1: DO NIGHT USERS ORDER MORE DURING THE DAY TOO?
    # ============================================================
    night_cust_set = set(night_all["customer_id"].unique())
    pre_day = df[(df["since_launch"] == 0) & (df["is_night"] == 0)]
    post_day = df[(df["since_launch"] == 1) & (df["is_night"] == 0)]
    pre_day_u = pre_day.groupby("customer_id").size().rename("pre_day_orders")
    post_day_u = post_day.groupby("customer_id").size().rename("post_day_orders")

    halo = exp.merge(pre_day_u, on="customer_id", how="left").merge(post_day_u, on="customer_id", how="left").fillna(0.0)
    halo["is_night_user"] = halo["customer_id"].isin(night_cust_set).astype(int)
    halo["day_change"] = halo["post_day_orders"] - halo["pre_day_orders"]

    nu = halo[halo["is_night_user"] == 1]
    du = halo[halo["is_night_user"] == 0]
    halo_obs_did = welch_diff_stats(nu["day_change"], du["day_change"])

    # Clean CAUSAL check using randomized experiment assignment on DAY orders!
    fd_h = halo[halo["experiment_group"] == "free_delivery"]
    ct_h = halo[halo["experiment_group"] == "control"]
    halo_causal_post = welch_diff_stats(fd_h["post_day_orders"], ct_h["post_day_orders"])
    halo_causal_did = welch_diff_stats(fd_h["day_change"], ct_h["day_change"])

    bonus1 = {
        "night_users_count": int(len(nu)),
        "day_only_users_count": int(len(du)),
        "night_users_pre_day_avg": round(float(nu["pre_day_orders"].mean()), 4),
        "night_users_post_day_avg": round(float(nu["post_day_orders"].mean()), 4),
        "day_only_users_pre_day_avg": round(float(du["pre_day_orders"].mean()), 4),
        "day_only_users_post_day_avg": round(float(du["post_day_orders"].mean()), 4),
        "observational_did_night_vs_dayonly": halo_obs_did,
        "causal_exp_post_day_orders": halo_causal_post,
        "causal_exp_did_day_orders": halo_causal_did,
    }

    # ============================================================
    # BONUS 2: 4-WEEK NIGHT DEMAND FORECAST (W17-W20)
    # ============================================================
    wk_night = night_all.groupby("week_num").size().reindex(range(9, 17), fill_value=0)
    x_obs = np.arange(9, 17, dtype=float)
    y_obs = wk_night.values.astype(float)
    slope, intercept, r_val, p_val, std_err = stats.linregress(x_obs, y_obs)
    y_hat = intercept + slope * x_obs
    resid = y_obs - y_hat
    n_obs = len(x_obs)
    s_err = math.sqrt(np.sum(resid ** 2) / (n_obs - 2))
    x_bar = x_obs.mean()
    sxx = np.sum((x_obs - x_bar) ** 2)
    t_crit = stats.t.ppf(0.975, df=n_obs - 2)

    forecast_rows = []
    # Also forecast by city using city shares (check stability)
    city_shares = night_all["city"].value_counts(normalize=True).to_dict()
    for wf in [17, 18, 19, 20]:
        pred = intercept + slope * wf
        pi_half = t_crit * s_err * math.sqrt(1.0 + 1.0 / n_obs + ((wf - x_bar) ** 2) / sxx)
        forecast_rows.append({
            "week": f"W{wf}",
            "week_num": wf,
            "forecast_orders": round(float(pred), 0),
            "pi_95_low": round(float(pred - pi_half), 0),
            "pi_95_high": round(float(pred + pi_half), 0),
            "city_split": {c: round(float(pred * sh), 0) for c, sh in city_shares.items()},
        })

    # Naive baseline (avg of W9-W16) vs Linear Trend
    mean_baseline = float(y_obs.mean())
    tot_4wk_forecast = sum(r["forecast_orders"] for r in forecast_rows)
    # Weekly fixed store cost across 16 stores x 7 nights = 112 store-nights/week
    wk_store_cost_4hubs = 16 * 7 * store_cost_per_night
    wk_store_cost_2hubs = 8 * 7 * store_cost_per_night
    avg_var_cm_night = float(night_all["var_cm"].mean())
    proj_4wk_cm_status_quo = tot_4wk_forecast * avg_var_cm_night - 4 * wk_store_cost_4hubs
    proj_4wk_cm_2hubs = tot_4wk_forecast * avg_var_cm_night - 4 * wk_store_cost_2hubs

    bonus2 = {
        "historical_weekly_night_orders": {f"W{int(w):02d}": int(v) for w, v in wk_night.items()},
        "linear_trend": {
            "slope_orders_per_week": round(float(slope), 2),
            "intercept": round(float(intercept), 2),
            "r_squared": round(float(r_val ** 2), 4),
            "p_val": round(float(p_val), 4),
            "residual_std_err": round(float(s_err), 2),
            "avg_weekly_orders": round(mean_baseline, 1),
        },
        "forecast_w17_w20": forecast_rows,
        "total_4wk_forecast_orders": round(float(tot_4wk_forecast), 0),
        "projected_4wk_cm_status_quo_16_stores": round(float(proj_4wk_cm_status_quo), 2),
        "projected_4wk_cm_consolidated_8_stores": round(float(proj_4wk_cm_2hubs), 2),
    }

    # Save JSON
    results = {
        "m1_extra": m1_extra,
        "m2_hour_bands": hb_rows,
        "m2_city_ue": city_ue,
        "m2_consolidation_scenarios": scenarios,
        "m4_srm_overall": {"free_delivery": int(len(fd_u)), "control": int(len(ct_u)), "chi2": round(float(chi2_all), 4), "p_val": round(float(p_srm_all), 4)},
        "m4_srm_by_city": srm_by_city,
        "m4_pre_launch_balance": pre_balance,
        "m4_experiment_metrics": exp_metrics,
        "m4_weekly_experiment": weekly_exp,
        "m4_novelty_test": novelty_test,
        "bonus1_daytime_halo": bonus1,
        "bonus2_demand_forecast": bonus2,
    }
    RESULTS_JSON.write_text(json.dumps(results, indent=2), encoding="utf-8")

    # ============================================================
    # GENERATE EXECUTIVE CHARTS (high-res PNGs)
    # ============================================================

    # Chart 1: Contribution Margin Waterfall / Build-up (Night vs Day)
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=180)
    hb_df = pd.DataFrame(hb_rows)
    colors = [RED if v < 0 else TEAL for v in hb_df["cm_per_order"]]
    bars = ax.bar(hb_df["hour_band"], hb_df["cm_per_order"], color=colors, width=0.58, edgecolor="none", zorder=3)
    ax.axhline(0, color="#0F172A", linewidth=1.1, zorder=4)
    for bar, val, n_ord in zip(bars, hb_df["cm_per_order"], hb_df["orders"]):
        y_pos = val - 9 if val < 0 else val + 3
        va = "top" if val < 0 else "bottom"
        ax.text(bar.get_x() + bar.get_width() / 2, y_pos, f"₹{val:.2f}\n({n_ord:,})", ha="center", va=va, fontsize=8.5, fontweight="bold", color="#0F172A")
    ax.set_ylabel("Contribution Margin per Order (₹)")
    ax.set_title("Contribution Margin per Order by Hour Band (Since Launch, W9–W16)", fontsize=12.5, fontweight="bold", pad=12)
    ax.set_ylim(-48, 130)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "01_cm_by_hour_band.png", dpi=180)
    plt.close(fig)

    # Chart 2: Night CM per Order by City + Breakeven Orders/Store-Night
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=180)
    cue_df = pd.DataFrame(city_ue).sort_values("night_cm_per_order")
    b1 = ax1.barh(cue_df["city"], cue_df["night_cm_per_order"], color=[RED if v < -20 else AMBER for v in cue_df["night_cm_per_order"]], height=0.55, zorder=3)
    ax1.axvline(0, color="#0F172A", linewidth=1.1, zorder=4)
    for bar, val in zip(b1, cue_df["night_cm_per_order"]):
        lbl = f"-₹{abs(val):.2f}"
        if val < -25:
            ax1.text(val + 1.5, bar.get_y() + bar.get_height() / 2, lbl, ha="left", va="center", fontsize=9, fontweight="bold", color="white")
        else:
            ax1.text(val - 1.5, bar.get_y() + bar.get_height() / 2, lbl, ha="right", va="center", fontsize=9, fontweight="bold", color="#0F172A")
    ax1.set_xlim(-62, 5)
    ax1.set_xlabel("CM per Night Order (₹)")
    ax1.set_title("Night CM per Order by City", fontsize=11.5, fontweight="bold", pad=10)

    x_i = np.arange(len(cue_df))
    w_b = 0.36
    ax2.bar(x_i - w_b / 2, cue_df["orders_per_store_night"], w_b, label="Actual Orders / Store-Night", color=INDIGO, zorder=3)
    ax2.bar(x_i + w_b / 2, cue_df["breakeven_orders_per_store_night"], w_b, label="Breakeven Needed", color="#94A3B8", zorder=3)
    for xi, act, be in zip(x_i, cue_df["orders_per_store_night"], cue_df["breakeven_orders_per_store_night"]):
        ax2.text(xi - w_b / 2, act + 1.0, f"{act:.1f}", ha="center", va="bottom", fontsize=7.8, fontweight="bold", color=INDIGO)
        ax2.text(xi + w_b / 2, be + 1.0, f"{be:.1f}", ha="center", va="bottom", fontsize=7.8, color=SLATE)
    ax2.set_xticks(x_i)
    ax2.set_xticklabels(cue_df["city"], fontsize=9)
    ax2.set_ylim(0, 62)
    ax2.set_ylabel("Orders per Store-Night")
    ax2.set_title("Actual vs. Breakeven Night Volume", fontsize=11.5, fontweight="bold", pad=10)
    ax2.legend(fontsize=8, frameon=True, loc="upper left")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "02_city_night_unit_econ.png", dpi=180)
    plt.close(fig)

    # Chart 3: Unit Economics Decomposition (Night vs Day stacked waterfall)
    fig, ax = plt.subplots(figsize=(9, 4.4), dpi=180)
    night_hb = hb_df.iloc[0]
    day_all_sub = since[since["is_night"] == 0]
    day_gm = (cs["gross_margin_on_goods"] * (day_all_sub["gmv"] - day_all_sub["discount"])).mean()
    day_fee = day_all_sub["delivery_fee"].mean()
    day_rid = -day_all_sub["rider_cost"].mean()
    day_pkg = -day_all_sub["packaging_cost"].mean()
    day_st = 0.0
    day_cm = day_gm + day_fee + day_rid + day_pkg + day_st

    labels = ["Goods Margin\n(22% Net GMV)", "Delivery\nFee", "Rider\nCost", "Packaging\nCost", "Night Store\nCost", "Net CM /\nOrder"]
    night_vals = [night_hb["avg_goods_margin"], night_hb["avg_delivery_fee"], -night_hb["avg_rider_cost"], -night_hb["avg_packaging_cost"], -night_hb["avg_store_cost"], night_hb["cm_per_order"]]
    day_vals = [day_gm, day_fee, day_rid, day_pkg, day_st, day_cm]
    xi = np.arange(len(labels))
    ax.bar(xi - 0.19, night_vals, 0.36, label="Night (00–04 IST)", color=INDIGO, zorder=3)
    ax.bar(xi + 0.19, day_vals, 0.36, label="Day (06–24 IST)", color=SKY, zorder=3)
    ax.axhline(0, color="#0F172A", linewidth=1.0, zorder=4)
    for x, nv, dv in zip(xi, night_vals, day_vals):
        nlbl = f"-₹{abs(nv):.0f}" if nv < 0 else f"₹{nv:.0f}"
        dlbl = f"-₹{abs(dv):.0f}" if dv < 0 else f"₹{dv:.0f}"
        ax.text(x - 0.19, nv + (2.5 if nv >= 0 else -3.0), nlbl, ha="center", va="bottom" if nv >= 0 else "top", fontsize=7.8, fontweight="bold", color=INDIGO)
        ax.text(x + 0.19, dv + (2.5 if dv >= 0 else -3.0), dlbl, ha="center", va="bottom" if dv >= 0 else "top", fontsize=7.8, fontweight="bold", color=SKY)
    ax.set_xticks(xi)
    ax.set_xticklabels(labels, fontsize=8.8)
    ax.set_ylim(-95, 145)
    ax.set_ylabel("₹ per Order")
    ax.set_title("Per-Order Contribution Margin Build-up: Night vs. Day (Since Launch)", fontsize=12, fontweight="bold", pad=12)
    ax.legend(fontsize=9, loc="upper right", frameon=True)
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "03_cm_buildup_night_vs_day.png", dpi=180)
    plt.close(fig)

    # Chart 4: Weekly Experiment Novelty Check (W9–W16 Lift % + 95% CI)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=180)
    w_df = pd.DataFrame(weekly_exp)
    ax1.plot(w_df["week"], w_df["treatment_mean"], marker="o", color=INDIGO, linewidth=2.2, label="free_delivery")
    ax1.plot(w_df["week"], w_df["control_mean"], marker="s", color="#64748B", linewidth=2.2, label="control")
    ax1.set_ylabel("Night Orders / Assigned User")
    ax1.set_title("Weekly Night Orders per User", fontsize=11.5, fontweight="bold", pad=10)
    ax1.set_ylim(0, max(w_df["treatment_mean"]) * 1.35)
    ax1.legend(fontsize=8.5, frameon=True)

    yerr_low = w_df["lift_pct"] - w_df["lift_ci_95_low_pct"]
    yerr_high = w_df["lift_ci_95_high_pct"] - w_df["lift_pct"]
    ax2.errorbar(w_df["week_num"], w_df["lift_pct"], yerr=[yerr_low, yerr_high], fmt="o", color=TEAL, capsize=4, linewidth=1.8, markersize=6, label="Weekly Lift % (95% CI)", zorder=3)
    ax2.plot(w_df["week_num"], nov_intercept + nov_slope * w_df["week_num"], "--", color=AMBER, linewidth=1.8, label=f"Trend: {nov_slope:+.2f}%/wk (p={nov_p:.3f})", zorder=4)
    ax2.axhline(0, color="#0F172A", linewidth=0.9)
    ax2.set_xticks(w_df["week_num"])
    ax2.set_xticklabels(w_df["week"])
    ax2.set_ylabel("Order Lift % (Free Del. vs Control)")
    ax2.set_title("Novelty Effect Check (W9–W16)", fontsize=11.5, fontweight="bold", pad=10)
    ax2.legend(fontsize=8, frameon=True, loc="upper right")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "04_experiment_novelty_check.png", dpi=180)
    plt.close(fig)

    # Chart 5: Experiment Trade-off (Orders/User vs Variable CM/User)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.4, 4.0), dpi=180)
    grps = ["control\n(₹25 fee)", "free_delivery\n(₹0 fee)"]
    opu = [exp_metrics["orders_per_assigned_user"]["control_mean"], exp_metrics["orders_per_assigned_user"]["treatment_mean"]]
    cmu = [exp_metrics["var_cm_per_assigned_user"]["control_mean"], exp_metrics["var_cm_per_assigned_user"]["treatment_mean"]]
    b1 = ax1.bar(grps, opu, color=["#64748B", TEAL], width=0.52, zorder=3)
    for bar, v in zip(b1, opu):
        ax1.text(bar.get_x() + bar.get_width()/2, v + 0.02, f"{v:.4f}", ha="center", va="bottom", fontweight="bold", fontsize=9.5)
    ax1.set_ylim(0, 0.96)
    ax1.set_ylabel("Night Orders / Assigned User")
    ax1.set_title(f"Volume Effect: +{exp_metrics['orders_per_assigned_user']['lift_pct']:.2f}% (p < 1e-9)", fontsize=11, fontweight="bold")

    b2 = ax2.bar(grps, cmu, color=["#64748B", RED], width=0.52, zorder=3)
    for bar, v in zip(b2, cmu):
        ax2.text(bar.get_x() + bar.get_width()/2, v + 1.0, f"₹{v:.2f}", ha="center", va="bottom", fontweight="bold", fontsize=9.5)
    ax2.set_ylim(0, 52)
    ax2.set_ylabel("Variable CM / Assigned User (₹)")
    ax2.set_title(f"Profit Effect: {exp_metrics['var_cm_per_assigned_user']['lift_pct']:.1f}% (p < 1e-15)", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "05_experiment_volume_vs_margin.png", dpi=180)
    plt.close(fig)

    # Chart 6: 4-Week Night Demand Forecast (W9–W20) + Daytime Halo
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.2, 4.3), dpi=180)
    f_weeks = [r["week_num"] for r in forecast_rows]
    f_preds = [r["forecast_orders"] for r in forecast_rows]
    f_low = [r["pi_95_low"] for r in forecast_rows]
    f_high = [r["pi_95_high"] for r in forecast_rows]

    ax1.plot(x_obs, y_obs, marker="o", color=INDIGO, linewidth=2.2, label="Actual Night Orders (W9–W16)", zorder=4)
    ax1.plot([16] + f_weeks, [y_obs[-1]] + f_preds, marker="s", linestyle="--", color=AMBER, linewidth=2.2, label="Forecast (W17–W20)", zorder=4)
    ax1.fill_between(f_weeks, f_low, f_high, color=AMBER, alpha=0.18, label="95% Prediction Interval", zorder=2)
    ax1.axvline(16.5, color="#94A3B8", linestyle=":", linewidth=1.2)
    ax1.set_xticks(list(range(9, 21)))
    ax1.set_xticklabels([f"W{w}" for w in range(9, 21)], fontsize=8)
    ax1.set_ylabel("Weekly Night Orders")
    ax1.set_title(f"4-Week Night Demand Forecast (Slope: {slope:+.1f}/wk)", fontsize=11, fontweight="bold", pad=10)
    ax1.legend(fontsize=7.8, loc="lower left", frameon=True)

    # Daytime Halo (Causal Exp Check)
    h_labels = ["Pre-Launch\n(W1–W8)", "Since Launch\n(W9–W16)"]
    fd_day = [pre_balance["orders_per_user"]["treatment_mean"], halo_causal_post["treatment_mean"]]
    ct_day = [pre_balance["orders_per_user"]["control_mean"], halo_causal_post["control_mean"]]
    hx = np.arange(2)
    ax2.bar(hx - 0.17, ct_day, 0.32, label="control (paid ₹25 night)", color="#64748B", zorder=3)
    ax2.bar(hx + 0.17, fd_day, 0.32, label="free_delivery (₹0 night)", color=SKY, zorder=3)
    for x, c_v, f_v in zip(hx, ct_day, fd_day):
        ax2.text(x - 0.17, c_v + 0.08, f"{c_v:.3f}", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=SLATE)
        ax2.text(x + 0.17, f_v + 0.08, f"{f_v:.3f}", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color=SKY)
    ax2.set_xticks(hx)
    ax2.set_xticklabels(h_labels)
    ax2.set_ylim(0, 4.35)
    ax2.set_ylabel("Daytime Orders / Assigned User")
    ax2.set_title(f"Causal Day Spillover Check (p={halo_causal_post['p_val']:.2f})", fontsize=11, fontweight="bold", pad=10)
    ax2.legend(fontsize=8, frameon=True, loc="lower left")
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / "06_forecast_and_halo.png", dpi=180)
    plt.close(fig)

    print("Saved analysis_results.json and 6 high-res charts in charts/")
    print("\n--- M1 UTC->IST SHIFT ---")
    print(json.dumps(m1_extra, indent=2))
    print("\n--- M2 CONSOLIDATION SCENARIOS ---")
    print(pd.DataFrame(scenarios).to_string(index=False))
    print("\n--- M4 EXPERIMENT READOUT ---")
    for k, v in exp_metrics.items():
        print(f"  {k}: trt={v['treatment_mean']:.4f}, ctrl={v['control_mean']:.4f}, lift={v['lift_pct']:+.2f}% [{v['lift_ci_95_low_pct']:+.2f}%, {v['lift_ci_95_high_pct']:+.2f}%], p={v['p_val']:.3e}")
    print("\n--- M4 NOVELTY TEST ---")
    print(json.dumps(novelty_test, indent=2))
    print("\n--- BONUS 1 DAYTIME HALO ---")
    print(f"  Obs DiD (Night vs Day-only users): {halo_obs_did['diff']:+.4f} day orders (p={halo_obs_did['p_val']:.3e})")
    print(f"  Causal Exp (FD vs Ctrl post day orders): {halo_causal_post['diff']:+.4f} ({halo_causal_post['lift_pct']:+.2f}%, p={halo_causal_post['p_val']:.4f})")
    print(f"  Causal Exp DiD (FD vs Ctrl day change): {halo_causal_did['diff']:+.4f} (p={halo_causal_did['p_val']:.4f})")
    print("\n--- BONUS 2 FORECAST ---")
    print(json.dumps(bonus2, indent=2))


if __name__ == "__main__":
    main()
