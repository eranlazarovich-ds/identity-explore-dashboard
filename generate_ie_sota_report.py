#!/usr/bin/env python3
"""
Generate Identity Explore SOTA Report — REAL DATA ONLY.
Fetches from Snowflake, embeds in single HTML with Chart.js. No sample/mock data.
"""
from __future__ import annotations

import json
import os
import sys

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SQL_DIR = os.path.join(SCRIPT_DIR, "sql", "identity_explore")
OUT_HTML = os.path.join(SCRIPT_DIR, "sql", "identity_explore", "identity_explore_sota_report.html")


def get_conn(secrets: dict | None = None):
    sys.path.insert(0, SCRIPT_DIR)
    try:
        from run_snowflake_queries import get_conn as _get_conn
        return _get_conn(secrets=secrets)
    except Exception:
        return None


def run_sql(conn, filepath: str) -> list[dict] | None:
    """Run SQL file, return list of dicts (lowercase keys)."""
    path = os.path.join(SQL_DIR, filepath) if not os.path.isabs(filepath) else filepath
    if not os.path.isfile(path):
        return None
    with open(path) as f:
        sql = f.read()
    sql = sql.strip().rstrip(";")
    if sql.startswith("/*") and "*/" in sql:
        sql = sql.split("*/", 1)[1].strip().rstrip(";")
    cur = conn.cursor()
    try:
        cur.execute(sql)
        cols = [str(d[0]).lower() if d[0] else "" for d in (cur.description or [])]
        rows = cur.fetchall() or []
        return [dict(zip(cols, r)) for r in rows]
    except Exception as e:
        print(f"Query failed {filepath}: {e}", file=sys.stderr)
        return None
    finally:
        cur.close()


def fetch_all_data(conn) -> dict:
    """Fetch all 4 chart datasets. Raises if any query fails (no sample fallback)."""
    data = {}
    for key, filename in [
        ("page_views", "page_viewed_unbucketed.sql"),
        ("blocking", "blocking_unbucketed.sql"),
        ("unblock", "unblock_unbucketed.sql"),
        ("gold", "gold_number_unbucketed.sql"),
    ]:
        rows = run_sql(conn, filename)
        if rows is None:
            raise RuntimeError(f"Snowflake query failed: {filename}. Cannot generate report without real data.")
        data[key] = rows
    return data


def to_chart_data(rows: list[dict], x_col: str, y_col: str, max_bars: int = 51) -> tuple[list[str], list[float]]:
    """Convert query rows to Chart.js format. Preserve full 0..50+ distribution (no collapse)."""
    labels = []
    values = []
    for r in rows:
        x = str(r.get(x_col, ""))
        y = float(r.get(y_col, 0) or 0)
        labels.append(x)
        values.append(y)
    return labels, values


def to_gold_chart_data(rows: list[dict], max_bars: int = 51) -> tuple[list[str], list[float]]:
    """Gold curve: page_views_count -> pct_accounts_with_block. Use 0 for null (no accounts)."""
    labels = []
    values = []
    for r in rows:
        x = str(r.get("page_views_count", ""))
        pct = r.get("pct_accounts_with_block")
        labels.append(x)
        values.append(float(pct) if pct is not None else 0.0)
    return labels, values


def to_gold_chart_data_capped(
    rows: list[dict], cap_at: int = 15
) -> tuple[list[str], list[float]]:
    """Gold curve capped at cap_at. Aggregate >= cap_at into single '15+' bucket to smooth volatility."""
    labels = []
    values = []
    sum_accounts = 0.0
    sum_with_block = 0.0
    for r in rows:
        x_raw = r.get("page_views_count", "")
        try:
            x_val = int(x_raw) if x_raw != "50+" else 50
        except (ValueError, TypeError):
            x_val = 0
        account_count = float(r.get("account_count", 0) or 0)
        with_block = float(r.get("accounts_with_at_least_one_block", 0) or 0)
        if x_val < cap_at:
            labels.append(str(x_raw))
            pct = r.get("pct_accounts_with_block")
            values.append(float(pct) if pct is not None else 0.0)
        else:
            sum_accounts += account_count
            sum_with_block += with_block
    if sum_accounts > 0:
        labels.append(f"{cap_at}+")
        values.append(round(100.0 * sum_with_block / sum_accounts, 2))
    elif not labels:
        labels = ["0"]
        values = [0.0]
    return labels, values


def get_demo_data() -> dict:
    """Return synthetic demo data for sharable dashboard when Snowflake is unavailable."""
    # Page views: 0..49, 50+ — realistic long-tail
    pv = []
    for i in range(50):
        cnt = int(1400 - i * 55 + (i ** 1.4) * 6) if i < 20 else max(30, int(400 - i * 5))
        pv.append({"page_views_count": str(i), "account_count": cnt})
    pv.append({"page_views_count": "50+", "account_count": 45})
    # Blocking: 0 dominant, few 1–5
    bl = [{"block_actions_count": "0", "account_count": 2800}]
    bl += [{"block_actions_count": str(i), "account_count": int(180 - i * 25)} for i in range(1, 6)]
    bl += [{"block_actions_count": "50+", "account_count": 12}]
    # Unblock: similar shape, rarer
    ub = [{"unblock_actions_count": "0", "account_count": 3100}]
    ub += [{"unblock_actions_count": str(i), "account_count": int(80 - i * 12)} for i in range(1, 6)]
    ub += [{"unblock_actions_count": "50+", "account_count": 5}]
    # Gold: % with block by page views — jump then plateau around 5 (0..50 for capping)
    gold = []
    for i in range(51):
        pct = min(95, 8 + i * 5 + (i ** 2) * 0.2) if i > 0 else 3
        cnt = max(20, 150 - i * 4)
        gold.append({
            "page_views_count": "50+" if i == 50 else str(i),
            "account_count": cnt,
            "accounts_with_at_least_one_block": int(cnt * pct / 100),
            "pct_accounts_with_block": round(pct, 2),
        })
    return {"page_views": pv, "blocking": bl, "unblock": ub, "gold": gold}


def compute_baseline_pct(rows: list[dict], threshold: int = 5) -> float | None:
    """Compute % of active accounts that reach >= threshold page views. Returns None if no data."""
    total = 0.0
    activated = 0.0
    for r in rows:
        x_raw = str(r.get("page_views_count", ""))
        try:
            x_val = int(x_raw) if x_raw != "50+" else 50
        except (ValueError, TypeError):
            x_val = 0
        count = float(r.get("account_count", 0) or 0)
        total += count
        if x_val >= threshold:
            activated += count
    if total <= 0:
        return None
    return round(100.0 * activated / total, 1)


def _read_sql(name: str) -> str:
    path = os.path.join(SQL_DIR, name)
    if not os.path.isfile(path):
        return f"-- {name} not found"
    with open(path) as f:
        return f.read().strip().replace("<", "&lt;").replace(">", "&gt;")


def build_html(data: dict) -> str:
    """Build single HTML with embedded data and Chart.js."""
    pv_labels, pv_values = to_chart_data(
        data["page_views"], "page_views_count", "account_count"
    )
    bl_labels, bl_values = to_chart_data(
        data["blocking"], "block_actions_count", "account_count"
    )
    ub_labels, ub_values = to_chart_data(
        data["unblock"], "unblock_actions_count", "account_count"
    )
    gold_labels, gold_values = to_gold_chart_data_capped(data["gold"], cap_at=15)
    baseline_pct = compute_baseline_pct(data["page_views"], threshold=5)

    page_sql = _read_sql("page_viewed_unbucketed.sql")
    block_sql = _read_sql("blocking_unbucketed.sql")
    unblock_sql = _read_sql("unblock_unbucketed.sql")
    gold_sql = _read_sql("gold_number_unbucketed.sql")

    # Embed as JSON for Chart.js
    charts_json = json.dumps({
        "page_views": {"labels": pv_labels, "values": pv_values},
        "blocking": {"labels": bl_labels, "values": bl_values},
        "unblock": {"labels": ub_labels, "values": ub_values},
        "gold": {"labels": gold_labels, "values": gold_values},
    })
    baseline_text = f"{baseline_pct}%" if baseline_pct is not None else "—"

    return f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Identity Explore — Usage &amp; Activation</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --ink: #0f172a;
      --ink-muted: #475569;
      --paper: #f8fafc;
      --slate-100: #f1f5f9;
      --slate-200: #e2e8f0;
      --slate-300: #cbd5e1;
      --teal: #0d9488;
      --teal-soft: #ccfbf1;
      --teal-deep: #0f766e;
      --violet: #6d28d9;
      --violet-soft: #ede9fe;
      --violet-deep: #5b21b6;
      --radius: 12px;
      --shadow: 0 4px 6px -1px rgba(15,23,42,0.06);
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: 'Inter', system-ui, -apple-system, sans-serif;
      max-width: 920px;
      margin: 0 auto;
      padding: 2rem 1.5rem 4rem;
      color: var(--ink);
      line-height: 1.6;
      background: var(--paper);
      -webkit-font-smoothing: antialiased;
      font-size: 15px;
    }}
    .card {{
      background: #fff;
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 1.5rem 2rem;
      margin-bottom: 1.5rem;
      border: 1px solid var(--slate-200);
    }}
    .exec-summary {{
      background: linear-gradient(135deg, var(--teal-deep) 0%, var(--violet-deep) 100%);
      color: #fff;
      padding: 2rem 2.5rem;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .exec-summary .label {{
      font-size: 0.7rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      opacity: 0.9;
      margin-bottom: 0.5rem;
    }}
    .exec-summary h1 {{ font-size: 1.4rem; margin-bottom: 0.75rem; font-weight: 600; letter-spacing: -0.02em; }}
    .exec-summary p {{ opacity: 0.95; font-size: 1rem; line-height: 1.65; }}
    .exec-summary .baseline-metric {{
      margin-top: 1rem;
      padding: 0.75rem 1rem;
      background: rgba(255,255,255,0.15);
      border-radius: 8px;
      font-weight: 500;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .product-impl {{ background: var(--teal-soft); border-left: 4px solid var(--teal); -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    .product-impl h2 {{ font-size: 1.1rem; margin-bottom: 0.75rem; color: var(--ink); }}
    .product-impl ul {{ list-style: none; padding: 0; }}
    .product-impl li {{ padding: 0.4rem 0; padding-left: 1.25rem; position: relative; color: var(--ink-muted); }}
    .product-impl li::before {{ content: "→"; position: absolute; left: 0; color: var(--teal); font-weight: 700; }}
    .methodology {{ background: var(--slate-100); font-size: 0.9rem; color: var(--ink-muted); -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    .methodology strong {{ color: var(--ink); }}
    .methodology code {{ background: rgba(0,0,0,0.06); padding: 0.15em 0.4em; border-radius: 4px; font-size: 0.88em; }}
    .event-ref {{ background: var(--violet-soft); border-left: 4px solid var(--violet); -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    .event-ref h2 {{ font-size: 1.1rem; margin-bottom: 0.5rem; color: var(--ink); }}
    .event-ref ul {{ list-style: none; padding: 0; margin: 0.5rem 0 0; }}
    .event-ref li {{ padding: 0.35rem 0; font-size: 0.9rem; color: var(--ink-muted); }}
    .event-ref code {{ background: rgba(124,58,237,0.15); color: var(--violet); padding: 0.15em 0.4em; border-radius: 4px; font-weight: 500; }}
    .event-badge {{ font-size: 0.7rem; font-weight: 600; color: var(--violet); background: var(--violet-soft); padding: 0.2em 0.5em; border-radius: 6px; margin-left: 0.5rem; }}
    .chart-block {{ margin: 2.5rem 0; page-break-inside: avoid; }}
    .chart-title {{ font-size: 1.1rem; font-weight: 600; margin-bottom: 0.5rem; color: var(--ink); }}
    .chart-desc {{ font-size: 0.9rem; color: var(--ink-muted); margin-bottom: 1rem; }}
    .chart-wrap {{ position: relative; height: 320px; background: #fff; border-radius: var(--radius); padding: 1rem; border: 1px solid var(--slate-200); page-break-inside: avoid; }}
    .chart-wrap.chart-tall {{ height: 380px; }}
    .insight {{ font-size: 0.9rem; font-weight: 600; color: var(--ink); margin-top: 1rem; padding: 1rem; background: var(--teal-soft); border-radius: var(--radius); border-left: 4px solid var(--teal); -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    .appendix {{
      margin-top: 3rem;
      padding: 2rem;
      background: #1e293b;
      color: rgba(255,255,255,0.9);
      border-radius: var(--radius);
      page-break-inside: avoid;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}
    .appendix h2 {{ color: #fff; font-size: 1.2rem; margin-bottom: 0.5rem; }}
    .appendix p {{ font-size: 0.88rem; color: rgba(255,255,255,0.7); margin-bottom: 1rem; }}
    pre {{ background: rgba(0,0,0,0.3); padding: 1rem; border-radius: 8px; overflow-x: auto; font-size: 0.72rem; line-height: 1.5; }}

    @media print {{
      @page {{ margin: 0.75in; }}
      body {{ padding: 0; max-width: none; background: #fff; margin: 0; }}
      .card {{ box-shadow: none; border: 1px solid #cbd5e1; page-break-inside: avoid; }}
      .chart-block, .chart-wrap, .insight {{ page-break-inside: avoid; }}
      .appendix {{ page-break-before: always; page-break-inside: avoid; }}
      h2 {{ page-break-after: avoid; }}
      a {{ color: inherit; text-decoration: none; }}
    }}
  </style>
</head>
<body>

  <div class="card exec-summary">
    <div class="label">Executive Summary (TL;DR)</div>
    <h1>The recommended activation threshold is 5 page views within the last 30 days</h1>
    <p>This is the optimal midpoint where the probability of an account performing a block action significantly rises and plateaus. Accounts that reach this threshold are meaningfully engaged with Identity Explore.</p>
    <p class="baseline-metric"><strong>Current Baseline:</strong> Today, only {baseline_text} of active accounts reach this 5-page-view threshold.</p>
  </div>

  <div class="card product-impl">
    <h2>Product Implications / Next Steps</h2>
    <ul>
      <li><strong>Onboarding:</strong> Review the flow to drive users to hit 5 page views in their first 30 days.</li>
      <li><strong>Measurement:</strong> Adopt 5 page views as the official activation KPI in dashboards.</li>
      <li><strong>Cohort definition:</strong> Define "activated" as ≥5 Identity Explore page views (last 30d, Riskified excluded).</li>
    </ul>
  </div>

  <div class="card methodology">
    <h2>Methodology / Data Rules</h2>
    <p><strong>Account-level analysis, 30-day window.</strong> Riskified internal users excluded (<code>is_riskified_user = false</code>). Product: <code>identity_explore</code>. Source: DW_UX_EVENTS.SGT_CC.CONTROL_CENTER_V2_PRODUCTION.</p>
    <p><strong>0 bar definition:</strong> Accounts at 0 were active in Identity Explore in the past year (manual_page_viewed or identity_action_blocked), but performed 0 of the target event in the last 30 days.</p>
  </div>

  <div class="card event-ref">
    <h2>Event Reference</h2>
    <p>Events: <code>is_riskified_user = false</code>. Page views use <code>product_section = identity_explore</code>; block/unblock do not.</p>
    <ul>
      <li><code>manual_page_viewed</code> — Page view (VIEW), product_section = identity_explore</li>
      <li><code>identity_action_blocked</code> — Block action (BLOCKED), no product_section filter</li>
      <li><code>identity_action_unblocked</code> — Unblock action (UNBLOCKED), no product_section filter</li>
    </ul>
  </div>

  <h2 style="margin: 2.5rem 0 1rem; font-size: 1.25rem;">Data Visualizations</h2>

  <div class="chart-block">
    <div class="chart-title">Chart 1: Page views by count <span class="event-badge">manual_page_viewed</span></div>
    <p class="chart-desc">Distribution of accounts by <code>manual_page_viewed</code> count (last 30d). 0 = churned (active in past year, 0 views in last 30d).</p>
    <div class="chart-wrap chart-tall"><canvas id="chart1"></canvas></div>
    <p class="insight">Insight: Most accounts have few page views; long tail. Use to size segments.</p>
  </div>

  <div class="chart-block">
    <div class="chart-title">Chart 2: Block actions by count <span class="event-badge">identity_action_blocked</span></div>
    <p class="chart-desc">Distribution of accounts by <code>identity_action_blocked</code> count (last 30d). 0 = churned blockers.</p>
    <div class="chart-wrap chart-tall"><canvas id="chart2"></canvas></div>
    <p class="insight">Insight: Majority have 0 blocks; focus on 1–5 for engagement.</p>
  </div>

  <div class="chart-block">
    <div class="chart-title">Chart 3: Unblock actions by count <span class="event-badge">identity_action_unblocked</span></div>
    <p class="chart-desc">Distribution of accounts by <code>identity_action_unblocked</code> count (last 30d). 0 = churned unblockers.</p>
    <div class="chart-wrap chart-tall"><canvas id="chart3"></canvas></div>
    <p class="insight">Insight: Unblock is rarer than block.</p>
  </div>

  <div class="chart-block">
    <div class="chart-title">Chart 4: % with block by page-view count (Activation threshold)</div>
    <p class="chart-desc"><code>manual_page_viewed</code> (x) vs % of accounts with ≥1 <code>identity_action_blocked</code> (y). Capped at 15+ to smooth volatility from small samples. Plateau = activation threshold.</p>
    <div class="chart-wrap"><canvas id="chart4"></canvas></div>
    <p class="insight">Insight: Big jump then plateau = activation number. Set threshold from this chart.</p>
  </div>

  <div class="card appendix">
    <h2>Appendix: SQL Queries</h2>
    <p>For data/engineering reference. PMs can skip this section.</p>
    <p><strong>0 bar:</strong> Base cohort = IE activity (view or block) in last 365d. 0 bar = base minus activity in last 30d.</p>
    <p><strong>page_viewed_unbucketed.sql</strong></p>
    <pre><code>{page_sql}</code></pre>
    <p><strong>blocking_unbucketed.sql</strong></p>
    <pre><code>{block_sql}</code></pre>
    <p><strong>unblock_unbucketed.sql</strong></p>
    <pre><code>{unblock_sql}</code></pre>
    <p><strong>gold_number_unbucketed.sql</strong></p>
    <pre><code>{gold_sql}</code></pre>
  </div>

  <script>
    const CHARTS_DATA = {charts_json};

    const barOpts = {{
      responsive: true,
      maintainAspectRatio: false,
      plugins: {{ legend: {{ display: false }} }},
      scales: {{
        y: {{ beginAtZero: true, grid: {{ color: '#f1f5f9' }}, ticks: {{ font: {{ size: 11 }} }} }},
        x: {{
          grid: {{ display: false }},
          maxTicksLimit: 18,
          ticks: {{ font: {{ size: 10 }}, maxRotation: 45, minRotation: 0 }}
        }}
      }},
    }};

    function barColors(values, baseRgba, zeroRgba) {{
      return values.map((v, i) => i === 0 ? zeroRgba : baseRgba);
    }}

    new Chart(document.getElementById('chart1'), {{
      type: 'bar',
      data: {{
        labels: CHARTS_DATA.page_views.labels,
        datasets: [{{
          label: 'Accounts',
          data: CHARTS_DATA.page_views.values,
          backgroundColor: barColors(CHARTS_DATA.page_views.values, 'rgba(13,148,136,0.65)', 'rgba(13,148,136,0.35)'),
          borderRadius: 4,
          borderSkipped: false
        }}]
      }},
      options: barOpts
    }});

    new Chart(document.getElementById('chart2'), {{
      type: 'bar',
      data: {{
        labels: CHARTS_DATA.blocking.labels,
        datasets: [{{
          label: 'Accounts',
          data: CHARTS_DATA.blocking.values,
          backgroundColor: barColors(CHARTS_DATA.blocking.values, 'rgba(71,85,105,0.65)', 'rgba(71,85,105,0.35)'),
          borderRadius: 4,
          borderSkipped: false
        }}]
      }},
      options: barOpts
    }});

    new Chart(document.getElementById('chart3'), {{
      type: 'bar',
      data: {{
        labels: CHARTS_DATA.unblock.labels,
        datasets: [{{
          label: 'Accounts',
          data: CHARTS_DATA.unblock.values,
          backgroundColor: barColors(CHARTS_DATA.unblock.values, 'rgba(109,40,217,0.65)', 'rgba(109,40,217,0.35)'),
          borderRadius: 4,
          borderSkipped: false
        }}]
      }},
      options: barOpts
    }});

    new Chart(document.getElementById('chart4'), {{
      type: 'line',
      data: {{
        labels: CHARTS_DATA.gold.labels,
        datasets: [{{
          label: '% with identity_action_blocked',
          data: CHARTS_DATA.gold.values,
          borderColor: '#0d9488',
          backgroundColor: 'rgba(13,148,136,0.08)',
          fill: true,
          tension: 0.3,
          pointRadius: 3,
          pointHoverRadius: 6,
          pointBackgroundColor: '#0d9488'
        }}]
      }},
      options: {{
        responsive: true,
        maintainAspectRatio: false,
        plugins: {{ legend: {{ display: false }} }},
        scales: {{
          y: {{ beginAtZero: true, max: 100, ticks: {{ callback: v => v + '%' }}, grid: {{ color: '#f1f5f9' }} }},
          x: {{ grid: {{ display: false }}, maxTicksLimit: 18 }}
        }}
      }}
    }});
  </script>
</body>
</html>'''


def main():
    conn = get_conn()
    if not conn:
        print("ERROR: No Snowflake connection. Set credentials or use ~/.snowflake/connections.toml", file=sys.stderr)
        sys.exit(1)
    try:
        data = fetch_all_data(conn)
    finally:
        conn.close()
    html = build_html(data)
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    with open(OUT_HTML, "w") as f:
        f.write(html)
    print(f"Generated: {OUT_HTML}")
    print("Open in browser to view the report with REAL data.")


if __name__ == "__main__":
    main()
