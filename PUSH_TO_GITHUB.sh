#!/bin/bash
# Push Identity Explore dashboard to GitHub — run this in your terminal
set -e
cd "$(dirname "$0")"

echo "Pushing to github.com/eranlazarovich-ds/identity-explore-dashboard..."
echo ""

# Use gh if authenticated, else git
if gh auth status 2>/dev/null; then
  git remote remove origin 2>/dev/null
  gh repo sync eranlazarovich-ds/identity-explore-dashboard --source . 2>/dev/null || {
    git remote add origin https://github.com/eranlazarovich-ds/identity-explore-dashboard.git 2>/dev/null || true
    git push -u origin main
  }
else
  git remote remove origin 2>/dev/null
  git remote add origin https://github.com/eranlazarovich-ds/identity-explore-dashboard.git
  git push -u origin main
fi

echo ""
echo "Done! Deploy at: https://share.streamlit.io"
