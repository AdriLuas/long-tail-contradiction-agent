#!/bin/bash
# Run the Contradiction & Liquidity Stress Agent (stdlib only, Python 3.10+).
#   ./run.sh
# then open http://localhost:8000
cd "$(dirname "$0")"
exec python3 app.py
