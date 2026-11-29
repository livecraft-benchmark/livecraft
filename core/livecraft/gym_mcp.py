"""MCP (stdio) adapter exposing only the agent endpoint of gym_server: look and act.

    python -m livecraft.gym_mcp --url http://127.0.0.1:8765

Standard library only. It never receives the host token, so an LLM using these
tools can see pixels and press keys but cannot read state or manage episodes.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2025-06-18"

INSTRUCTIONS = """\
You are playing Minecraft (Java 1.21.1) like a human: you only see screenshots and you only
use the keyboard and mouse. Nothing else about the game state is available to you.

Tools: `look` returns the current screenshot without acting; `act` presses keys / moves the
mouse for some game ticks and returns the new screenshot.

Time: the game runs at {tick_rate:g} ticks per second. Mode is '{timing_mode}': {timing}

Screen: screenshots are {width}x{height} pixels. {cursor}

Rules: no chat, no commands, no pause menu, no typing. If you die you respawn immediately at
the spawn point (there is no death screen) and keep playing; dropped items stay where you died.
"""

# Hybrid visual setting (gym_server --visual-state, announced in /spec): screenshots plus a text state.
SCREENSHOTS_ONLY = """\
like a human: you only see screenshots and you only
use the keyboard and mouse. Nothing else about the game state is available to you."""
WITH_STATE = """\
like a human: you see screenshots plus a short text
state of what a player can read from the HUD, the F3 debug screen and their own inventory, and
you only use the keyboard and mouse."""

TIMING = {
    "step": "the world is frozen between your actions: nothing moves while you think, and an `act` runs its "
            "`frames` and then pauses again.",
    "realtime": "the world does NOT wait for you. It keeps running in real time while you think (mobs move, "
                "you fall, you can take damage), and you stand still with nothing pressed between calls. Every "
                "screenshot is the latest frame at the moment it is taken; `idle_ticks` in the status is how many "
                "ticks passed between your previous screenshot and this call. An `act` lasts its `frames` in real "
                "time. Keep your thinking short, and prefer actions that are safe if the scene has moved on.",
}

CURSOR = {
    "pixels": "Screen-cursor coordinates are PIXELS of the screenshot: x from 0 (left) to {max_x} "
              "(right), y from 0 (top) to {max_y} (bottom).",
    "normalized": "Screen-cursor coordinates are NORMALIZED to 0..1000 on both axes regardless "
                  "of resolution: [0, 0] is the top-left corner, [1000, 1000] the bottom-right, "
                  "[500, 500] the centre. Convert from what you see: x = 1000 * px / width.",
}

ACT_DESCRIPTION = """\
Press keyboard/mouse controls for `frames` game ticks (1 tick = 1/{tick_rate:g} s, default 1),
then RELEASE everything and return the new screenshot and status.

Release: after the last frame one more tick runs with no key or mouse button pressed, and only
then is the screenshot taken. So every click is a complete press-and-release, and effects that
Minecraft applies on release (dropping a carried stack into a slot, firing a bow, finishing a drag)
are already visible in the returned image. Nothing stays pressed between act calls. To hold
something longer (break a hard block, keep sprinting), use a larger `frames` in one call or a
`sequence`. `executed_ticks` in the status includes this release tick.

keys (held for all frames):
  forward/back/left/right = W/S/A/D, jump = Space, sneak = Shift, sprint = Ctrl,
  attack = left mouse (hit; hold for many frames to break a block),
  use = right mouse (place, eat, open doors/chests/crafting tables), pickItem = middle mouse,
  inventory = E (open/close inventory), drop = Q, swapHands = F, ESC (close the open screen),
  hotbar.1 .. hotbar.9 = number keys.

camera = [delta_pitch, delta_yaw] in DEGREES, applied once on the first tick, relative to the
current view. Positive pitch looks down, positive yaw turns right. Example: [0, 90] turns right.

cursor = [x, y]: ONLY while a screen is open (inventory, chest, crafting table, furnace...).
The mouse first jumps to that point (this takes 1 extra tick, mouse buttons released), then
`keys` are pressed there. {cursor_units}
  Click a slot:      {{"cursor": [x, y], "keys": ["attack"], "frames": 3}}
  Right-click:       {{"cursor": [x, y], "keys": ["use"], "frames": 3}}
  Shift-click:       {{"cursor": [x, y], "keys": ["sneak", "attack"], "frames": 3}}
Clicks are most reliable with frames 2-3. With no screen open `cursor` is rejected; use camera.

dwheel = scroll the hotbar selection (positive/negative), applied once on the first tick.
Waiting: {{"keys": [], "frames": 20}} waits one second.

sequence = [action, action, ...]: several actions on consecutive game ticks, with no pause and no
key release between them (a key held by two consecutive actions stays down); everything is
released once at the end of the sequence. You see nothing until the sequence ends, so use it for
moves you are sure of. `keyframes: true` also returns the screenshot after each action. In a
sequence `cursor` is ignored if no screen is open when that action starts.
  Drag a carried stack over 3 slots (split it evenly): first pick the stack up with a click, then
    {{"sequence": [{{"cursor": [x1, y], "keys": ["attack"]}}, {{"camera": [0, d], "keys": ["attack"]}},
                  {{"camera": [0, d], "keys": ["attack"]}}]}}   (d = degrees to the next slot)
  Sprint-jump:  {{"sequence": [{{"keys": ["forward", "sprint"], "frames": 10}},
                               {{"keys": ["forward", "sprint", "jump"], "frames": 6}}]}}
  Turn and mine: {{"sequence": [{{"camera": [20, 90]}}, {{"keys": ["attack"], "frames": 30}}]}}
"""


class AgentClient:
    def __init__(self, url, timeout=600):
        self.url, self.timeout = url.rstrip("/"), timeout

    def request(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as exc:
            try:
                message = json.loads(exc.read()).get("error", str(exc))
            except Exception:
                message = str(exc)
            raise ToolError(message) from None
        except (urllib.error.URLError, OSError) as exc:
            raise ToolError(f"Minecraft service unreachable: {exc}") from None


class ToolError(Exception):
    pass


def _cursor_text(spec):
    units = spec.get("cursor_units", "pixels")
    max_x, max_y = spec.get("cursor_range", ["?", "?"])
    return CURSOR[units].format(max_x=max_x, max_y=max_y)


def _instructions(spec):
    text = INSTRUCTIONS.format(
        tick_rate=spec["tick_rate"], timing_mode=spec["timing_mode"], timing=TIMING.get(spec["timing_mode"], ""),
        cursor=_cursor_text(spec), width=spec["resolution"][0], height=spec["resolution"][1])
    if spec.get("visual_state"):
        text = text.replace(SCREENSHOTS_ONLY, WITH_STATE) + "\nState: " + spec.get("visual_state_guide", "") + "\n"
    return text


def _tools(spec):
    spec = spec or {}
    state = " and the text STATE" if spec.get("visual_state") else ""
    keys = {"type": "string", "enum": spec["keys"]} if "keys" in spec else {"type": "string"}
    max_frames = spec.get("max_frames", 400)
    max_x, max_y = spec.get("cursor_range", [None, None])
    cursor_text = _cursor_text(spec)
    axis = lambda name, high: {"type": "number", "minimum": 0, "description": name,
                               **({"maximum": high} if high is not None else {})}
    action = {
        "keys": {"type": "array", "items": keys, "uniqueItems": True,
                 "description": "Keys/buttons held for all frames, e.g. [\"forward\", \"jump\"]"},
        "camera": {"type": "array", "items": {"type": "number", "minimum": -180, "maximum": 180},
                   "minItems": 2, "maxItems": 2,
                   "description": "[delta_pitch, delta_yaw] in degrees; +pitch looks down, +yaw turns right"},
        "cursor": {"type": "array", "minItems": 2, "maxItems": 2,
                   "prefixItems": [axis("x", max_x), axis("y", max_y)],
                   "items": {"type": "number", "minimum": 0},
                   "description": "Only with a screen open. " + cursor_text},
        "dwheel": {"type": "number", "minimum": -10, "maximum": 10,
                   "description": "Hotbar scroll, applied once"},
        "frames": {"type": "integer", "minimum": 1, "maximum": max_frames, "default": 1,
                   "description": "Game ticks to hold the keys"},
    }
    return [
        {"name": "look",
         "description": f"Return the current screenshot{state} and episode status without pressing anything "
                        "(does not advance the game).",
         "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
        {"name": "act",
         "description": ACT_DESCRIPTION.format(tick_rate=spec.get("tick_rate", 20), cursor_units=cursor_text)
                        + ("\nEvery result also carries the text STATE at the time of the final screenshot "
                           "(see the server instructions).\n" if state else ""),
         "inputSchema": {
             "type": "object", "additionalProperties": False,
             "properties": {
                 **action,
                 "sequence": {"type": "array", "minItems": 1, "maxItems": spec.get("max_sequence", 64),
                              "items": {"type": "object", "additionalProperties": False, "properties": action},
                              "description": "Instead of a single action: actions run back to back on "
                                             f"consecutive ticks (total frames <= {max_frames}; a longer sequence is cut at {max_frames} frames and the status "
                                             "says so). Use either "
                                             "`sequence` or the single-action fields, not both."},
                 "keyframes": {"type": "boolean", "default": False,
                               "description": "With `sequence`: also return the screenshot after each action"},
             }}},
    ]


class McpServer:
    def __init__(self, client):
        self.client = client
        self._spec = None

    def spec(self):
        if self._spec is None:
            try:
                self._spec = self.client.request("GET", "/spec")
            except ToolError:
                return None
        return self._spec

    def call_tool(self, name, arguments):
        if name == "look":
            view = self.client.request("GET", "/look")
        elif name == "act":
            view = self.client.request("POST", "/act", arguments or {})
        else:
            raise ToolError(f"Unknown tool {name}")
        content = []
        for index, frame in enumerate(view.get("keyframes_png", []), 1):
            content += [{"type": "text", "text": f"after action {index}:"},
                        {"type": "image", "data": frame, "mimeType": view.get("image_mime", "image/png")}]
        if content:
            content.append({"type": "text", "text": "now:"})
        return content + [{"type": "image", "data": view["image_png"], "mimeType": view.get("image_mime", "image/png")},
                          {"type": "text", "text": json.dumps(view["status"])}] + (
            [{"type": "text", "text": view["state_text"]}] if "state_text" in view else [])

    def handle(self, message):
        """Return the JSON-RPC response for one message, or None for notifications."""
        method, msg_id = message.get("method"), message.get("id")
        params = message.get("params") or {}
        if msg_id is None:
            return None
        if method == "initialize":
            spec = self.spec() or {"tick_rate": 20, "timing_mode": "step", "resolution": ["?", "?"]}
            result = {"protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "minecraft-gym", "version": "0.1"},
                      "instructions": _instructions(spec)}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _tools(self.spec())}
        elif method == "tools/call":
            try:
                result = {"content": self.call_tool(params.get("name"), params.get("arguments")),
                          "isError": False}
            except ToolError as exc:
                result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        else:
            return {"jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def serve(self, stdin=sys.stdin, stdout=sys.stdout):
        for line in stdin:
            if not line.strip():
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                response = {"jsonrpc": "2.0", "id": None,
                            "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8765", help="Agent endpoint of gym_server")
    args = parser.parse_args(argv)
    McpServer(AgentClient(args.url)).serve()


if __name__ == "__main__":
    main()
