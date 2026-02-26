# Identity Explore — Usage & Activation

**SOTA live dashboard** for Identity Explore metrics. Executive-ready, real-time data from Snowflake. Deploy to Streamlit Community Cloud for a public URL anyone can access.

**Sharable out of the box:** Without Snowflake credentials, the app runs in **demo mode** with sample data — perfect for sharing the dashboard layout and methodology.

---

## Deploy in 4 Steps (Public URL for Everyone)

### 1. Create GitHub repo

Go to [github.com/new](https://github.com/new) → Create `identity-explore-dashboard` (or any name).

### 2. Push this folder

```bash
cd identity_explore_deploy
git init
git add .
git commit -m "Identity Explore — SOTA Live Dashboard"
git remote add origin https://github.com/YOUR_USERNAME/identity-explore-dashboard.git
git branch -M main
git push -u origin main
```

### 3. Deploy on Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io)
2. Sign in with GitHub
3. **New app** → Select your repo → Branch: `main` → Main file: `streamlit_identity_explore_usage.py`
4. **Deploy**

### 4. (Optional) Add Snowflake secrets for live data

Without secrets, the app shows **demo data** — still fully sharable. For live Snowflake data:

In your app **Settings** (⚙️) → **Secrets**, paste:

```toml
[snowflake]
account = "your_snowflake_account"
user = "your_snowflake_user"
password = "your_snowflake_password"
warehouse = "RESEARCH_WAREHOUSE"
database = "DW"
schema = "ANALYTICS"
```

Save → app restarts with live data.

---

## Share the URL

Your dashboard: `https://your-app-name.streamlit.app`

Anyone with the link can view it.

---

## Run Locally

```bash
pip install -r requirements.txt
streamlit run streamlit_identity_explore_usage.py
```

For local Snowflake: use `.env` or `~/.snowflake/connections.toml` (see `.streamlit/secrets.toml.example`).

---

## What's Included

| File | Purpose |
|------|---------|
| `streamlit_identity_explore_usage.py` | Main dashboard app |
| `generate_ie_sota_report.py` | Data fetching & chart logic |
| `run_snowflake_queries.py` | Snowflake connection |
| `sql/identity_explore/*.sql` | Page views, block, unblock, activation curve |
