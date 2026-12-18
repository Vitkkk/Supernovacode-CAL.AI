"""Servidor falso que imita a API do opencode v1 só para testar a ponte e a interface."""
import json, os, queue, subprocess, sys, threading, time, uuid
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

WS = os.environ["SN_WORKSPACE"]
TOOLS = os.environ["SN_TOOLS"]
clients = set(); lock = threading.Lock()
sessions = {}; messages = {}
ctr = [0]

def nid(prefix):
    ctr[0] += 1
    return f"{prefix}_{int(time.time()*1000):013d}{ctr[0]:04d}"

def pub(t, props):
    data = json.dumps({"type": t, "properties": props})
    with lock:
        for q in list(clients): q.put(data)

def now(): return int(time.time()*1000)

GAME = """<!doctype html><html><head><meta charset=utf-8><title>Voxel</title><style>html,body{margin:0;height:100%;background:#87b9ff}canvas{display:block;width:100%;height:100%}</style></head>
<body><canvas id=c></canvas><script>
const c=document.getElementById('c'),x=c.getContext('2d');let t=0;
function draw(){c.width=innerWidth;c.height=innerHeight;const w=c.width,h=c.height;
const g=x.createLinearGradient(0,0,0,h);g.addColorStop(0,'#5fa8ff');g.addColorStop(1,'#cfe6ff');x.fillStyle=g;x.fillRect(0,0,w,h);
const s=40;for(let i=0;i<w/s+2;i++){const hh=Math.floor(5+3*Math.sin((i+t)/4)+2*Math.sin((i+t)/1.7));for(let j=0;j<hh;j++){const y=h-(j+1)*s;x.fillStyle=j==hh-1?'#4caf50':(j>hh-4?'#8d5a2b':'#777');x.fillRect(i*s-(t*8%s),y,s-2,s-2);}}
x.fillStyle='#fff';x.font='bold 28px sans-serif';x.fillText('Mundo de blocos',24,48);}
addEventListener('keydown',e=>{if(e.key==='w')t+=2;draw()});draw();
</script></body></html>"""

def simulate(sid, text):
    um = {"id": nid("msg"), "sessionID": sid, "role": "user", "time": {"created": now()}}
    messages[sid].append({"info": um, "parts": []})
    pub("message.updated", {"info": um})
    up = {"id": nid("prt"), "sessionID": sid, "messageID": um["id"], "type": "text", "text": text}
    messages[sid][-1]["parts"].append(up); pub("message.part.updated", {"part": up})
    am = {"id": nid("msg"), "sessionID": sid, "role": "assistant", "time": {"created": now()}, "modelID": "big-pickle", "providerID": "opencode", "mode": "build", "path": {"cwd": WS, "root": WS}, "cost": 0, "tokens": {"input": 0, "output": 0, "reasoning": 0, "cache": {"read": 0, "write": 0}}}
    entry = {"info": am, "parts": []}; messages[sid].append(entry)
    pub("message.updated", {"info": am})
    def part(p):
        found = [i for i, x in enumerate(entry["parts"]) if x["id"] == p["id"]]
        if found: entry["parts"][found[0]] = p
        else: entry["parts"].append(p)
        pub("message.part.updated", {"part": p})
    r = {"id": nid("prt"), "sessionID": sid, "messageID": am["id"], "type": "reasoning", "text": "", "time": {"start": now()}}
    for w in "O usuário quer um jogo de blocos. Vou planejar, criar o index.html com canvas, testar com a prévia e corrigir.".split(" "):
        r = dict(r, text=r["text"] + w + " "); part(r); time.sleep(0.04)
    r["time"] = {"start": r["time"]["start"], "end": now()}; part(r)
    todos = [{"id": "1", "content": "Criar a pasta e o index.html", "status": "completed", "priority": "high"},
             {"id": "2", "content": "Desenhar o terreno de blocos", "status": "in_progress", "priority": "high"},
             {"id": "3", "content": "Testar e enviar a prévia", "status": "pending", "priority": "medium"}]
    part({"id": nid("prt"), "sessionID": sid, "messageID": am["id"], "type": "tool", "callID": "c1", "tool": "todowrite", "state": {"status": "completed", "input": {"todos": todos}, "output": json.dumps(todos), "title": "3 tarefas", "metadata": {}, "time": {"start": now(), "end": now()}}})
    os.makedirs(os.path.join(WS, "mundo-de-blocos"), exist_ok=True)
    fp = os.path.join(WS, "mundo-de-blocos", "index.html")
    wid = nid("prt")
    part({"id": wid, "sessionID": sid, "messageID": am["id"], "type": "tool", "callID": "c2", "tool": "write", "state": {"status": "running", "input": {"filePath": fp, "content": GAME}, "time": {"start": now()}}})
    time.sleep(0.5); open(fp, "w").write(GAME)
    part({"id": wid, "sessionID": sid, "messageID": am["id"], "type": "tool", "callID": "c2", "tool": "write", "state": {"status": "completed", "input": {"filePath": fp, "content": GAME}, "output": "", "title": "mundo-de-blocos/index.html", "metadata": {}, "time": {"start": now(), "end": now()}}})
    for send in (False, True):
        cmd = f"python {TOOLS}/preview.py mundo-de-blocos/ --keys w,w,w" + (" --send --caption 'Mundo de blocos com terreno ondulado'" if send else "")
        bid = nid("prt")
        part({"id": bid, "sessionID": sid, "messageID": am["id"], "type": "tool", "callID": bid, "tool": "bash", "state": {"status": "running", "input": {"command": cmd, "description": "Envia a prévia" if send else "Testa no navegador headless"}, "time": {"start": now()}}})
        out = subprocess.run(cmd, shell=True, cwd=WS, capture_output=True, text=True, env=os.environ)
        part({"id": bid, "sessionID": sid, "messageID": am["id"], "type": "tool", "callID": bid, "tool": "bash", "state": {"status": "completed", "input": {"command": cmd, "description": "Envia a prévia" if send else "Testa no navegador headless"}, "output": out.stdout + out.stderr, "title": cmd, "metadata": {}, "time": {"start": now(), "end": now()}}})
    t = {"id": nid("prt"), "sessionID": sid, "messageID": am["id"], "type": "text", "text": ""}
    final = "Pronto! Criei **mundo-de-blocos/** com um terreno de blocos em canvas.\n\n- Testei no navegador headless: sem erros no console\n- Mandei 2 prints como prévia\n\nControles: aperte `W` para andar. Baixe a pasta `mundo-de-blocos` pelo botão da prévia."
    for w in final.split(" "):
        t = dict(t, text=t["text"] + w + " "); part(t); time.sleep(0.02)
    part({"id": nid("prt"), "sessionID": sid, "messageID": am["id"], "type": "step-finish", "reason": "stop", "cost": 0, "tokens": {"input": 18234, "output": 2210, "reasoning": 340, "cache": {"read": 0, "write": 0}}})
    am["time"]["completed"] = now(); pub("message.updated", {"info": am})
    s = sessions[sid]; s["title"] = "Jogo de blocos no navegador"; s["time"]["updated"] = now()
    pub("session.updated", {"info": s})
    pub("session.idle", {"sessionID": sid})

class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def j(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get("Content-Length") or 0); return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def do_GET(self):
        p = self.path.split("?")[0]
        if p == "/event":
            q = queue.Queue();
            with lock: clients.add(q)
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            self.wfile.write(b'data: {"type":"server.connected","properties":{}}\n\n'); self.wfile.flush()
            try:
                while True:
                    try: d = q.get(timeout=10); self.wfile.write(f"data: {d}\n\n".encode())
                    except queue.Empty: self.wfile.write(b"\n")
                    self.wfile.flush()
            except Exception: pass
            finally:
                with lock: clients.discard(q)
            return
        if p == "/config/providers":
            return self.j(200, {"providers": [{"id": "opencode", "name": "OpenCode Zen", "models": {"big-pickle": {"id": "big-pickle", "name": "Big Pickle"}, "grok-code": {"id": "grok-code", "name": "Grok Code Fast 1"}}}], "default": {"opencode": "big-pickle"}})
        if p == "/agent":
            return self.j(200, [{"name": "build", "mode": "primary", "description": "Agente padrão"}, {"name": "plan", "mode": "primary", "description": "Só planeja"}, {"name": "general", "mode": "subagent"}])
        if p == "/session":
            return self.j(200, list(sessions.values()))
        parts = p.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "session" and parts[2] == "message":
            return self.j(200, messages.get(parts[1], []))
        self.j(404, {"error": "not found"})
    def do_POST(self):
        p = self.path.split("?")[0]; b = self.body()
        if p == "/session":
            sid = nid("ses"); s = {"id": sid, "title": "New session - x", "directory": WS, "time": {"created": now(), "updated": now()}, "version": "1.0.0", "projectID": "p"}
            sessions[sid] = s; messages[sid] = []; pub("session.created", {"info": s}); return self.j(200, s)
        parts = p.strip("/").split("/")
        if len(parts) == 3 and parts[2] == "message":
            text = " ".join(x.get("text", "") for x in b.get("parts", []) if x.get("type") == "text")
            simulate(parts[1], text); return self.j(200, messages[parts[1]][-1])
        if len(parts) == 3 and parts[2] == "abort":
            return self.j(200, True)
        self.j(404, {"error": "not found"})

ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("OC_PORT", "4096"))), H).serve_forever()
