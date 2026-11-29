import json
from pathlib import Path
import urllib.request

# The host endpoint, not the agent's: an agent-endpoint call would start the realtime clock.
private = Path("/run/livecraft-host")
if not (private / "baseline.json").is_file():
    raise SystemExit(1)
token = (private / "token").read_text().strip()
request = urllib.request.Request("http://127.0.0.1:8766/look", headers={"Authorization": f"Bearer {token}"})
with urllib.request.urlopen(request, timeout=3) as response:
    view = json.load(response)
if not view.get("image_png") or view["status"].get("terminated"):
    raise SystemExit(1)
