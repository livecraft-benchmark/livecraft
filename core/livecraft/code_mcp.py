"""MCP (stdio) adapter exposing the command-level world's Mindcraft commands as tools.

    python -m livecraft.code_mcp --url http://127.0.0.1:8780

One tool per command (``collectBlocks``, ``craftRecipe``, ``inventory`` ...), with the
command's own parameters. Standard library only; it talks to code_bridge/bridge.mjs and
never sees host functions (server console, checkpoints).
"""
import argparse
import json
import sys
import time
import http.client
import urllib.error
import urllib.request

PROTOCOL_VERSION = "2025-06-18"

INSTRUCTIONS = """\
You control a player in Minecraft Java Edition 1.21.1 (survival) through high-level commands
backed by the Mindcraft skill library: each tool runs one command and returns its text output.
Actions (collecting, crafting, smelting, moving, fighting) can take seconds to minutes; queries
(stats, inventory, nearbyBlocks, craftable, entities ...) are instant and never act.
The player automatically defends itself, picks up nearby items and flees at low health.
Only one action runs at a time; `stop` interrupts it. Item and block names are Minecraft ids
such as oak_log, cobblestone, iron_ingot.
"""

# Mindcraft parameter types -> JSON Schema.
TYPES = {"int": "integer", "float": "number", "boolean": "boolean"}


class ToolError(Exception):
    pass


class BridgeClient:
    def __init__(self, url, timeout=1800):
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
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                time.sleep(2)
                try:
                    with urllib.request.urlopen(self.url + "/status", timeout=5) as response:
                        if json.loads(response.read()).get("connected"):
                            raise ToolError("Connection recovered on the same world. Previous action outcome unknown. Query inventory/stats and continue; do not stop the task.")
                except (urllib.error.URLError, OSError, http.client.HTTPException):
                    pass
            raise ToolError(f"Minecraft bot unreachable after 120s recovery: {exc}") from None


def _schema(param):
    schema = {"type": TYPES.get(param.get("type"), "string"), "description": param.get("description", "")}
    if param.get("type") not in TYPES:
        schema["description"] += f" ({param.get('type')})"   # BlockName, ItemName ...
    low, high = (param.get("domain") or [None, None])[:2]
    if schema["type"] in {"integer", "number"}:
        # JSON has no infinity: the bridge sends null for unbounded ends.
        if isinstance(low, (int, float)):
            schema["minimum"] = low
        if isinstance(high, (int, float)) and high < 2 ** 53 - 1:  # MAX_SAFE_INTEGER means unbounded
            schema["maximum"] = high
    return schema


def tools_from_commands(commands):
    tools = []
    for command in commands:
        params = command.get("params", [])
        tools.append({
            "name": command["name"].lstrip("!"),
            "description": command.get("description", ""),
            "inputSchema": {"type": "object", "additionalProperties": False,
                            "properties": {p["name"]: _schema(p) for p in params},
                            "required": [p["name"] for p in params]},
        })
    return tools


class McpServer:
    def __init__(self, client):
        self.client = client
        self._commands = None

    def commands(self):
        if self._commands is None:
            self._commands = self.client.request("GET", "/commands")
        return self._commands

    def call_tool(self, name, arguments):
        command = next((c for c in self.commands() if c["name"].lstrip("!") == name), None)
        if command is None:
            raise ToolError(f"Unknown tool {name}")
        arguments = arguments or {}
        names = [p["name"] for p in command.get("params", [])]
        unknown = set(arguments) - set(names)
        if unknown:
            raise ToolError(f"Unknown arguments: {sorted(unknown)}")
        missing = [n for n in names if n not in arguments]
        if missing:
            raise ToolError(f"Missing arguments: {missing}")
        reply = self.client.request("POST", "/run", {"command": command["name"],
                                                     "args": [arguments[n] for n in names]})
        return [{"type": "text", "text": reply.get("output") or "(no output)"}]

    def handle(self, message):
        """Return the JSON-RPC response for one message, or None for notifications."""
        method, msg_id = message.get("method"), message.get("id")
        params = message.get("params") or {}
        if msg_id is None:
            return None
        if method == "initialize":
            result = {"protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                      "capabilities": {"tools": {}},
                      "serverInfo": {"name": "minecraft-commands", "version": "0.1"},
                      "instructions": INSTRUCTIONS}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            try:
                result = {"tools": tools_from_commands(self.commands())}
            except ToolError:
                result = {"tools": []}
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
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            else:
                response = self.handle(message)
            if response is not None:
                stdout.write(json.dumps(response) + "\n")
                stdout.flush()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="code_bridge HTTP endpoint")
    parser.add_argument("--timeout", type=float, default=1800, help="seconds to wait for one command")
    args = parser.parse_args(argv)
    McpServer(BridgeClient(args.url, args.timeout)).serve()


if __name__ == "__main__":
    main()
