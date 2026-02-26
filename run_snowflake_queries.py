#!/usr/bin/env python3
"""Run RSKD Snowflake queries. Uses SNOWFLAKE_* env/.env, or ~/.snowflake/connections.toml (browser SSO)."""
import os
import sys

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
except ImportError:
    pass

def _load_connections_toml():
    """Load first connection from ~/.snowflake/connections.toml if present."""
    path = os.path.expanduser("~/.snowflake/connections.toml")
    if not os.path.isfile(path):
        return None
    try:
        with open(path) as f:
            content = f.read()
    except Exception:
        return None
    # Simple parse: [connection_name] then key = "value"
    conn = {}
    for line in content.splitlines():
        line = line.strip()
        if line.startswith("[") and line.endswith("]"):
            if conn:
                return conn
            conn = {"_name": line[1:-1].strip()}
        elif "=" in line and conn is not None:
            k, v = line.split("=", 1)
            conn[k.strip()] = v.strip().strip('"').strip("'")
    return conn if conn else None

def get_conn(secrets: dict | None = None):
    """Connect to Snowflake. Prefer secrets dict (Streamlit), then env vars, then connections.toml."""
    try:
        import snowflake.connector
    except ImportError:
        print("Install: pip install snowflake-connector-python")
        return None
    # 0) Streamlit secrets (direct dict)
    if secrets and all(secrets.get(k) for k in ("account", "user", "password", "warehouse")):
        return snowflake.connector.connect(
            account=str(secrets["account"]),
            user=str(secrets["user"]),
            password=str(secrets["password"]),
            warehouse=str(secrets["warehouse"]),
            database=str(secrets.get("database", "DW")),
            schema=str(secrets.get("schema", "ANALYTICS")),
        )
    account = os.environ.get("SNOWFLAKE_ACCOUNT")
    user = os.environ.get("SNOWFLAKE_USER")
    password = os.environ.get("SNOWFLAKE_PASSWORD")
    warehouse = os.environ.get("SNOWFLAKE_WAREHOUSE")
    database = os.environ.get("SNOWFLAKE_DATABASE")
    schema = os.environ.get("SNOWFLAKE_SCHEMA")
    # 1) Env / .env (password auth)
    if all([account, user, password, warehouse]):
        return snowflake.connector.connect(
            account=account, user=user, password=password,
            warehouse=warehouse, database=database or "", schema=schema or "",
        )
    # 2) Use ~/.snowflake/connections.toml (e.g. browser SSO)
    cfg = _load_connections_toml()
    if cfg:
        account = cfg.get("account") or os.environ.get("SNOWFLAKE_ACCOUNT")
        user = cfg.get("user") or os.environ.get("SNOWFLAKE_USER")
        warehouse = cfg.get("warehouse") or os.environ.get("SNOWFLAKE_WAREHOUSE") or "RESEARCH_WAREHOUSE"
        database = database or os.environ.get("SNOWFLAKE_DATABASE") or "DW"
        schema = schema or os.environ.get("SNOWFLAKE_SCHEMA") or "ANALYTICS"
        if account and user:
            authenticator = cfg.get("authenticator", "externalbrowser")
            return snowflake.connector.connect(
                account=account,
                user=user,
                authenticator=authenticator,
                warehouse=warehouse,
                database=database,
                schema=schema,
            )
    print("Set SNOWFLAKE_ACCOUNT, SNOWFLAKE_USER, SNOWFLAKE_PASSWORD, SNOWFLAKE_WAREHOUSE (and optionally DATABASE, SCHEMA)")
    print("Or use ~/.snowflake/connections.toml with account, user, authenticator (e.g. externalbrowser).")
    return None

def run_query(conn, name, sql_path):
    path = os.path.join(os.path.dirname(__file__), sql_path)
    if not os.path.isfile(path):
        print(f"File not found: {path}")
        return None
    with open(path) as f:
        sql = f.read()
    cur = conn.cursor()
    try:
        cur.execute(sql)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]
        return cols, rows
    finally:
        cur.close()

def main():
    conn = get_conn()
    if not conn:
        sys.exit(1)
    try:
        # Query 1: metrics (from report SQL - first statement only, before comment block)
        report_path = "rskd_graph_coverage_report.sql"
        with open(os.path.join(os.path.dirname(__file__), report_path)) as f:
            content = f.read()
        end_marker = "order by case m.segment when 'full' then 1 when 'top_100' then 2 when 'top_60' then 3 else 4 end;"
        idx = content.find(end_marker)
        if idx != -1:
            sql1 = content[: idx + len(end_marker)]
        else:
            sql1 = content.split("\n-- ========")[0].strip()
            if not sql1.endswith(";"):
                sql1 += ";"
        cur = conn.cursor()
        try:
            cur.execute(sql1)
            rows1 = cur.fetchall()
            cols1 = [d[0] for d in cur.description]
        finally:
            cur.close()
        print("=" * 60)
        print("QUERY 1: Metrics by segment (full, top_100, top_60)")
        print("=" * 60)
        print("Columns:", cols1)
        for r in rows1:
            print(r)
        print()

        # Query 2: account list
        cols2, rows2 = run_query(conn, "Account list", "rskd_account_list.sql")
        if cols2 and rows2 is not None:
            print("=" * 60)
            print("QUERY 2: List of all RSKD accounts")
            print("=" * 60)
            print("Columns:", cols2)
            print(f"Total rows: {len(rows2)}")
            print("First 10 rows:")
            for r in rows2[:10]:
                print(r)
            if len(rows2) > 10:
                print("...")
        else:
            print("Query 2 failed or file missing.")

        # Write final report (RSKD_GRAPH_FINAL_REPORT.md) with real data
        script_dir = os.path.dirname(os.path.abspath(__file__))
        report_path = os.path.join(script_dir, "RSKD_GRAPH_FINAL_REPORT.md")
        with open(report_path, "w") as f:
            f.write("# RSKD Graph Coverage – Final Report\n\n")
            f.write("**Generated from Snowflake (live data).**\n\n")
            f.write("---\n\n")
            f.write("## Metrics by segment\n\n")
            f.write("| Segment | Accounts | Onboarded | MRR coverage % | Onboarded coverage % | % CHG orders on graph |\n")
            f.write("|---------|----------|-----------|----------------|----------------------|------------------------|\n")
            for r in rows1:
                seg = r[0] if len(r) > 0 else ""
                accts = r[1] if len(r) > 1 else ""
                onb = r[2] if len(r) > 2 else ""
                mrr_pct = f"{float(r[5]):.1f}" if len(r) > 5 and r[5] is not None else "—"
                cov_pct = f"{float(r[6]):.1f}" if len(r) > 6 and r[6] is not None else "—"
                chg_pct = f"{float(r[9]):.1f}" if len(r) > 9 and r[9] is not None else "—"
                f.write(f"| {seg} | {accts} | {onb} | {mrr_pct} | {cov_pct} | {chg_pct} |\n")
            f.write("\n---\n\n")
            f.write("## List of all RSKD accounts (summary)\n\n")
            f.write(f"**Total accounts:** {len(rows2)}\n\n")
            f.write("| " + " | ".join(cols2) + " |\n")
            f.write("| " + " | ".join("---" for _ in cols2) + " |\n")
            for r in rows2[:50]:
                f.write("| " + " | ".join(str(x) for x in r) + " |\n")
            if len(rows2) > 50:
                f.write(f"\n*... and {len(rows2) - 50} more. Use the dashboard or export for full list.*\n")
            f.write("\n---\n\n*Report generated by run_snowflake_queries.py*\n")
        print(f"\nReport written to: {report_path}")
    except Exception as e:
        print(f"Error: {e}")
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    main()
