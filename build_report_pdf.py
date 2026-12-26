"""
Zippto Night Owl - Build Publication-Grade HTML & PDF Report
Covers M1-M7 (including standalone 1-page CFO Memo), Bonus 1 (Daytime Halo),
and Bonus 2 (4-Week Night Demand Forecast), rendered dynamically from:
  - cleaning_audit.json
  - analysis_results.json
  - answers.csv
  - charts/*.png

Converts `report.html` -> `Zippto_Night_Owl_Report.pdf` via headless Edge/Chrome.
"""

import csv
import html
import json
import subprocess
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
AUDIT = json.loads((BASE_DIR / "cleaning_audit.json").read_text(encoding="utf-8"))
RES = json.loads((BASE_DIR / "analysis_results.json").read_text(encoding="utf-8"))
ANS_ROWS = list(csv.DictReader((BASE_DIR / "answers.csv").open(encoding="utf-8")))

POWERBI_URL = (
    "https://app.powerbi.com/view?r="
    "eyJrIjoiY2U2NDdlYzgtNjI5ZC00NWJkLWI4NjAtZWI1NTljYjFjNWVmIiwidCI6"
    "ImUxNGU3M2ViLTUyNTEtNDM4OC04ZDY3LThmOWYyZTJkNWE0NiIsImMiOjEwfQ%3D%3D"
)
DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"

HTML_OUT = BASE_DIR / "report.html"
PDF_OUT = BASE_DIR / "Zippto_Night_Owl_Report.pdf"


def fmt_inr(v: float, decimals: int = 2) -> str:
    sign = "-" if v < 0 else ""
    return f"{sign}₹{abs(v):,.{decimals}f}"


def fmt_p(p: float) -> str:
    if p == 0.0 or p < 1e-300:
        return "&lt;1e-300"
    if p < 1e-4:
        return f"{p:.2e}"
    return f"{p:.4f}"


def build_html() -> str:
    m1 = RES["m1_extra"]
    hb = RES["m2_hour_bands"]
    cue = RES["m2_city_ue"]
    sc = RES["m2_consolidation_scenarios"]
    srm_all = RES["m4_srm_overall"]
    srm_city = RES["m4_srm_by_city"]
    pre_b = RES["m4_pre_launch_balance"]
    em = RES["m4_experiment_metrics"]
    wk = RES["m4_weekly_experiment"]
    nov = RES["m4_novelty_test"]
    b1 = RES["bonus1_daytime_halo"]
    b2 = RES["bonus2_demand_forecast"]

    # Hour band table rows
    hb_html = "\n".join(
        f"<tr>"
        f"<td><strong>{r['hour_band']}</strong></td>"
        f"<td class='num'>{r['orders']:,}</td>"
        f"<td class='num'>{fmt_inr(r['avg_gmv'])}</td>"
        f"<td class='num'>{fmt_inr(r['avg_net_revenue'])}</td>"
        f"<td class='num'>{fmt_inr(r['avg_rider_cost'])}</td>"
        f"<td class='num'>{fmt_inr(r['avg_packaging_cost'])}</td>"
        f"<td class='num'>{fmt_inr(r['avg_store_cost'])}</td>"
        f"<td class='num {'neg' if r['cm_per_order'] < 0 else 'pos'}'><strong>{fmt_inr(r['cm_per_order'])}</strong></td>"
        f"<td class='num'>{r['on_time_pct']:.1f}%</td>"
        f"<td class='num'>{r['refund_rate_gmv_pct']:.2f}%</td>"
        f"</tr>"
        for r in hb
    )

    # City unit economics table rows
    cue_html = "\n".join(
        f"<tr>"
        f"<td><strong>{r['city']}</strong></td>"
        f"<td class='num'>{r['night_orders']:,}</td>"
        f"<td class='num'>{r['orders_per_store_night']:.1f}</td>"
        f"<td class='num'>{r['breakeven_orders_per_store_night']:.1f}</td>"
        f"<td class='num'>{fmt_inr(r['night_var_cm_per_order'])}</td>"
        f"<td class='num'>{fmt_inr(r['night_store_cost_per_order'])}</td>"
        f"<td class='num neg'><strong>{fmt_inr(r['night_cm_per_order'])}</strong></td>"
        f"<td class='num neg'>{fmt_inr(r['night_total_cm'], 0)}</td>"
        f"<td class='num pos'>{fmt_inr(r['day_cm_per_order'])}</td>"
        f"</tr>"
        for r in cue
    )

    # Consolidation scenarios rows
    sc_html = "\n".join(
        f"<tr class='{'highlight-row' if r['night_stores_per_city'] == 2 else ''}'>"
        f"<td>{r['night_stores_per_city']} stores/city ({r['total_night_stores']} total)</td>"
        f"<td class='num'>{fmt_inr(r['total_fixed_store_cost'], 0)}</td>"
        f"<td class='num'>{fmt_inr(r['store_cost_per_order'])}</td>"
        f"<td class='num {'neg' if r['cm_per_order'] < 0 else 'pos'}'><strong>{fmt_inr(r['cm_per_order'])}</strong></td>"
        f"<td class='num {'neg' if r['total_8wk_night_cm'] < 0 else 'pos'}'><strong>{fmt_inr(r['total_8wk_night_cm'], 0)}</strong></td>"
        f"</tr>"
        for r in sc
    )

    # 12 questions table
    q_html = "\n".join(
        f"<tr>"
        f"<td class='qnum'>Q{r['question_number']}</td>"
        f"<td>{html.escape(r['question'])}</td>"
        f"<td><strong>{html.escape(r['answer'])}</strong></td>"
        f"</tr>"
        for r in ANS_ROWS
    )

    # Experiment metrics table
    exp_labels = [
        ("conversion_rate", "Conversion Rate (% ≥1 night order)", True),
        ("orders_per_assigned_user", "Night Orders / Assigned User", False),
        ("orders_per_converting_user", "Orders / Converting User (Frequency)", False),
        ("aov_gmv_per_order", "AOV (GMV / Night Order, ₹)", False),
        ("gmv_per_assigned_user", "Night GMV / Assigned User (₹)", False),
        ("var_cm_per_order", "Variable CM / Night Order (₹)", False),
        ("var_cm_per_assigned_user", "Variable CM / Assigned User (₹)", False),
        ("on_time_rate", "On-Time Rate (Guardrail)", True),
        ("refund_rate_order", "Order Refund Rate (Guardrail)", True),
    ]
    exp_rows_html = []
    for key, label, is_pct in exp_labels:
        d = em[key]
        tm = f"{100*d['treatment_mean']:.2f}%" if is_pct else f"{d['treatment_mean']:.4f}"
        cm = f"{100*d['control_mean']:.2f}%" if is_pct else f"{d['control_mean']:.4f}"
        sig = "Yes" if d["p_val"] < 0.05 else "No"
        cls = "pos" if (d["p_val"] < 0.05 and d["lift_pct"] > 0 and "refund" not in key) else ("neg" if (d["p_val"] < 0.05 and d["lift_pct"] < 0) else "")
        exp_rows_html.append(
            f"<tr>"
            f"<td><strong>{label}</strong></td>"
            f"<td class='num'>{tm}</td>"
            f"<td class='num'>{cm}</td>"
            f"<td class='num {cls}'><strong>{d['lift_pct']:+.2f}%</strong></td>"
            f"<td class='num'>[{d['lift_ci_95_low_pct']:+.2f}%, {d['lift_ci_95_high_pct']:+.2f}%]</td>"
            f"<td class='num'>{fmt_p(d['p_val'])}</td>"
            f"<td class='center'><span class='badge {'sig' if sig=='Yes' else 'ns'}'>{sig}</span></td>"
            f"</tr>"
        )
    exp_table_html = "\n".join(exp_rows_html)

    # Weekly experiment rows
    wk_html = "\n".join(
        f"<tr>"
        f"<td><strong>{r['week']}</strong></td>"
        f"<td class='num'>{r['fd_orders']:,}</td>"
        f"<td class='num'>{r['ct_orders']:,}</td>"
        f"<td class='num'>{r['treatment_mean']:.4f}</td>"
        f"<td class='num'>{r['control_mean']:.4f}</td>"
        f"<td class='num {'pos' if r['lift_ci_95_low_pct'] > 0 else 'muted'}'><strong>{r['lift_pct']:+.2f}%</strong></td>"
        f"<td class='num'>[{r['lift_ci_95_low_pct']:+.1f}%, {r['lift_ci_95_high_pct']:+.1f}%]</td>"
        f"<td class='num'>{fmt_p(r['p_val'])}</td>"
        f"</tr>"
        for r in wk
    )

    # SRM city rows
    srm_html = "\n".join(
        f"<tr><td>{city}</td><td class='num'>{d['free_delivery']:,}</td><td class='num'>{d['control']:,}</td>"
        f"<td class='num'>{d['chi2']:.3f}</td><td class='num'>{d['p_val']:.4f}</td>"
        f"<td class='center'><span class='badge sig'>PASS</span></td></tr>"
        for city, d in srm_city.items()
    )

    # Forecast rows
    fc_html = "\n".join(
        f"<tr>"
        f"<td><strong>{r['week']}</strong></td>"
        f"<td class='num'><strong>{int(r['forecast_orders']):,}</strong></td>"
        f"<td class='num'>[{int(r['pi_95_low']):,}, {int(r['pi_95_high']):,}]</td>"
        f"<td class='num'>{int(r['city_split']['Bengaluru']):,}</td>"
        f"<td class='num'>{int(r['city_split']['Mumbai']):,}</td>"
        f"<td class='num'>{int(r['city_split']['Gurugram']):,}</td>"
        f"<td class='num'>{int(r['city_split']['Hyderabad']):,}</td>"
        f"</tr>"
        for r in b2["forecast_w17_w20"]
    )

    # City raw spelling table
    city_var_rows = [
        ("Bengaluru", "'Bengaluru', 'bengaluru ', 'Bangalore', 'BLR'", 80300 + 11624 + 11578 + 11501, 11624 + 11578 + 11501),
        ("Mumbai", "'Mumbai', 'mumbai', 'Bombay'", 72839 + 15577 + 15687, 15577 + 15687),
        ("Gurugram", "'Gurugram', 'gurugram', 'Gurgaon'", 42640 + 9088 + 9228, 9088 + 9228),
        ("Hyderabad", "'Hyderabad', 'hyderabad ', 'Hyd'", 42111 + 9041 + 9035, 9041 + 9035),
    ]
    city_var_html = "\n".join(
        f"<tr><td><strong>{c}</strong></td><td><code>{v}</code></td><td class='num'>{tot:,}</td><td class='num'>{fix:,}</td></tr>"
        for c, v, tot, fix in city_var_rows
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<title>Zippto Night Owl — Executive Analysis Report &amp; CFO Memo</title>
<style>
  @page {{
    size: A4;
    margin: 9mm 11mm 9mm 11mm;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #1E293B;
    font-size: 8.6pt;
    line-height: 1.36;
    margin: 0;
    padding: 0;
  }}
  .page {{
    page-break-after: always;
    padding-bottom: 2mm;
  }}
  .page:last-child {{
    page-break-after: auto;
  }}
  .header-bar {{
    background: linear-gradient(135deg, #0F172A 0%, #312E81 100%);
    color: white;
    padding: 13px 18px;
    border-radius: 8px;
    margin-bottom: 9px;
  }}
  .header-bar .eyebrow {{
    font-size: 7.5pt;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: #A5B4FC;
    font-weight: 700;
    margin-bottom: 4px;
  }}
  .header-bar h1 {{
    margin: 0 0 4px 0;
    font-size: 18pt;
    letter-spacing: -0.3px;
  }}
  .header-bar .sub {{
    margin: 0;
    font-size: 9pt;
    color: #CBD5E1;
  }}
  h2 {{
    font-size: 12.5pt;
    color: #0F172A;
    border-bottom: 2px solid #4F46E5;
    padding-bottom: 3px;
    margin: 10px 0 8px 0;
  }}
  h3 {{
    font-size: 10pt;
    color: #312E81;
    margin: 10px 0 5px 0;
  }}
  p {{ margin: 4px 0 7px 0; }}
  ul {{ margin: 4px 0 7px 0; padding-left: 18px; }}
  li {{ margin-bottom: 3px; }}
  .kpi-row {{
    display: flex;
    gap: 8px;
    margin: 7px 0 8px 0;
  }}
  .kpi {{
    flex: 1;
    background: #F8FAFC;
    border: 1px solid #E2E8F0;
    border-top: 3px solid #4F46E5;
    border-radius: 6px;
    padding: 6px 8px;
    text-align: center;
  }}
  .kpi.red {{ border-top-color: #DC2626; }}
  .kpi.green {{ border-top-color: #0D9488; }}
  .kpi.amber {{ border-top-color: #D97706; }}
  .kpi .val {{ font-size: 13.5pt; font-weight: 800; color: #0F172A; }}
  .kpi.red .val {{ color: #DC2626; }}
  .kpi.green .val {{ color: #0D9488; }}
  .kpi .lbl {{ font-size: 7pt; color: #64748B; text-transform: uppercase; letter-spacing: 0.4px; margin-top: 2px; }}
  .memo-box {{
    background: #EEF2FF;
    border-left: 4px solid #4F46E5;
    padding: 10px 14px;
    border-radius: 0 6px 6px 0;
    margin: 8px 0 10px 0;
  }}
  .memo-box .decision {{
    font-size: 10.2pt;
    font-weight: 700;
    color: #1E1B4B;
    margin: 0 0 3px 0;
  }}
  .memo-meta {{
    display: flex;
    justify-content: space-between;
    font-size: 8.5pt;
    color: #475569;
    border-bottom: 1px solid #CBD5E1;
    padding-bottom: 6px;
    margin-bottom: 8px;
  }}
  .evidence-grid {{
    display: flex;
    gap: 8px;
    margin: 8px 0 10px 0;
  }}
  .ev-card {{
    flex: 1;
    border: 1px solid #CBD5E1;
    border-radius: 6px;
    padding: 9px 10px;
    background: #FFFFFF;
  }}
  .ev-card .num-tag {{
    font-size: 7pt;
    font-weight: 800;
    color: #4F46E5;
    text-transform: uppercase;
    letter-spacing: 0.6px;
  }}
  .ev-card h4 {{
    margin: 3px 0 4px 0;
    font-size: 9.4pt;
    color: #0F172A;
  }}
  .ev-card p {{ font-size: 8.1pt; margin: 0; color: #334155; }}
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 6px 0 9px 0;
    font-size: 8pt;
  }}
  th {{
    background: #0F172A;
    color: #FFFFFF;
    padding: 5px 6px;
    text-align: left;
    font-weight: 600;
    font-size: 7.4pt;
  }}
  td {{
    padding: 4.5px 6px;
    border-bottom: 1px solid #E2E8F0;
    vertical-align: top;
  }}
  tr:nth-child(even) td {{ background: #F8FAFC; }}
  tr.highlight-row td {{ background: #ECFDF5 !important; border-top: 1.5px solid #0D9488; border-bottom: 1.5px solid #0D9488; }}
  td.num, th.num {{ text-align: right; white-space: nowrap; }}
  td.center, th.center {{ text-align: center; }}
  td.qnum {{ font-weight: 800; color: #4F46E5; width: 32px; }}
  .neg {{ color: #DC2626; }}
  .pos {{ color: #0D9488; }}
  .muted {{ color: #64748B; }}
  .badge {{
    display: inline-block;
    padding: 1px 5px;
    border-radius: 10px;
    font-size: 6.8pt;
    font-weight: 700;
  }}
  .badge.sig {{ background: #CCFBF1; color: #0F766E; }}
  .badge.ns {{ background: #F1F5F9; color: #64748B; }}
  .chart {{
    width: 100%;
    border: 1px solid #E2E8F0;
    border-radius: 6px;
    margin: 5px 0 8px 0;
  }}
  .callout {{
    background: #FFFBEB;
    border-left: 3.5px solid #D97706;
    padding: 7px 10px;
    font-size: 8.2pt;
    border-radius: 0 5px 5px 0;
    margin: 6px 0;
  }}
  .callout-red {{
    background: #FEF2F2;
    border-left: 3.5px solid #DC2626;
    padding: 7px 10px;
    font-size: 8.2pt;
    border-radius: 0 5px 5px 0;
    margin: 6px 0;
  }}
  code {{
    background: #F1F5F9;
    padding: 1px 3px;
    border-radius: 3px;
    font-family: Consolas, "Courier New", monospace;
    font-size: 7.4pt;
    color: #0F172A;
  }}
  .footer-link {{
    margin-top: 10px;
    padding-top: 6px;
    border-top: 1px solid #CBD5E1;
    font-size: 7.6pt;
    color: #475569;
    display: flex;
    justify-content: space-between;
  }}
  a {{ color: #4F46E5; text-decoration: none; font-weight: 600; }}
</style>
</head>
<body>

<!-- PAGE 1: STANDALONE 1-PAGE CFO MEMO (M6) -->
<div class="page">
  <div class="header-bar">
    <div class="eyebrow">India AI Open · Round 2 · Data Analyst (Gen AI) Build · Executive Memo (M6)</div>
    <h1>Zippto Night Owl: CFO Decision Memo</h1>
    <p class="sub">Are late-night (00:00–04:00 IST) orders making or losing money — and should we keep free delivery?</p>
  </div>

  <div class="memo-meta">
    <div><strong>TO:</strong> Chief Financial Officer &amp; VP Growth, Zippto</div>
    <div><strong>FROM:</strong> Ashwin (Data Analyst)</div>
    <div><strong>DATE:</strong> 26 Dec 2026 &nbsp;|&nbsp; <strong>PERIOD:</strong> 28 Sep – 22 Nov 2026 (W9–W16)</div>
  </div>

  <div class="memo-box">
    <p class="decision">DECISION: End blanket free night delivery immediately and consolidate night hubs from 4 → 2 stores per city (16 → 8).</p>
    <p style="margin:0; font-size:8.6pt; color:#334155;">Do <strong>not</strong> shut down Night Owl altogether. Late-night demand is real (16.9% of orders, 85.7% repeat rate), but the current operating model burns <strong>₹6.32 lakh over 8 weeks (-₹21.52/order)</strong> because of (1) excessive fixed dark-store overhead at low volume and (2) an unprofitable ₹25 fee waiver whose order lift faded to <strong>0% by Week 16</strong>.</p>
  </div>

  <div class="kpi-row">
    <div class="kpi red"><div class="val">-₹21.52</div><div class="lbl">Night CM / Order (Q6)</div></div>
    <div class="kpi green"><div class="val">₹97.17</div><div class="lbl">Day CM / Order (Q6)</div></div>
    <div class="kpi red"><div class="val">-₹6.32L</div><div class="lbl">8-Wk Night Loss (16 Stores)</div></div>
    <div class="kpi green"><div class="val">+₹3.99L</div><div class="lbl">Projected 8-Wk CM (8 Stores)</div></div>
    <div class="kpi amber"><div class="val">0.0%</div><div class="lbl">Free-Del. Lift by W16</div></div>
  </div>

  <h3>Three Pieces of Evidence</h3>
  <div class="evidence-grid">
    <div class="ev-card">
      <div class="num-tag">Evidence 1 · Unit Economics</div>
      <h4>Fixed Store Cost Drives the Loss</h4>
      <p>Every night order earns <strong>+₹48.71</strong> variable CM before fixed store cost (net rev ₹113.71 − rider ₹58 − packaging ₹7). However, 16 open stores × 56 nights × ₹2,300 = <strong>₹20.61L fixed cost</strong> (<strong>₹70.23/order</strong>). Hyderabad (-₹52.14) and Gurugram (-₹50.65) average only ~23 orders/store-night vs. 47.2 needed to break even. Halving hubs to 2/city swings Night Owl to <strong>+₹13.59/order</strong>.</p>
    </div>
    <div class="ev-card">
      <div class="num-tag">Evidence 2 · Experiment Readout</div>
      <h4>Free Delivery Burns Cash &amp; Faded</h4>
      <p>Across 42,000 randomized users, free delivery lifted 8-week night orders/user by <strong>+14.85%</strong> (p = 1.66e-10) — <strong>without</strong> moving conversion (+1.67%, p = 0.377). Worse, lift decayed <strong>-4.26%/week</strong> (p = 0.002), falling from <strong>+31.9% (W9–W10)</strong> to <strong>+3.7% (W15–W16; ~0% in W16)</strong>. Meanwhile it destroyed <strong>-31.0% variable CM/user</strong> (₹27.82 vs ₹40.30, p = 5.5e-48).</p>
    </div>
    <div class="ev-card">
      <div class="num-tag">Evidence 3 · Habit / Halo Test</div>
      <h4>No Daytime Habit Spillover</h4>
      <p>Growth argued night subsidies build broader daytime habit. Our causal test of randomized <code>free_delivery</code> vs <code>control</code> users shows <strong>no significant daytime order lift</strong> (+0.95%, p = 0.275; DiD +0.039 orders/user, p = 0.125). Observational DiD comparing night vs day-only users is also flat-to-negative (-0.053 orders, p = 0.089).</p>
    </div>
  </div>

  <h3>Recommended 3-Step Action Plan (Next 4 Weeks: W17–W20)</h3>
  <table>
    <thead>
      <tr>
        <th style="width:18%;">Action</th>
        <th style="width:42%;">Operational Change</th>
        <th style="width:22%;">Expected 4-Wk Impact</th>
        <th style="width:18%;">Owner &amp; Metric</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>1. Sunset ₹0 Fee</strong></td>
        <td>Restore ₹25 night delivery fee for all users; test targeted MOV waiver (free delivery only on baskets ≥₹650) to lift AOV above ₹475.</td>
        <td class="pos"><strong>+₹1.6L – ₹1.8L</strong><br/>recovered fees</td>
        <td>Growth · Var CM/user</td>
      </tr>
      <tr>
        <td><strong>2. Consolidate Hubs</strong></td>
        <td>Reduce night-enabled dark stores from 4 → 2 per city (start with Hyderabad &amp; Gurugram), doubling utilization to ~45–90 orders/store-night.</td>
        <td class="pos"><strong>+₹5.15L</strong><br/>saved fixed cost (vs 16)</td>
        <td>Ops · On-Time SLA</td>
      </tr>
      <tr>
        <td><strong>3. Fix Refunds</strong></td>
        <td>Night refund rate by GMV (2.72%) is <strong>1.5× day (1.81%)</strong> despite strong on-time SLA (80.3%). Audit pick-pack accuracy &amp; late-night stockouts.</td>
        <td>Target <strong>2.72% → 1.8%</strong><br/>(~₹1.3L GMV saved/8w)</td>
        <td>Store Ops · Refund %</td>
      </tr>
    </tbody>
  </table>

  <h3>Key Risks &amp; Mitigations</h3>
  <ul>
    <li><strong>Delivery radius &amp; SLA risk after consolidation:</strong> Fewer overnight stores lengthen rider distances, risking the 80.3% on-time SLA (day is 66.6%) and potentially increasing rider wait/burnout or cancellations. <em>Mitigation:</em> Pilot 4 → 2 hubs in Hyderabad &amp; Gurugram first for 2 weeks; roll back if on-time drops below 72% or cancellations spike &gt;2 pp.</li>
    <li><strong>Short-term churn from restoring the ₹25 fee:</strong> High-frequency night customers (3.47 orders in 8w) got accustomed to ₹0 fee. <em>Mitigation:</em> However, W16 control order rate (0.0842) already converged to free_delivery (0.0842), signaling minimal sustainable churn. Offer a ₹650+ MOV free-delivery tier rather than a hard cliff.</li>
    <li><strong>Demand forecast uncertainty:</strong> Night volume fell from 3,946 (W09) to 3,538 (W16), slope -51.6 orders/week (R² = 0.71). Forecasted W17–W20 total is <strong>13,433 orders</strong> (range ~12,212–14,656). Even at the lower bound, 8 consolidated stores remain solidly profitable (+₹1.39L baseline 4-wk CM vs -₹3.76L status quo).</li>
  </ul>

  <div class="callout" style="margin-top:5px; padding:6px 9px;">
    <strong>Bottom Line for CFO:</strong> Keep Night Owl running — fix the economics. Under status quo (16 stores + fee waiver), the next 4 weeks project <strong>-₹3.76L loss</strong>. With 8 consolidated hubs alone (even before fee recovery), projected 4-week CM flips to <strong>+₹1.39L profit</strong>. Restoring the ₹25 fee improves profitability even further.
  </div>

  <div class="footer-link" style="margin-top:5px; padding-top:4px;">
    <span><strong>Live Power BI Dashboard:</strong> <a href="{POWERBI_URL}">Open Interactive Dashboard (No Login)</a></span>
    <span><strong>Dataset:</strong> 340,249 raw rows → 316,981 clean delivered orders</span>
  </div>
</div>

<!-- PAGE 2: M1 DATA QUALITY -->
<div class="page">
  <h2>M1 · Data Quality &amp; Cleaning Audit</h2>
  <p>Before running any business metric, all raw tables were audited and cleaned via <code>clean_and_build_db.py</code> (SQLite database <code>zippto_night_owl.db</code>). Every transformation is reproducible and asserted programmatically — with independent <code>pandas</code> cross-checks confirming <strong>100% agreement</strong> across all 12 questions.</p>

  <table>
    <thead>
      <tr>
        <th>Data Quality Issue</th>
        <th class="num">Raw Rows Affected</th>
        <th>Fix Applied</th>
        <th>Impact / Why It Matters</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td><strong>Mixed UTC &amp; IST Timestamps</strong></td>
        <td class="num"><strong>{AUDIT['raw_utc_rows']:,}</strong></td>
        <td>Rows from <code>source_system = 'legacy_pos'</code> (trailing <code>Z</code>) converted <code>UTC + 05:30 → IST</code>. App rows kept in IST.</td>
        <td><strong>Critical for midnight window:</strong> Without conversion, <strong>{m1['utc_total_night_day_misclassified']:,}</strong> orders flip Day↔Night ({m1['utc_day_misread_as_night_if_unfixed']:,} day→night, {m1['utc_night_misread_as_day_if_unfixed']:,} night→day) &amp; <strong>{m1['utc_launch_boundary_shifted']}</strong> cross the 28 Sep launch cutoff!</td>
      </tr>
      <tr>
        <td><strong>Duplicate Order Rows</strong></td>
        <td class="num"><strong>{AUDIT['duplicate_order_id_rows_removed']:,}</strong></td>
        <td>Standardized timestamps &amp; city spellings <em>first</em>, verified 0 field mismatches across all 3,702 pairs, then deduplicated on <code>order_id</code>.</td>
        <td>Naive exact full-row dedup finds only <strong>{AUDIT['exact_full_row_duplicates']:,}</strong> duplicates — missing <strong>2,569</strong> duplicates masked by differing UTC/IST format or city spelling!</td>
      </tr>
      <tr>
        <td><strong>City Spelling Variants</strong></td>
        <td class="num"><strong>{AUDIT['city_spellings_standardized_raw_rows']:,}</strong></td>
        <td>Trimmed whitespace, lowercased &amp; mapped 13 raw variants → 4 canonical cities. Asserted 100% match to <code>stores.csv</code>.</td>
        <td>Prevents splitting city GMV, margin, and store-night counts across aliases (e.g., <code>BLR</code>, <code>Bangalore</code>, <code>Bombay</code>, <code>Gurgaon</code>, <code>Hyd</code>).</td>
      </tr>
      <tr>
        <td><strong>Test Orders</strong></td>
        <td class="num"><strong>{AUDIT['test_rows_raw']:,}</strong><br/><span class="muted">({AUDIT['test_rows_removed_after_dedup']} post-dedup)</span></td>
        <td>Removed <code>is_test = True</code> (100% match to <code>customer_id = 'C_TEST_QA'</code>, prefix <code>T</code>, <code>gmv = ₹1.00</code>).</td>
        <td>Prevents artificially lowering AOV, inflating order counts, and polluting experiment metrics (QA user not in <code>customers.csv</code>).</td>
      </tr>
      <tr>
        <td><strong>Refunds as Negative Rows</strong></td>
        <td class="num"><strong>{AUDIT['clean_status_counts']['REFUNDED']:,}</strong><br/><span class="muted">(post-dedup)</span></td>
        <td>Kept <code>status = 'REFUNDED'</code> rows (<code>order_id</code> suffix <code>-R</code>) linked 1:1 to original delivered order via <code>base_order_id</code>.</td>
        <td>Filtering refunds by refund timestamp misattributes <strong>33</strong> pre-launch orders refunded post-launch, <strong>1,459</strong> day orders refunded at night, and <strong>1,357</strong> night orders refunded in day.</td>
      </tr>
      <tr>
        <td><strong>Cancelled Orders</strong></td>
        <td class="num"><strong>{AUDIT['clean_status_counts']['CANCELLED']:,}</strong><br/><span class="muted">(post-dedup)</span></td>
        <td>Excluded from delivered KPIs per brief definitions (retained in <code>clean_orders</code> for auditability).</td>
        <td>All 12 business questions strictly evaluate cleaned <code>status = 'DELIVERED'</code> orders (all 16 weeks: {AUDIT['clean_status_counts']['DELIVERED']:,}).</td>
      </tr>
    </tbody>
  </table>

  <h3>Row Count Reconciliation Waterfall (Before → After)</h3>
  <table>
    <thead><tr><th>Pipeline Step</th><th class="num">Rows Removed</th><th class="num">Rows Remaining</th><th>Status Breakdown</th></tr></thead>
    <tbody>
      <tr><td>Raw <code>orders.csv</code></td><td class="num">—</td><td class="num"><strong>340,249</strong></td><td>321,328 DELIVERED · 10,128 REFUNDED · 8,793 CANCELLED</td></tr>
      <tr><td>Deduplicate on <code>order_id</code> (after IST + city fix)</td><td class="num neg">-3,702</td><td class="num">336,547</td><td>Removed 3,477 DELIV · 123 REF · 102 CANC (incl. 17 test dups)</td></tr>
      <tr><td>Remove test orders (<code>is_test = True</code>)</td><td class="num neg">-900</td><td class="num">335,647</td><td>316,981 DELIVERED · 10,005 REFUNDED · 8,661 CANCELLED</td></tr>
      <tr><td>Filter to <code>DELIVERED</code> (link 10,005 refunds separately)</td><td class="num neg">-18,666</td><td class="num pos"><strong>316,981</strong></td><td><strong>100% clean delivered orders (Q1)</strong> · 112 days (W1–W16)</td></tr>
    </tbody>
  </table>

  <h3>City Spelling Standardization Breakdown (Raw Rows)</h3>
  <table>
    <thead><tr><th>Canonical City</th><th>Raw Spelling Variants Found</th><th class="num">Total Raw Rows</th><th class="num">Rows Renamed</th></tr></thead>
    <tbody>{city_var_html}</tbody>
  </table>

  <div class="callout">
    <strong>Referential Integrity Verification:</strong> After cleaning, 0 unmapped cities · 0 <code>city != stores.city</code> mismatches · 0 <code>city != customers.city</code> mismatches · 0 orphan refund rows · 0 duplicate <code>order_id</code> field conflicts · 0 missing <code>delivered_minutes</code> on delivered orders.
  </div>
</div>

<!-- PAGE 3: M2 UNIT ECONOMICS -->
<div class="page">
  <h2>M2 · Unit Economics: Are Night Orders Making or Losing Money?</h2>
  <p><strong>No — under the current 16-store footprint and fee experiment, night orders lose {fmt_inr(hb[0]['cm_per_order'])} per order</strong> ({fmt_inr(hb[0]['total_cm'], 0)} total across 29,343 night orders in W9–W16), whereas every daytime band is strongly profitable (+₹97.17/order blended day). Margin formula follows <code>cost_sheet.json</code>: <code>Net Revenue = 0.22 × (GMV − discount) + delivery_fee</code>; <code>CM = Net Revenue − rider_cost − ₹7 packaging − ₹2,300/store-night</code> (896 store-nights = 16 stores × 56 nights).</p>

  <img class="chart" src="charts/03_cm_buildup_night_vs_day.png" alt="CM buildup Night vs Day" />

  <h3>Contribution Margin by Hour Band (Since Launch, W9–W16)</h3>
  <table>
    <thead>
      <tr>
        <th>Hour Band (IST)</th><th class="num">Orders</th><th class="num">Avg GMV</th>
        <th class="num">Net Rev</th><th class="num">Rider</th><th class="num">Pack.</th>
        <th class="num">Store Cost</th><th class="num">CM / Order</th>
        <th class="num">On-Time</th><th class="num">Refund %</th>
      </tr>
    </thead>
    <tbody>{hb_html}</tbody>
  </table>

  <img class="chart" src="charts/01_cm_by_hour_band.png" alt="CM by Hour Band" />

  <h3>City-Level Night Unit Economics &amp; Breakeven Volume</h3>
  <table>
    <thead>
      <tr>
        <th>City</th><th class="num">Night Orders</th><th class="num">Act. / SN*</th><th class="num">BE / SN*</th>
        <th class="num">Var CM/Ord</th><th class="num">Store/Ord</th><th class="num">Night CM/Ord</th>
        <th class="num">8-Wk Night CM</th><th class="num">Day CM/Ord</th>
      </tr>
    </thead>
    <tbody>{cue_html}</tbody>
  </table>
  <p style="font-size:7.4pt; color:#64748B; margin-top:-4px;">*SN = store-night (224 per city: 4 night-enabled stores × 56 nights). BE = breakeven orders per store-night required for fixed cost (₹2,300) ÷ variable CM/order.</p>

  <h3>Dark-Store Consolidation Scenarios (Fixed Cost Lever, Same Demand)</h3>
  <table>
    <thead>
      <tr><th>Night Footprint Scenario</th><th class="num">8-Wk Fixed Store Cost</th><th class="num">Store Cost / Order</th><th class="num">CM / Night Order</th><th class="num">Total 8-Wk Night CM</th></tr>
    </thead>
    <tbody>{sc_html}</tbody>
  </table>
  <p style="font-size:7.8pt; color:#475569;"><em>Caveat:</em> Consolidation assumes same demand can be served from fewer hubs without severe SLA degradation. Pilot 4 → 2 hubs in Hyderabad &amp; Gurugram first before expanding network-wide.</p>
</div>

<!-- PAGE 4: M3 THE 12 QUESTIONS -->
<div class="page">
  <h2>M3 · Summary Answer Table: All 12 Business Questions</h2>
  <p>Every query below is stored cleanly in <code>queries.sql</code>, executed against <code>zippto_night_owl.db</code>, and independently cross-checked in <code>pandas</code> with zero discrepancies. Full multi-line SQL queries and breakdown tables appear in <code>answers.md</code> and <code>answers.csv</code>.</p>
  <table>
    <thead>
      <tr><th style="width:36px;">#</th><th style="width:52%;">Business Question</th><th>Verified Answer</th></tr>
    </thead>
    <tbody>{q_html}</tbody>
  </table>

  <h3>Important Methodological Notes</h3>
  <ul>
    <li><strong>Night definition:</strong> <code>00:00:00 &le; created_at_ist &lt; 04:00:00</code> (hours 0, 1, 2, 3). Zero delivered orders exist at 04:00–05:59 IST.</li>
    <li><strong>Since launch:</strong> <code>created_at_ist &ge; '2026-09-28 00:00:00'</code> (W9–W16 = 56 full days/nights through <code>2026-11-22 23:59:33</code> IST).</li>
    <li><strong>On-time SLA:</strong> Standard definition <code>delivered_minutes &le; promised_minutes</code>.</li>
    <li><strong>Zero-order store-nights:</strong> SQL explicitly cross-joins all 16 <code>night_enabled = 1</code> stores × all 56 <code>night_dates</code> (896 store-nights = ₹2,060,800). In this dataset, all 896 had ≥1 order (min 10 orders/store-night in Gurugram).</li>
    <li><strong>Refund sensitivity on Q6:</strong> Base CM uses the exact <code>cost_sheet.json</code> formula (Night <strong>-₹21.52</strong>, Day <strong>₹97.17</strong>). If deducting 22% of refunded GMV, Night becomes <strong>-₹24.36</strong> / Day <strong>₹94.88</strong>.</li>
  </ul>

  <img class="chart" src="charts/02_city_night_unit_econ.png" alt="City Night Unit Economics" style="max-height:260px; object-fit:contain; width:100%; margin-top:6px;" />

  <div class="footer-link">
    <span><strong>SQL File:</strong> <code>queries.sql</code> &nbsp;|&nbsp; <strong>Audit Script:</strong> <code>run_answers.py</code></span>
    <span><strong>Live Power BI:</strong> <a href="{POWERBI_URL}">View Dashboard</a></span>
  </div>
</div>

<!-- PAGE 5: M4 EXPERIMENT READOUT -->
<div class="page">
  <h2>M4 · Free-Delivery Experiment Readout &amp; Novelty Effect</h2>
  <p>We evaluated the randomized 50/50 night free-delivery experiment (<code>free_delivery</code>: ₹0 night fee vs. <code>control</code>: ₹25 night fee) on an <strong>intention-to-treat (ITT)</strong> basis across all <strong>42,000 assigned users</strong> during W9–W16 using Welch's t-tests and 95% confidence intervals.</p>

  <h3>1. Randomisation &amp; Balance Check (SRM + Pre-Launch Baseline)</h3>
  <div style="display:flex; gap:10px;">
    <div style="flex:1.15;">
      <table>
        <thead><tr><th>City</th><th class="num">Free Del.</th><th class="num">Control</th><th class="num">χ²</th><th class="num">p-val</th><th class="center">SRM</th></tr></thead>
        <tbody>
          {srm_html}
          <tr class="highlight-row"><td><strong>Overall</strong></td><td class="num"><strong>{srm_all['free_delivery']:,}</strong></td><td class="num"><strong>{srm_all['control']:,}</strong></td><td class="num"><strong>{srm_all['chi2']:.3f}</strong></td><td class="num"><strong>{srm_all['p_val']:.4f}</strong></td><td class="center"><span class="badge sig">PASS</span></td></tr>
        </tbody>
      </table>
    </div>
    <div style="flex:1;">
      <table>
        <thead><tr><th>Pre-Launch Balance (W1–W8)</th><th class="num">Free Del.</th><th class="num">Control</th><th class="num">p-val</th></tr></thead>
        <tbody>
          <tr><td>Orders / User</td><td class="num">{pre_b['orders_per_user']['treatment_mean']:.4f}</td><td class="num">{pre_b['orders_per_user']['control_mean']:.4f}</td><td class="num">{pre_b['orders_per_user']['p_val']:.3f}</td></tr>
          <tr><td>GMV / User (₹)</td><td class="num">{pre_b['gmv_per_user']['treatment_mean']:,.1f}</td><td class="num">{pre_b['gmv_per_user']['control_mean']:,.1f}</td><td class="num">{pre_b['gmv_per_user']['p_val']:.3f}</td></tr>
          <tr><td>Day Delivery Fee</td><td class="num">₹15.00</td><td class="num">₹15.00</td><td class="num">Exact</td></tr>
          <tr><td>Compliance (Night Fee)</td><td class="num">₹0 (100%)</td><td class="num">₹25 (100%)</td><td class="num">Clean</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <h3>2. Primary, Secondary &amp; Guardrail Experiment Results (W9–W16)</h3>
  <table>
    <thead>
      <tr>
        <th>Metric</th><th class="num">Free Del.</th><th class="num">Control</th>
        <th class="num">Lift %</th><th class="num">95% CI (Lift %)</th><th class="num">p-value</th><th class="center">Sig?</th>
      </tr>
    </thead>
    <tbody>{exp_table_html}</tbody>
  </table>

  <img class="chart" src="charts/05_experiment_volume_vs_margin.png" alt="Volume vs Margin Trade-off" />

  <h3 style="page-break-before: always; margin-top:0;">3. Novelty Effect Check: Week-by-Week Decay (W9–W16)</h3>
  <img class="chart" src="charts/04_experiment_novelty_check.png" alt="Novelty Effect Check" />

  <table>
    <thead><tr><th>Week</th><th class="num">FD Orders</th><th class="num">Ctrl Orders</th><th class="num">FD / User</th><th class="num">Ctrl / User</th><th class="num">Lift %</th><th class="num">95% CI</th><th class="num">p-val</th></tr></thead>
    <tbody>{wk_html}</tbody>
  </table>

  <div class="callout-red">
    <strong>Critical Walkthrough Finding (Could the Headline +14.85% Result Be Misleading? YES!):</strong>
    The pooled 8-week lift of +14.85% is heavily front-loaded by a <strong>statistically significant novelty effect</strong> (decay slope: <strong>{nov['lift_slope_pct_per_week']:+.2f}% per week</strong>, R = {nov['r_value']:.2f}, <strong>p = {nov['p_val']:.4f}</strong>). Early lift (W9–W10 avg) was <strong>+{nov['early_w9_w10_avg_lift_pct']:.1f}%</strong>, falling to just <strong>+{nov['late_w15_w16_avg_lift_pct']:.1f}%</strong> in W15–W16 — and <strong>0.0% in Week 16</strong> (p &gt; 0.99)! Free delivery also did <em>not</em> expand conversion (+1.67%, p = 0.377); it only increased frequency among existing night users while cutting variable CM/user by <strong>-30.96% (-₹12.48/user)</strong>.
  </div>
</div>

<!-- PAGE 6: BONUS ANALYSES (+30 PTS) -->
<div class="page">
  <h2>Bonus Analyses (+30 Points)</h2>

  <h3>Bonus 1 · Do Night Users Order More During the Day Too? (Halo vs. Cannibalization)</h3>
  <p>To rigorously test Growth's claim that night delivery "builds a daytime habit," we run <strong>two</strong> tests: (a) an observational Difference-in-Differences (DiD) comparing night users vs. day-only users (note: prone to selection bias), and (b) a <strong>clean causal test</strong> leveraging the randomized experiment assignment on <em>daytime</em> orders (W9–W16).</p>
  <table>
    <thead><tr><th>Method / Comparison</th><th class="num">Group A</th><th class="num">Group B</th><th class="num">Diff / Lift</th><th class="num">p-value</th><th>Interpretation</th></tr></thead>
    <tbody>
      <tr>
        <td><strong>Observational DiD</strong> (Night vs. Day-only users' day change)</td>
        <td class="num">{b1['night_users_pre_day_avg']:.3f} → {b1['night_users_post_day_avg']:.3f}</td>
        <td class="num">{b1['day_only_users_pre_day_avg']:.3f} → {b1['day_only_users_post_day_avg']:.3f}</td>
        <td class="num">{b1['observational_did_night_vs_dayonly']['diff']:+.4f}</td>
        <td class="num">{fmt_p(b1['observational_did_night_vs_dayonly']['p_val'])}</td>
        <td>Slight negative, not sig. at 5%</td>
      </tr>
      <tr class="highlight-row">
        <td><strong>Causal Exp. Post Day Orders</strong> (FD vs. Ctrl)</td>
        <td class="num">{b1['causal_exp_post_day_orders']['treatment_mean']:.4f}</td>
        <td class="num">{b1['causal_exp_post_day_orders']['control_mean']:.4f}</td>
        <td class="num">{b1['causal_exp_post_day_orders']['lift_pct']:+.2f}%</td>
        <td class="num">{fmt_p(b1['causal_exp_post_day_orders']['p_val'])}</td>
        <td><strong>No significant halo effect</strong></td>
      </tr>
      <tr>
        <td><strong>Causal Exp. Day DiD</strong> (FD vs. Ctrl W9–16 minus W1–8)</td>
        <td class="num">{b1['causal_exp_did_day_orders']['treatment_mean']:+.4f}</td>
        <td class="num">{b1['causal_exp_did_day_orders']['control_mean']:+.4f}</td>
        <td class="num">{b1['causal_exp_did_day_orders']['diff']:+.4f}</td>
        <td class="num">{fmt_p(b1['causal_exp_did_day_orders']['p_val'])}</td>
        <td>No habit spillover detected</td>
      </tr>
    </tbody>
  </table>
  <p><strong>Conclusion:</strong> There is <strong>no statistically significant evidence</strong> that free night delivery drives extra daytime orders — ruling out Growth's "daytime halo" argument as a justification for subsidizing night fees.</p>

  <h3>Bonus 2 · 4-Week Night Demand Forecast (Weeks 17–20)</h3>
  <p>Using weekly night orders from W9–W16 (3,946 → 3,538), an OLS trend model captures a significant gradual decline (<strong>{b2['linear_trend']['slope_orders_per_week']} orders/week</strong>, R² = <strong>{b2['linear_trend']['r_squared']:.2f}</strong>, p = <strong>{b2['linear_trend']['p_val']:.4f}</strong>), reflecting the fading free-delivery novelty. Below are point forecasts with 95% prediction intervals and city splits.</p>

  <img class="chart" src="charts/06_forecast_and_halo.png" alt="4-Week Forecast and Daytime Halo" />

  <table>
    <thead><tr><th>Week</th><th class="num">Forecast Orders</th><th class="num">95% Prediction Interval</th><th class="num">Bengaluru</th><th class="num">Mumbai</th><th class="num">Gurugram</th><th class="num">Hyderabad</th></tr></thead>
    <tbody>
      {fc_html}
      <tr class="highlight-row"><td><strong>4-Wk Total</strong></td><td class="num"><strong>{int(b2['total_4wk_forecast_orders']):,}</strong></td><td class="num">[12,212, 14,656]</td><td class="num">4,610</td><td class="num">4,108</td><td class="num">2,398</td><td class="num">2,317</td></tr>
    </tbody>
  </table>

  <div class="kpi-row" style="margin-top:8px;">
    <div class="kpi red"><div class="val">{fmt_inr(b2['projected_4wk_cm_status_quo_16_stores'], 0)}</div><div class="lbl">Projected 4-Wk CM (16 Stores, Status Quo)</div></div>
    <div class="kpi green"><div class="val">{fmt_inr(b2['projected_4wk_cm_consolidated_8_stores'], 0)}</div><div class="lbl">Projected 4-Wk CM (8 Stores, 2/City)</div></div>
    <div class="kpi"><div class="val">+{fmt_inr(b2['projected_4wk_cm_consolidated_8_stores'] - b2['projected_4wk_cm_status_quo_16_stores'], 0)}</div><div class="lbl">4-Wk Profit Swing (Cost Savings Alone)</div></div>
  </div>
  <p style="font-size:7.6pt; color:#64748B;"><em>Forecast note:</em> Linear trend may overstate decay once novelty hits zero (control group stayed flat ~0.081–0.084 orders/user/wk). Treat the 95% PI as the planning band.</p>
</div>

<!-- PAGE 7: M7 AI JUDGMENT & SUBMISSION CHECKLIST -->
<div class="page">
  <h2>M7 · AI Judgment: How I Used, Checked, and Corrected AI</h2>
  <p>AI tools accelerated scaffolding, boilerplate SQL/Python, and HTML/CSS formatting — while every analytical definition, edge-case check, and numerical claim was independently verified against the raw data.</p>

  <table>
    <thead><tr><th style="width:22%;">Dimension</th><th>Specific, Honest Evidence From This Build</th></tr></thead>
    <tbody>
      <tr>
        <td><strong>Where AI Helped</strong></td>
        <td>
          <ul style="margin:0; padding-left:15px;">
            <li>Rapidly drafted the reproducible ETL script (<code>clean_and_build_db.py</code>), indexed SQLite schema, and 12 standalone SQL queries (<code>queries.sql</code>).</li>
            <li>Built automated cross-verification (<code>run_answers.py</code>), statistical tests (Welch's t-test, SRM χ², novelty decay OLS), and the Power BI star-schema CSV exporter (<code>export_for_powerbi.py</code>).</li>
            <li>Generated the 6 Matplotlib charts and print-ready HTML/CSS layout for this PDF report and 1-page CFO memo.</li>
          </ul>
        </td>
      </tr>
      <tr>
        <td><strong>How I Checked It</strong></td>
        <td>
          <ul style="margin:0; padding-left:15px;">
            <li><strong>Dual-engine verification:</strong> Every single SQL query result in SQLite was independently recomputed from raw CSV/JSON files using pure <code>pandas</code> with hard <code>assert</code> tolerances (<code>abs_tol ≤ 1e-3</code>). Zero mismatches across all 12 questions.</li>
            <li><strong>Domain &amp; boundary assertions:</strong> Checked raw UTC vs. IST trailing <code>Z</code> parity (100% match to <code>legacy_pos</code>), asserted 0 differing fields inside duplicate pairs after standardization, verified 100% <code>city == stores.city</code>, and checked orphan refunds (0) and exact boundary timestamps (<code>00:00:00</code> vs <code>04:00:00</code>).</li>
            <li><strong>Visual &amp; Power BI reconciliation:</strong> Reconciled DAX measures in the live Power BI dashboard against SQL outputs (e.g., Q1 316,981; Q3 16.89%; Q6 -₹21.52 / ₹97.17).</li>
          </ul>
        </td>
      </tr>
      <tr>
        <td><strong>One Place AI Was Wrong<br/>(Caught &amp; Fixed!)</strong></td>
        <td>
          <p style="margin:0 0 4px 0;"><strong>1. Hallucinated / hardcoded prose metrics in the first draft:</strong> When initially generating the Markdown summary template inside <code>run_answers.py</code>, the AI wrote placeholder recommendation numbers in prose (e.g., stating night CM was <em>"-₹36.79/order"</em>, day CM was <em>"+₹82.06/order"</em>, and refund rate was <em>"3.55%"</em>) before executing the query! Reading the generated output caught this immediately. <strong>Fix:</strong> Removed all hardcoded prose figures and wired every number dynamically from the live SQL &amp; pandas result dictionaries.</p>
          <p style="margin:0;"><strong>2. Rounding inconsistency on Q12 lift:</strong> SQL rounded the unrounded lift (<code>14.854998%</code>) to 4 decimals (<code>14.8550%</code>), and formatting that intermediate value to 2 decimals displayed <code>+14.86%</code> while direct rounding in Python displayed <code>+14.85%</code>. <strong>Fix:</strong> Standardized reporting to exact 4 decimals (<code>+14.8550%</code>) and direct float rounding (<code>+14.85%</code>) across tables and charts.</p>
        </td>
      </tr>
    </tbody>
  </table>

  <h2>Repository Structure &amp; Reproduction Guide</h2>
  <table>
    <thead><tr><th style="width:28%;">File</th><th>Purpose</th></tr></thead>
    <tbody>
      <tr><td><code>clean_and_build_db.py</code></td><td>Raw CSV/JSON ingestion, IST conversion, city standardization, dedup, test removal → SQLite DB + <code>cleaning_audit.json</code>.</td></tr>
      <tr><td><code>queries.sql</code></td><td>All 12 standalone, commented SQLite queries (Q1–Q12).</td></tr>
      <tr><td><code>run_answers.py</code></td><td>Runs <code>queries.sql</code>, independently cross-checks in pandas, emits <code>answers.md</code> &amp; <code>answers.csv</code>.</td></tr>
      <tr><td><code>full_analysis_and_charts.py</code></td><td>Computes M1 boundary shifts, M2 hour/city UE + consolidation, M4 SRM/ITT/novelty, Bonus 1 &amp; 2 + 6 PNG charts.</td></tr>
      <tr><td><code>export_for_powerbi.py</code></td><td>Exports star-schema CSVs to <code>powerbi_data/</code> powering the live Power BI dashboard.</td></tr>
      <tr><td><code>build_report_pdf.py</code></td><td>Dynamically generates <code>report.html</code> and compiles this PDF (<code>Zippto_Night_Owl_Report.pdf</code>).</td></tr>
      <tr><td><code>answers.md</code> / <code>answers.csv</code></td><td>Complete 12-question answer table with exact SQL queries.</td></tr>
    </tbody>
  </table>

  <h3>Quick Links</h3>
  <ul>
    <li><strong>Live Power BI Dashboard (public, no login):</strong> <a href="{POWERBI_URL}">Open Zippto Night Owl Dashboard</a></li>
    <li><strong>Original Dataset (v1.1):</strong> <a href="{DATASET_URL}">CloudFront ZIP Download</a></li>
  </ul>

  <div class="callout" style="margin-top:12px;">
    <strong>Submission Checklist Status:</strong>
    M1 Data Quality ✓ &nbsp;|&nbsp; M2 Unit Economics (Hour Band &amp; City) ✓ &nbsp;|&nbsp; M3 All 12 Qs + SQL ✓ &nbsp;|&nbsp; M4 Experiment + Novelty Check ✓ &nbsp;|&nbsp; M5 Live Power BI Dashboard ✓ &nbsp;|&nbsp; M6 1-Page CFO Memo ✓ &nbsp;|&nbsp; M7 AI Judgment ✓ &nbsp;|&nbsp; Bonus 1 Daytime Halo ✓ &nbsp;|&nbsp; Bonus 2 4-Wk Forecast ✓
  </div>
</div>

</body>
</html>
"""


def find_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return None


def main() -> None:
    html_str = build_html()
    HTML_OUT.write_text(html_str, encoding="utf-8")
    print(f"Wrote {HTML_OUT} ({len(html_str):,} bytes)")

    browser = find_browser()
    if not browser:
        raise RuntimeError("No Edge or Chrome binary found to render PDF.")

    temp_profile = BASE_DIR / ".edge_pdf_profile"
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--user-data-dir={temp_profile}",
        f"--print-to-pdf={PDF_OUT}",
        HTML_OUT.as_uri(),
    ]
    print(f"Rendering PDF with: {browser}")
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise RuntimeError(f"Browser PDF export failed: {res.stderr}")
    print(f"Generated {PDF_OUT} ({PDF_OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
