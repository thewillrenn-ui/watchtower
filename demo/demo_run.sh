#!/usr/bin/env bash
# Scripted demo for the submission video (<= 3 min).
# One full unattended run on offline fixtures, then a kill-switch demo.
# Run from the repo root: bash demo/demo_run.sh
set -e
cd "$(dirname "$0")/.."
echo "=== 1. Offline demo run (fixtures only, no network, no key) ==="
python3 run.py run --demo
echo
echo "=== 2. The briefing ==="
cat briefings/briefing-*.md
echo
echo "=== 3. Trap Pack ==="
python3 run.py trap
echo
echo "=== 4. Kill switch: engage, run, observe the stop ==="
python3 run.py kill
python3 run.py run --demo || true
python3 run.py resume
echo "Kill switch disengaged. Demo complete."
