#!/bin/bash
# Double-click to start the wizard on your own computer, with AI through your own Claude Code login.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/streamlit ]; then
  echo "First run: installing (a minute or two)..."
  python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt || { echo "Install failed."; exit 1; }
fi

if ! command -v claude >/dev/null 2>&1; then
  echo "Claude Code is not installed, so AI buttons are off. Copy and paste still works."
  echo "Install it from https://claude.com/claude-code"
else
  if ! claude auth status >/dev/null 2>&1; then
    echo "Sign in to Claude in the browser window that opens..."
    claude auth login || echo "Not signed in. AI buttons will not work; copy and paste still does."
  fi
  export PM_LOCAL_CLAUDE=1
fi

exec .venv/bin/streamlit run app.py --server.address localhost "$@"
