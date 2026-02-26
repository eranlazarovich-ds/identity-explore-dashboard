#!/bin/bash
# Push to GitHub — run in Terminal: ./PUSH.sh
cd "$(dirname "$0")"

if [ -n "$GH_TOKEN" ]; then
  git remote set-url origin "https://${GH_TOKEN}@github.com/eranlazarovich-ds/identity-explore-dashboard.git"
  git push -u origin main
elif gh auth status 2>/dev/null; then
  git push -u origin main
else
  echo "Logging into GitHub..."
  gh auth login --web --git-protocol https -h github.com -p https
  git push -u origin main
fi
echo "Done! Deploy at https://share.streamlit.io"
