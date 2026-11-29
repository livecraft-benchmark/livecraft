from pathlib import Path
import urllib.request

# Ready once the start script recorded its baseline and the MCP bridge reports healthy (HTTP 200, bot connected).
if not Path("/run/livecraft-host/baseline.json").is_file():
    raise SystemExit(1)
urllib.request.urlopen("http://127.0.0.1:8790/health", timeout=3).close()
