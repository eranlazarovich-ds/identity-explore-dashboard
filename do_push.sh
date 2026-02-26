#!/bin/bash
cd "/Users/eran.lazarovich/Documents/New project/identity_explore_deploy"

echo "=== Identity Explore — Push to GitHub ==="
echo ""

if ! gh auth status 2>/dev/null; then
  echo "Logging into GitHub (browser will open)..."
  gh auth login --web --git-protocol https -h github.com -p https
fi

echo ""
echo "Pushing to eranlazarovich-ds/identity-explore-dashboard..."
git remote remove origin 2>/dev/null
git remote add origin https://github.com/eranlazarovich-ds/identity-explore-dashboard.git
git push -u origin main

echo ""
echo "Done! Deploy at https://share.streamlit.io"
