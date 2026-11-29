#!/bin/bash
set -euo pipefail
cd /
exec /usr/bin/python3 -I /tests/verify_code.py
