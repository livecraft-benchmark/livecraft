"""Service contracts: the agent endpoint exposes only pixels and keyboard/mouse."""
import base64
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
import urllib.error
import urllib.request

import cv2
import numpy as np

from livecraft.gym_mcp import AgentClient, McpServer
from livecraft.gym_server import GymServer
from tests.test_gym_env import make


def call(url, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())



class RealtimeServerTests(unittest.TestCase):
    def test_clock_starts_at_the_agents_first_call_and_logs_calls(self):
        with tempfile.TemporaryDirectory() as videos:
            server = GymServer(make(timing_mode="realtime", tick_rate=200, video_dir=videos),
                               agent_address=("127.0.0.1", 0), host_address=("127.0.0.1", 0)).start()
            try:
                host = lambda path, body=None: call(server.host_url + path, "POST" if body is not None else "GET",
                                                    body, server.token)
                host("/reset", {})
                start = host("/state")[1]["tick"]
                time.sleep(0.1)
                host("/look")   # host calls (startup check, healthcheck) do not start the clock
                self.assertEqual(host("/state")[1]["tick"], start)
                first = call(server.agent_url + "/look")[1]["status"]
                self.assertIsNone(first["idle_ticks"])
                time.sleep(0.1)
                view = call(server.agent_url + "/act", "POST", {"keys": ["forward"], "frames": 2})[1]["status"]
                self.assertGreater(view["idle_ticks"], 0)   # the world ran while the "agent" thought
                self.assertGreaterEqual(view["tick"], first["tick"] + view["idle_ticks"] + 2)
                calls = [json.loads(line) for path in Path(videos).glob("*.agent_calls.jsonl")
                         for line in path.read_text().splitlines()]
                self.assertEqual([(c["call"], c["frames"]) for c in calls], [("look", None), ("act", 2)])
                self.assertEqual(calls[1]["idle_ticks"], view["idle_ticks"])
                self.assertLessEqual(calls[1]["seen_wall"], calls[1]["wall"])
                self.assertLessEqual(calls[1]["wall"], calls[1]["end_wall"])
            finally:
                server.close()


class GymServerTests(unittest.TestCase):
    def setUp(self):
        self.server = GymServer(make(max_episode_ticks=5), agent_address=("127.0.0.1", 0),
                                host_address=("127.0.0.1", 0)).start()
        self.agent, self.host, self.token = self.server.agent_url, self.server.host_url, self.server.token

    def tearDown(self):
        self.server.close()

    def host_call(self, path, body=None):
        return call(self.host + path, "POST" if body is not None else "GET", body, self.token)

    def test_agent_waits_for_host_reset(self):
        self.assertEqual(call(self.agent + "/look")[0], 409)
        self.assertEqual(self.host_call("/reset", {"seed": 1})[0], 200)
        code, view = call(self.agent + "/look")
        self.assertEqual(code, 200)
        image = cv2.imdecode(np.frombuffer(base64.b64decode(view["image_png"]), np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(image.shape, (36, 64, 3))
        self.assertNotIn("inventory", json.dumps(view["status"]))

    def test_act_sequence_and_keyframes(self):
        self.host_call("/reset", {})
        body = {"sequence": [{"keys": ["forward"], "frames": 2}, {"keys": ["jump"]}], "keyframes": True}
        code, view = call(self.agent + "/act", "POST", body)
        self.assertEqual(code, 200)
        self.assertEqual((view["status"]["executed_ticks"], view["status"]["executed_actions"]), (4, 2))  # + the release tick
        self.assertEqual(len(view["keyframes_png"]), 1)  # the last keyframe is image_png itself
        code, view = call(self.agent + "/act", "POST", {"sequence": [{"keys": ["forward"]}]})
        self.assertNotIn("keyframes_png", view)
        for bad in [{"sequence": [{"keys": ["forward"]}], "keys": ["jump"]},
                    {"sequence": [{"chat": "hi"}]}, {"sequence": []}, {"sequence": "forward"}]:
            with self.subTest(bad=bad):
                self.assertEqual(call(self.agent + "/act", "POST", bad)[0], 400)

    def test_agent_endpoint_has_no_privileged_routes(self):
        self.host_call("/reset", {})
        for method, path in [("GET", "/state"), ("POST", "/reset"), ("POST", "/pause"),
                             ("POST", "/save"), ("GET", "/video"), ("POST", "/shutdown")]:
            with self.subTest(path=path):
                self.assertEqual(call(self.agent + path, method, {} if method == "POST" else None)[0], 404)
        self.assertEqual(call(self.agent + "/act", "POST", {"chat": "/give @s diamond"})[0], 400)
        self.assertEqual(call(self.agent + "/act", "POST", {"keys": ["chat"]})[0], 400)
        self.assertEqual(call(self.agent + "/act", "POST", {"cursor": [5, 5], "keys": ["attack"]})[0], 400)

    def test_host_requires_token(self):
        self.assertEqual(call(self.host + "/state")[0], 401)
        self.assertEqual(call(self.host + "/state", token="wrong")[0], 401)
        self.host_call("/reset", {})
        code, state = self.host_call("/state")
        self.assertEqual((code, state["state"]["inventory"]), (200, {"diamond": 5}))

    def test_act_keys_and_episode_end(self):
        self.host_call("/reset", {})
        code, view = call(self.agent + "/act", "POST", {"keys": ["forward", "jump"], "camera": [0, 10],
                                                        "dwheel": 1, "frames": 2})
        self.assertEqual((code, view["status"]["executed_ticks"]), (200, 3))  # + the release tick
        *_, first, _, release = self.server.service.env._backend.calls
        self.assertEqual((first["forward"], first["jump"], first["back"]), (1, 1, 0))
        self.assertEqual(first["camera"].tolist(), [0, 10])
        self.assertEqual((release["forward"], release["jump"], release["camera"].tolist()), (0, 0, [0, 0]))
        code, view = call(self.agent + "/act", "POST", {"frames": 10})
        self.assertTrue(view["status"]["truncated"])
        self.assertEqual(call(self.agent + "/act", "POST", {})[0], 409)

    def test_host_pause_blocks_agent(self):
        self.host_call("/reset", {})
        self.host_call("/pause", {})
        before = len(self.server.service.env._backend.calls)
        code, body = call(self.agent + "/act", "POST", {"keys": ["forward"]})
        self.assertEqual(code, 409)
        self.assertEqual(len(self.server.service.env._backend.calls), before)
        self.assertTrue(call(self.agent + "/look")[1]["status"]["paused"])
        self.host_call("/resume", {})
        self.assertEqual(call(self.agent + "/act", "POST", {"keys": ["forward"]})[0], 200)

    def test_cursor_range_is_checked_in_agent_units(self):
        self.host_call("/reset", {})
        env = self.server.service.env
        env._backend.gui = True
        call(self.agent + "/act", "POST", {})
        self.assertEqual(call(self.agent + "/spec")[1]["cursor_range"], [63, 35])
        self.assertEqual(call(self.agent + "/act", "POST", {"cursor": [63, 35]})[0], 200)
        code, body = call(self.agent + "/act", "POST", {"cursor": [64, 10]})
        self.assertEqual(code, 400)
        self.assertIn("pixels", body["error"])
        with GymServer(make(cursor_units="normalized"), agent_address=("127.0.0.1", 0),
                       host_address=("127.0.0.1", 0)) as other:
            call(other.host_url + "/reset", "POST", {}, other.token)
            other.service.env._backend.gui = True
            call(other.agent_url + "/act", "POST", {})
            self.assertEqual(call(other.agent_url + "/spec")[1]["cursor_range"], [1000, 1000])
            self.assertEqual(call(other.agent_url + "/act", "POST", {"cursor": [1000, 500]})[0], 200)
            self.assertEqual(call(other.agent_url + "/act", "POST", {"cursor": [1001, 500]})[0], 400)

    def test_tool_text_states_cursor_units(self):
        mcp = McpServer(AgentClient(self.agent))
        act = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"][1]
        self.assertIn("PIXELS of the screenshot", act["description"])
        self.assertIn("63", act["inputSchema"]["properties"]["cursor"]["description"])
        self.server.service.env.cursor_units = "normalized"
        mcp._spec = None
        init = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}})["result"]
        self.assertIn("NORMALIZED to 0..1000", init["instructions"])

    def test_mcp_adapter_look_and_act(self):
        self.host_call("/reset", {})
        mcp = McpServer(AgentClient(self.agent))
        lines = [json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "act", "arguments": {"keys": ["forward"], "frames": 2}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "act", "arguments": {"keys": ["teleport"]}}},
        ]]
        out = io.StringIO()
        mcp.serve(io.StringIO("\n".join(lines) + "\n"), out)
        responses = {r["id"]: r for r in map(json.loads, out.getvalue().splitlines())}
        self.assertEqual(set(responses), {1, 2, 3, 4})
        self.assertEqual([t["name"] for t in responses[2]["result"]["tools"]], ["look", "act"])
        content = responses[3]["result"]["content"]
        self.assertEqual((content[0]["type"], content[0]["mimeType"]), ("image", "image/jpeg"))
        self.assertEqual(json.loads(content[1]["text"])["executed_ticks"], 3)
        self.assertTrue(responses[4]["result"]["isError"])


    def test_mcp_sequence_returns_keyframes_in_order(self):
        self.host_call("/reset", {})
        mcp = McpServer(AgentClient(self.agent))
        schema = next(t for t in mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
                      if t["name"] == "act")["inputSchema"]
        self.assertIn("sequence", schema["properties"])
        self.assertEqual(set(schema["properties"]["sequence"]["items"]["properties"]),
                         {"keys", "camera", "cursor", "dwheel", "frames"})
        content = mcp.call_tool("act", {"sequence": [{"keys": ["forward"]}, {"keys": ["jump"]},
                                                     {"frames": 2}], "keyframes": True})
        self.assertEqual([c["type"] for c in content],
                         ["text", "image", "text", "image", "text", "image", "text"])
        self.assertEqual(content[0]["text"], "after action 1:")
        self.assertEqual(json.loads(content[-1]["text"])["executed_actions"], 3)


class VisualStateTests(unittest.TestCase):
    """Hybrid visual setting: off leaves every agent-facing output unchanged; on adds the text state."""
    def serve(self, **kwargs):
        server = GymServer(make(**kwargs), agent_address=("127.0.0.1", 0), host_address=("127.0.0.1", 0)).start()
        self.addCleanup(server.close)
        call(server.host_url + "/reset", "POST", {}, server.token)
        return server, McpServer(AgentClient(server.agent_url))

    def test_off_is_unchanged(self):
        server, mcp = self.serve()
        self.assertNotIn("visual_state", call(server.agent_url + "/spec")[1])
        init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
        self.assertIn("Nothing else about the game state is available to you.", init["instructions"])
        self.assertNotIn("STATE", init["instructions"])
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertNotIn("STATE", json.dumps(tools))
        view = call(server.agent_url + "/look")[1]
        self.assertEqual(set(view), {"image_png", "image_mime", "status"})
        self.assertNotIn("hud", view["status"])
        self.assertEqual([c["type"] for c in mcp.call_tool("act", {"frames": 2})], ["image", "text"])

    def test_on_adds_state_without_stepping(self):
        server, mcp = self.serve(visual_state=True)
        spec = call(server.agent_url + "/spec")[1]
        self.assertTrue(spec["visual_state"])
        init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
        self.assertNotIn("Nothing else about the game state", init["instructions"])
        self.assertIn("F3 debug screen", init["instructions"])
        tools = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertIn("STATE", tools[0]["description"])
        self.assertIn("STATE", tools[1]["description"])
        backend = server.service.env._backend
        before = len(backend.calls)
        look = mcp.call_tool("look", {})
        self.assertEqual(len(backend.calls), before)         # producing the state does not step the world
        self.assertEqual([c["type"] for c in look], ["image", "text", "text"])
        self.assertNotIn("hud", json.loads(look[1]["text"]))
        text = look[2]["text"]
        self.assertTrue(text.startswith("STATE (tick "))
        for expected in ["x 10.500, y 64.000, z -3.250 (block 10 64 -4)", "dimension: overworld", "biome: plains",
                         "facing: north (yaw -170.0, pitch 12.5)", "time: day 2, 1000/24000 (day)",
                         "health 20/20 | food 18/20 | saturation 2.5 | armor 2 | air 300/300 | xp level 1 (25% to next)",
                         "selected: hotbar.1 = oak_log x3 | offhand: empty", "hotbar: 1 oak_log x3",
                         "inventory (row.col): 1.2 stick x4", "armor: head leather_helmet x1, chest -",
                         "effects: speed 2 (1:05)",
                         "crosshair: block oak_log[axis=y] at 11 64 -5 (south face, in reach) | entity none",
                         "screen: none"]:
            self.assertIn(expected, text)
        act = mcp.call_tool("act", {"keys": ["forward"], "frames": 2})
        self.assertEqual([c["type"] for c in act], ["image", "text", "text"])
        self.assertIn(f"(tick {json.loads(act[1]['text'])['tick']})", act[2]["text"])

    def test_declined_read_is_not_an_environment_failure(self):
        server, mcp = self.serve(visual_state=True)
        backend = server.service.env._backend

        def declined():
            raise RuntimeError("HUD read failed: No world is ready")
        backend.hud = declined
        content = mcp.call_tool("act", {"frames": 1})
        self.assertIn("unavailable", content[-1]["text"])
        self.assertEqual(call(server.agent_url + "/look")[0], 200)


if __name__ == "__main__":
    unittest.main()
