"""Command-level MCP adapter against a fake bridge (no Minecraft, no Node)."""
import io
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from livecraft.code_mcp import BridgeClient, McpServer, tools_from_commands

COMMANDS = [
    {"name": "!collectBlocks", "description": "Collect the nearest blocks of a given type.",
     "params": [{"name": "type", "type": "BlockName", "description": "The block type to collect."},
                {"name": "num", "type": "int", "description": "How many.", "domain": [1, 9007199254740991]}]},
    {"name": "!goToCoordinates", "description": "Go to coordinates.",
     "params": [{"name": "x", "type": "float", "domain": [None, None]},
                {"name": "y", "type": "float", "domain": [-64, 320]},
                {"name": "z", "type": "float", "domain": [None, None]},
                {"name": "closeness", "type": "float", "domain": [0, None]}]},
    {"name": "!inventory", "description": "Get your inventory.", "params": []},
]


class FakeBridge(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *args):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, COMMANDS) if self.path == "/commands" else self._send(404, {"error": "nf"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeBridge.calls.append(body)
        if body["command"] == "!inventory":
            return self._send(409, {"error": "Busy with !collectBlocks; call /stop or wait"})
        self._send(200, {"output": f"ran {body['command']} {body['args']}"})


class CodeMcpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), FakeBridge)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()
        cls.mcp = McpServer(BridgeClient(f"http://127.0.0.1:{cls.http.server_address[1]}"))

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()

    def test_tool_schemas_follow_mindcraft_params(self):
        tools = {t["name"]: t for t in tools_from_commands(COMMANDS)}
        self.assertEqual(set(tools), {"collectBlocks", "goToCoordinates", "inventory"})
        collect = tools["collectBlocks"]["inputSchema"]
        self.assertEqual(collect["required"], ["type", "num"])
        self.assertEqual(collect["properties"]["type"]["type"], "string")
        self.assertIn("BlockName", collect["properties"]["type"]["description"])
        self.assertEqual(collect["properties"]["num"], {"type": "integer", "description": "How many.", "minimum": 1})
        go = tools["goToCoordinates"]["inputSchema"]["properties"]
        self.assertNotIn("minimum", go["x"])
        self.assertEqual((go["y"]["minimum"], go["y"]["maximum"]), (-64, 320))
        self.assertEqual(go["closeness"]["minimum"], 0)
        self.assertEqual(tools["inventory"]["inputSchema"]["properties"], {})

    def test_call_passes_arguments_in_command_order(self):
        FakeBridge.calls.clear()
        content = self.mcp.call_tool("goToCoordinates", {"z": 3, "closeness": 1, "x": 1, "y": 70})
        self.assertEqual(FakeBridge.calls[-1], {"command": "!goToCoordinates", "args": [1, 70, 3, 1]})
        self.assertEqual(content[0]["text"], "ran !goToCoordinates [1, 70, 3, 1]")

    def test_errors_become_tool_errors(self):
        lines = [json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "inventory", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "collectBlocks", "arguments": {"type": "oak_log"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "chat", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call",
             "params": {"name": "collectBlocks", "arguments": {"type": "oak_log", "num": 2}}},
        ]]
        out = io.StringIO()
        self.mcp.serve(io.StringIO("\n".join(lines) + "\n"), out)
        replies = {r["id"]: r for r in map(json.loads, out.getvalue().splitlines())}
        self.assertEqual(set(replies), {1, 2, 3, 4, 5, 6})
        self.assertIn("Mindcraft", replies[1]["result"]["instructions"])
        self.assertEqual(len(replies[2]["result"]["tools"]), 3)
        self.assertTrue(replies[3]["result"]["isError"])
        self.assertIn("Busy", replies[3]["result"]["content"][0]["text"])
        self.assertIn("Missing arguments", replies[4]["result"]["content"][0]["text"])
        self.assertIn("Unknown tool", replies[5]["result"]["content"][0]["text"])
        self.assertFalse(replies[6]["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
