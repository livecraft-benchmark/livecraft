"""Play and debug a world live in the browser: video, keyboard/mouse, host console, state.

    python -m livecraft.live --map maze/amazeing --gl egl --port 8800
    python -m livecraft.live --world path/to/world_or.zip
    python -m livecraft.live --seed 42                      # new world

Open http://127.0.0.1:8800 (from another machine: ssh -L 8800:localhost:8800 <host>).
The game runs at 20 ticks/s with whatever keys and mouse buttons the page holds.
Click the picture to capture the mouse (camera); on a screen (inventory, chest) the mouse
moves the in-game cursor directly. The console runs host commands (cheats; not for agents),
so the server binds to localhost only.
"""
import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np

from .gym_env import BUTTONS, MinecraftEnv
from .maps import BROKEN_PACKS, world_dir
DEGREES_PER_PIXEL = 0.15  # mouse sensitivity of the env's camera mapping (20/3 px per degree)
CURSOR_PIXELS_PER_DEGREE = 20 / 3


class LiveGame:
    """Owns the env and a 20 Hz tick loop driven by the browser's input state."""

    def __init__(self, args):
        self.args = args
        self.lock = threading.RLock()       # serialises env steps and host commands
        self.keys, self.buttons = set(), set()
        self.camera = np.zeros(2)           # accumulated [pitch, yaw] degrees since last tick
        self.wheel = 0.0
        self.cursor_target = None           # screenshot pixels while a screen is open
        self.paused = False
        self.single_steps = 0
        self.frame_jpeg = b""
        self.frame_id = 0
        self.frame_ready = threading.Condition()
        self.tick_ms = 0.0
        self.env = None
        self.load()
        threading.Thread(target=self.loop, name="live-tick", daemon=True).start()

    # -- world ------------------------------------------------------------------
    def load(self):
        with self.lock:
            if self.env is not None:
                self.env.close()
            a = self.args
            world = a.world
            if a.map:
                world = world_dir(a.map)
                if world is None:
                    raise FileNotFoundError(f"No world for map {a.map}")
            self.env = MinecraftEnv(resolution=tuple(a.resolution), gui_scale=a.gui_scale, gl=a.gl, gpu=a.gpu,
                                    world_path=None if world is None else str(world),
                                    world_resource_pack=not (a.no_world_pack or a.map in BROKEN_PACKS),
                                    video_dir=a.video_dir, max_action_ticks=400)
            obs, _ = self.env.reset(seed=a.seed)
            for command in a.setup:
                self.command(command)
            self.publish(obs["image"])

    def command(self, text):
        with self.lock:
            reply = self.env._backend._mc.bridge.request("command", command=text)[0]
        return {"command": text, "success": reply.get("success"), "result": reply.get("result"),
                "messages": reply.get("messages", [])}

    # -- input / tick -------------------------------------------------------------
    def set_input(self, data):
        with self.lock:
            self.keys = {k for k in data.get("keys", []) if k in BUTTONS and k not in {"attack", "use", "pickItem"}}
            self.buttons = {b for b in data.get("buttons", []) if b in {"attack", "use", "pickItem"}}
            self.camera += np.array([data.get("dy", 0.0), data.get("dx", 0.0)]) * DEGREES_PER_PIXEL
            self.wheel += float(data.get("wheel", 0.0))
            cursor = data.get("cursor")
            self.cursor_target = None if cursor is None else np.array(cursor, dtype=float)

    def next_action(self):
        action = {k: 1 for k in self.keys | self.buttons}
        state = self.env._state
        if self.env._cursor is not None:
            # On a screen move the cursor relatively (camera) so held buttons drag instead of releasing.
            camera = np.zeros(2)
            if self.cursor_target is not None:
                scale = CURSOR_PIXELS_PER_DEGREE * int(state.get("gui_scale", self.env.gui_scale))
                delta = self.cursor_target - self.env._cursor
                camera = np.array([delta[1], delta[0]]) / scale
            self.camera[:] = 0
        else:
            camera, self.camera = self.camera, np.zeros(2)
        action["camera"] = np.clip(camera, -180, 180).astype(np.float32).tolist()
        if self.wheel:
            action["dwheel"] = [float(np.clip(self.wheel, -10, 10))]
            self.wheel = 0.0
        return action

    def loop(self):
        while True:
            start = time.monotonic()
            with self.lock:
                if self.env is not None and (not self.paused or self.single_steps):
                    self.single_steps = max(0, self.single_steps - 1)
                    try:
                        obs, *_ = self.env.step(self.next_action())
                        self.publish(obs["image"])
                    except Exception as exc:  # keep the page alive; show the error in the console
                        print("tick failed:", exc, flush=True)
                        self.paused = True
            self.tick_ms = (time.monotonic() - start) * 1000
            time.sleep(max(0.0, 1 / 20 - (time.monotonic() - start)))

    def publish(self, image):
        ok, jpeg = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self.frame_ready:
                self.frame_jpeg = jpeg.tobytes()
                self.frame_id += 1
                self.frame_ready.notify_all()

    def state(self):
        s = self.env.evaluation.read_state()
        inner = s["state"]
        return {"tick": s["tick"], "paused": self.paused, "tick_ms": round(self.tick_ms, 1),
                "pos": [round(v, 2) for v in inner.get("pos", [])], "yaw": round(inner.get("yaw", 0), 1),
                "pitch": round(inner.get("pitch", 0), 1), "health": inner.get("health"), "food": inner.get("food"),
                "dimension": inner.get("dimension"), "screen": inner.get("screen"),
                "cursor": None if self.env._cursor is None else [round(v) for v in self.env._cursor],
                "selected_slot": inner.get("selected_slot"),
                "inventory": [f"{i['slot']}: {i['item'].removeprefix('minecraft:')} x{i['count']}"
                              for i in inner.get("inventory", [])],
                "container": inner.get("container"),
                "resolution": list(self.env.resolution)}


def make_handler(game):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_json(self, body, code=200):
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/":
                data = PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif self.path == "/stream":
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.end_headers()
                seen = -1
                try:
                    while True:
                        with game.frame_ready:
                            game.frame_ready.wait_for(lambda: game.frame_id != seen, timeout=1.0)
                            seen, jpeg = game.frame_id, game.frame_jpeg
                        self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                         + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
                except (BrokenPipeError, ConnectionResetError):
                    return
            elif self.path == "/state":
                try:
                    self.send_json(game.state())
                except Exception as exc:
                    self.send_json({"error": str(exc)}, 409)
            else:
                self.send_json({"error": "not found"}, 404)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                if self.path == "/input":
                    game.set_input(body)
                    self.send_json({"ok": True})
                elif self.path == "/command":
                    self.send_json(game.command(body["command"]))
                elif self.path == "/control":
                    action = body.get("action")
                    if action == "pause":
                        game.paused = True
                    elif action == "resume":
                        game.paused = False
                    elif action == "step":
                        game.paused, game.single_steps = True, game.single_steps + int(body.get("ticks", 1))
                    elif action == "reload":
                        game.load()
                    self.send_json({"paused": game.paused})
                else:
                    self.send_json({"error": "not found"}, 404)
            except Exception as exc:
                self.send_json({"error": str(exc)}, 500)

    return Handler


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>LiveCraft live</title>
<style>
body{margin:0;background:#1e1f22;color:#ddd;font:13px/1.4 system-ui,sans-serif;display:flex;gap:12px;padding:12px}
#left{flex:0 0 auto} #right{flex:1;min-width:320px;display:flex;flex-direction:column;gap:8px}
#view{display:block;border:2px solid #444;cursor:crosshair;max-width:70vw}
#view.locked{border-color:#4caf50} .bar{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}
button{background:#333;color:#ddd;border:1px solid #555;border-radius:4px;padding:4px 8px;cursor:pointer}
button:hover{background:#444} pre{margin:0;white-space:pre-wrap}
#console{height:260px;overflow:auto;background:#111;border:1px solid #333;padding:6px}
#cmd{width:100%;box-sizing:border-box;background:#111;color:#eee;border:1px solid #555;padding:6px;font-family:monospace}
#state{background:#111;border:1px solid #333;padding:6px;max-height:300px;overflow:auto}
.ok{color:#8bc34a}.bad{color:#ef5350}.dim{color:#888}
</style></head><body>
<div id="left">
 <img id="view" src="/stream" draggable="false">
 <div class="bar">
  <button onclick="ctl('pause')">⏸ Pause</button><button onclick="ctl('resume')">▶ Resume</button>
  <button onclick="ctl('step',1)">Step 1 tick</button><button onclick="ctl('step',20)">Step 20 ticks</button>
  <button onclick="tap('ESC')">Esc key</button><button onclick="tap('inventory')">E Inventory</button>
  <button onclick="if(confirm('Reload the world?'))ctl('reload')">↻ Reload</button>
 </div>
 <div class="dim" style="margin-top:6px">Click the view to lock the mouse and look around (Esc unlocks and sends Esc). WASD moves, Space jumps, Shift sneaks, Ctrl or R sprints,
 E inventory, Q drop, F offhand, 1–9 hotbar, scroll wheel to switch; left click attacks, right click uses, middle click picks. While a GUI is open the mouse moves the game cursor directly.</div>
</div>
<div id="right">
 <div id="state">…</div>
 <div class="bar">
  <button onclick="run('gamemode creative @s')">Creative</button><button onclick="run('gamemode adventure @s')">Adventure</button>
  <button onclick="run('gamemode survival @s')">Survival</button><button onclick="run('gamemode spectator @s')">Spectator</button>
  <button onclick="run('time set day')">Day</button><button onclick="run('effect give @s night_vision infinite 0 true')">Night vision</button>
  <button onclick="run('scoreboard objectives list')">Scoreboard</button><button onclick="run('data get entity @s Tags')">Tags</button>
  <button onclick="run('data get entity @s SpawnX')">Spawn X</button>
 </div>
 <div id="console"></div>
 <input id="cmd" placeholder="host command, Enter to run (Up/Down for history), e.g. tp @s 0 64 0 / scoreboard players get @s level">
</div>
<script>
const KEYMAP={KeyW:'forward',KeyS:'back',KeyA:'left',KeyD:'right',Space:'jump',ShiftLeft:'sneak',ShiftRight:'sneak',
 ControlLeft:'sprint',KeyR:'sprint',KeyE:'inventory',KeyQ:'drop',KeyF:'swapHands',Escape:'ESC'};
for(let i=1;i<=9;i++)KEYMAP['Digit'+i]='hotbar.'+i;
const MB={0:'attack',1:'pickItem',2:'use'};
const view=document.getElementById('view'), con=document.getElementById('console'), cmd=document.getElementById('cmd');
let keys=new Set(), buttons=new Set(), dx=0, dy=0, wheel=0, cursor=null, gui=false, res=[960,540], history=[], hi=0;
const typing=()=>document.activeElement===cmd;
document.addEventListener('keydown',e=>{ if(typing())return; const k=KEYMAP[e.code]; if(k){keys.add(k);e.preventDefault();}});
document.addEventListener('keyup',e=>{ const k=KEYMAP[e.code]; if(k){keys.delete(k);} });
window.addEventListener('blur',()=>{keys.clear();buttons.clear();});
view.addEventListener('contextmenu',e=>e.preventDefault());
view.addEventListener('mousedown',e=>{ e.preventDefault(); cmd.blur();
  if(!gui && document.pointerLockElement!==view){view.requestPointerLock();return;}
  if(MB[e.button])buttons.add(MB[e.button]); });
document.addEventListener('mouseup',e=>{ if(MB[e.button])buttons.delete(MB[e.button]); });
document.addEventListener('mousemove',e=>{
  if(document.pointerLockElement===view){dx+=e.movementX;dy+=e.movementY;}
  else if(gui){const r=view.getBoundingClientRect(); cursor=[(e.clientX-r.left)*res[0]/r.width,(e.clientY-r.top)*res[1]/r.height];}
});
view.addEventListener('wheel',e=>{e.preventDefault();wheel+=e.deltaY>0?-1:1;},{passive:false});
document.addEventListener('pointerlockchange',()=>{ view.classList.toggle('locked',document.pointerLockElement===view);
  if(document.pointerLockElement!==view){ buttons.clear(); } });
async function post(path,body){const r=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});return r.json();}
setInterval(()=>{ const body={keys:[...keys],buttons:[...buttons],dx,dy,wheel,cursor:gui?cursor:null}; dx=dy=wheel=0; post('/input',body).catch(()=>{}); },33);
function log(html){con.insertAdjacentHTML('beforeend',html);con.scrollTop=con.scrollHeight;}
function esc(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
async function run(c){ c=c.replace(/^\//,''); log('<div>&gt; '+esc(c)+'</div>');
  const r=await post('/command',{command:c}); const ok=r.success;
  log('<pre class="'+(ok?'ok':'bad')+'">'+esc((r.messages||[]).join('\n')||(r.error||'(no output)'))+'  [result '+r.result+']</pre>'); }
cmd.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&cmd.value.trim()){history.push(cmd.value);hi=history.length;run(cmd.value.trim());cmd.value='';}
  else if(e.key==='ArrowUp'&&hi>0){cmd.value=history[--hi];e.preventDefault();}
  else if(e.key==='ArrowDown'){hi=Math.min(history.length,hi+1);cmd.value=history[hi]||'';e.preventDefault();}
  e.stopPropagation(); });
function tap(k){ keys.add(k); setTimeout(()=>keys.delete(k),120); }  // browsers swallow Esc while the mouse is captured
async function ctl(action,ticks){ const r=await post('/control',{action,ticks}); log('<div class="dim">['+action+'] paused='+r.paused+'</div>'); }
async function poll(){ try{ const s=await (await fetch('/state')).json(); if(!s.error){
   gui=!!s.screen; res=s.resolution; if(gui&&document.pointerLockElement===view)document.exitPointerLock();
   document.getElementById('state').innerHTML='<pre>'+esc(
    `tick ${s.tick}${s.paused?'  [PAUSED]':''}   ${s.tick_ms} ms/tick\npos ${s.pos.join(' ')}   yaw ${s.yaw} pitch ${s.pitch}   ${s.dimension}\n`+
    `health ${s.health}  food ${s.food}  slot ${s.selected_slot}\nscreen ${s.screen||'-'}${s.cursor?'  cursor '+s.cursor.join(','):''}${s.container?'  '+s.container:''}\n`+
    `inventory:\n  ${s.inventory.join('\n  ')||'(empty)'}`)+'</pre>'; } }catch(e){} setTimeout(poll,250); }
poll();
</script></body></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--map", help="dataset map id, e.g. maze/amazeing")
    source.add_argument("--world", help="world folder or ZIP")
    parser.add_argument("--seed", type=int, default=0, help="seed for a new world (no --map/--world)")
    parser.add_argument("--setup", action="append", default=[], help="host command after loading (repeatable)")
    parser.add_argument("--resolution", type=int, nargs=2, default=[960, 540])
    parser.add_argument("--gui-scale", type=int, default=2)
    parser.add_argument("--gl", choices=["software", "egl"], default="egl")
    parser.add_argument("--gpu", type=int, default=0)
    parser.add_argument("--no-world-pack", action="store_true", help="drop the map's bundled resources.zip")
    parser.add_argument("--video-dir", help="also record the session (every tick + actions)")
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8800)
    args = parser.parse_args(argv)
    game = LiveGame(args)
    server = ThreadingHTTPServer((args.bind, args.port), make_handler(game))
    print(f"live: http://{args.bind}:{args.port}  (ssh -L {args.port}:localhost:{args.port} <this host>)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        with game.lock:
            game.env.close()


if __name__ == "__main__":
    main()
