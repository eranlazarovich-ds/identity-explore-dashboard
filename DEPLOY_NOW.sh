#!/bin/bash
# SOTA one-click deploy — opens GitHub + Streamlit Cloud
cd "$(dirname "$0")"
echo ""
echo "  Identity Explore — SOTA Deploy"
echo "  ==============================="
echo ""
echo "  1. Create repo: github.com/new (name: identity-explore-dashboard)"
echo "  2. Push: git remote add origin https://github.com/YOU/identity-explore-dashboard.git && git push -u origin main"
echo "  3. Deploy: share.streamlit.io → New app → Main file: streamlit_identity_explore_usage.py"
echo "  4. Secrets: Add Snowflake credentials in app Settings"
echo ""
open "https://github.com/new?name=identity-explore-dashboard&description=Identity+Explore+Usage+%26+Activation+SOTA+Dashboard" 2>/dev/null || true
open "https://share.streamlit.io" 2>/dev/null || true
echo "  Opened GitHub + Streamlit Cloud"
echo ""
