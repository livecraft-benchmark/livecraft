"""CLI alternative to the original MCP adapter; public pixel/action endpoints only."""
import argparse
import base64
import json
from pathlib import Path
import urllib.request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["spec", "look", "act"])
    parser.add_argument("action", nargs="?", help="JSON keyboard/mouse action")
    parser.add_argument("--image", default="/app/view.png")
    args = parser.parse_args()
    if args.operation == "act" and args.action is None:
        parser.error("act requires a JSON action")
    if args.operation != "act" and args.action is not None:
        parser.error("only act accepts an action")
    body = json.dumps(json.loads(args.action)).encode() if args.action is not None else None
    req = urllib.request.Request("http://minecraft:8765/" + args.operation,
                                 data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as response:
        result = json.load(response)
    if "image_png" in result:
        target = Path(args.image)
        target.write_bytes(base64.b64decode(result.pop("image_png"), validate=True))
        result["image_path"] = str(target.resolve())
    frames = result.pop("keyframes_png", [])
    for i, frame in enumerate(frames):
        target = Path(args.image).with_name(Path(args.image).stem + f"-keyframe-{i}.png")
        target.write_bytes(base64.b64decode(frame, validate=True))
        result.setdefault("keyframe_paths", []).append(str(target.resolve()))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
