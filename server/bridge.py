#!/usr/bin/env python3
"""Supernova Code — ponte entre o app e o `opencode serve`.

Só usa a biblioteca padrão do Python. Responsabilidades:
  * servir a interface (ui/index.html)
  * autenticar o app com um token (cookie HttpOnly depois do login)
  * repassar a API do opencode em /oc/*  (com a senha do opencode)
  * retransmitir os eventos do opencode em /sn/events (SSE com heartbeat)
  * enviar prompts em segundo plano (/sn/prompt/<sessão>) para o túnel não estourar o tempo
  * skills (CRUD em .opencode/skills), arquivos, download em .zip, prévias e sites ao vivo
"""
import base64
import http.client
import io
import json
import mimetypes
import os
import queue
import re
import secrets
import shutil
import socket
import threading
import time
import urllib.parse
import zipfile
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.1.0"

PORT = int(os.environ.get("SN_PORT", "7860"))
TOKEN = os.environ.get("SN_TOKEN") or secrets.token_urlsafe(16)
OC_HOST = os.environ.get("OC_HOST", "127.0.0.1")
OC_PORT = int(os.environ.get("OC_PORT", "4096"))
OC_PASSWORD = os.environ.get("OC_PASSWORD", "")
WORKSPACE = os.path.abspath(os.environ.get("SN_WORKSPACE", "/content/supernova/workspace"))
UI_FILE = os.environ.get("SN_UI", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "index.html"))
AGENTS_TEMPLATE = os.environ.get("SN_AGENTS_TEMPLATE", "")
SKILLS_DIR = os.path.join(WORKSPACE, ".opencode", "skills")
PREVIEW_DIR = os.path.join(WORKSPACE, ".supernova", "previews")
TRASH_DIR = os.path.join(WORKSPACE, ".supernova", "lixeira")

EFFORT = {
    "baixo": (
        "Esforço BAIXO: resolva do jeito mais direto. Teste só o essencial e responda rápido."
    ),
    "medio": (
        "Esforço MÉDIO: planeje em poucas linhas, implemente, rode os testes ou a prévia uma vez "
        "e corrija os erros que aparecerem antes de entregar."
    ),
    "alto": (
        "Esforço ALTO: planeje com cuidado antes de escrever código. Implemente por etapas, "
        "teste cada etapa, rode a prévia visual em modo de teste quantas vezes precisar, leia os "
        "erros do console e corrija tudo. Só entregue quando funcionar sem erros; no fim, envie a "
        "prévia com --send e diga qual pasta o usuário deve baixar."
    ),
}

SKIP_IN_ZIP = {"node_modules", ".git", ".opencode", ".supernova", "__pycache__", ".venv", "venv"}

# --------------------------------------------------------------------------- util

def log(*a):
    print(time.strftime("[%H:%M:%S]"), *a, flush=True)


def oc_headers(extra=None):
    h = {}
    if OC_PASSWORD:
        h["Authorization"] = "Basic " + base64.b64encode(f"opencode:{OC_PASSWORD}".encode()).decode()
    if extra:
        h.update(extra)
    return h


def oc_request(method, path, body=None, timeout=30):
    """Chamada simples ao opencode. Retorna (status, bytes, headers)."""
    conn = http.client.HTTPConnection(OC_HOST, OC_PORT, timeout=timeout)
    data = None
    headers = oc_headers()
    if body is not None:
        data = body if isinstance(body, (bytes, bytearray)) else json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=headers)
    r = conn.getresponse()
    out = r.read()
    hdrs = dict(r.getheaders())
    conn.close()
    return r.status, out, hdrs


def safe_rel(path):
    """Resolve um caminho relativo ao workspace sem deixar escapar dele."""
    path = (path or "").strip().lstrip("/")
    full = os.path.abspath(os.path.join(WORKSPACE, path))
    if full != WORKSPACE and not full.startswith(WORKSPACE + os.sep):
        raise ValueError("caminho fora do workspace")
    return full


SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def parse_frontmatter(text):
    meta = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            for line in text[3:end].splitlines():
                m = re.match(r"^([A-Za-z_][\w-]*)\s*:\s*(.*)$", line)
                if m:
                    v = m.group(2).strip()
                    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                        v = v[1:-1]
                    meta[m.group(1)] = v
    return meta


def list_skills():
    out = []
    if not os.path.isdir(SKILLS_DIR):
        return out
    for name in sorted(os.listdir(SKILLS_DIR)):
        f = os.path.join(SKILLS_DIR, name, "SKILL.md")
        if os.path.isfile(f):
            try:
                text = open(f, encoding="utf-8").read()
            except OSError:
                continue
            meta = parse_frontmatter(text)
            files = []
            for root, _dirs, fs in os.walk(os.path.join(SKILLS_DIR, name)):
                for x in fs:
                    rel = os.path.relpath(os.path.join(root, x), os.path.join(SKILLS_DIR, name))
                    if rel != "SKILL.md":
                        files.append(rel)
            out.append({
                "name": name,
                "title": meta.get("name", name),
                "description": meta.get("description", ""),
                "files": sorted(files),
                "updated": os.path.getmtime(f),
            })
    return out


def write_agents_md():
    """Gera o AGENTS.md do workspace a partir do modelo + índice de skills.

    O opencode lê o AGENTS.md da raiz automaticamente, então mesmo que a versão
    instalada não tenha a ferramenta nativa de skills o modelo sabe que elas existem.
    """
    if not AGENTS_TEMPLATE or not os.path.isfile(AGENTS_TEMPLATE):
        return
    tpl = open(AGENTS_TEMPLATE, encoding="utf-8").read()
    lines = []
    for s in list_skills():
        rel = os.path.relpath(os.path.join(SKILLS_DIR, s["name"], "SKILL.md"), WORKSPACE)
        lines.append(f"- **{s['name']}** (`{rel}`): {s['description']}")
    idx = "\n".join(lines) if lines else "- (nenhuma skill instalada)"
    tools_dir = os.environ.get("SN_TOOLS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
    with open(os.path.join(WORKSPACE, "AGENTS.md"), "w", encoding="utf-8") as fh:
        fh.write(tpl.replace("{{SKILLS}}", idx).replace("{{TOOLS_DIR}}", tools_dir))


# --------------------------------------------------------------------------- eventos

class Hub:
    """Distribui eventos (do opencode e da própria ponte) para os apps conectados."""

    def __init__(self):
        self.lock = threading.Lock()
        self.clients = set()
        self.upstream_ok = False
        self.last_prompt_session = None

    def add(self):
        q = queue.Queue(maxsize=5000)
        with self.lock:
            self.clients.add(q)
        return q

    def remove(self, q):
        with self.lock:
            self.clients.discard(q)

    def publish(self, event):
        data = event if isinstance(event, str) else json.dumps(event, ensure_ascii=False)
        with self.lock:
            dead = []
            for q in self.clients:
                try:
                    q.put_nowait(data)
                except queue.Full:
                    dead.append(q)
            for q in dead:
                self.clients.discard(q)


HUB = Hub()


def upstream_reader():
    """Uma única conexão ao /event do opencode, reconectando para sempre."""
    while True:
        try:
            conn = http.client.HTTPConnection(OC_HOST, OC_PORT, timeout=None)
            conn.request("GET", "/event", headers=oc_headers({"Accept": "text/event-stream"}))
            r = conn.getresponse()
            if r.status != 200:
                raise RuntimeError(f"/event respondeu {r.status}")
            HUB.upstream_ok = True
            HUB.publish({"type": "supernova.upstream", "properties": {"ok": True}})
            buf = []
            while True:
                line = r.readline()
                if not line:
                    raise RuntimeError("conexão de eventos fechada")
                line = line.decode("utf-8", "replace").rstrip("\r\n")
                if line.startswith("data:"):
                    buf.append(line[5:].lstrip())
                elif line == "":
                    if buf:
                        payload = "\n".join(buf)
                        buf = []
                        track_event(payload)
                        HUB.publish(payload)
        except Exception as e:  # noqa: BLE001
            if HUB.upstream_ok:
                log("eventos do opencode caíram:", e)
                HUB.publish({"type": "supernova.upstream", "properties": {"ok": False}})
            HUB.upstream_ok = False
            time.sleep(2)


def track_event(payload):
    try:
        ev = json.loads(payload)
    except ValueError:
        return
    t = ev.get("type", "")
    if t in ("session.idle",):
        pass  # o app cuida do estado de cada sessão


def preview_watcher():
    """Avisa o app quando o preview.py grava uma prévia nova."""
    seen = set()
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    for f in os.listdir(PREVIEW_DIR):
        seen.add(f)
    while True:
        try:
            for f in sorted(os.listdir(PREVIEW_DIR)):
                if f in seen or not f.endswith(".json"):
                    continue
                seen.add(f)
                path = os.path.join(PREVIEW_DIR, f)
                try:
                    meta = json.load(open(path, encoding="utf-8"))
                except (OSError, ValueError):
                    seen.discard(f)  # ainda sendo escrito
                    continue
                if not meta.get("sessionID") and HUB.last_prompt_session:
                    meta["sessionID"] = HUB.last_prompt_session
                    json.dump(meta, open(path, "w", encoding="utf-8"), ensure_ascii=False)
                meta["id"] = f[:-5]
                HUB.publish({"type": "supernova.preview", "properties": meta})
        except OSError:
            pass
        time.sleep(1)


def list_previews(session=None):
    out = []
    if not os.path.isdir(PREVIEW_DIR):
        return out
    for f in sorted(os.listdir(PREVIEW_DIR)):
        if not f.endswith(".json"):
            continue
        try:
            meta = json.load(open(os.path.join(PREVIEW_DIR, f), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        meta["id"] = f[:-5]
        if session and meta.get("sessionID") != session:
            continue
        out.append(meta)
    return out


# --------------------------------------------------------------------------- prompt

def send_prompt(session_id, body):
    """Roda o POST /session/<id>/message em segundo plano (ele só volta no fim)."""
    HUB.last_prompt_session = session_id
    try:
        conn = http.client.HTTPConnection(OC_HOST, OC_PORT, timeout=None)
        conn.request(
            "POST",
            f"/session/{urllib.parse.quote(session_id)}/message",
            body=json.dumps(body).encode(),
            headers=oc_headers({"Content-Type": "application/json"}),
        )
        r = conn.getresponse()
        data = r.read()
        conn.close()
        if r.status >= 400:
            msg = data.decode("utf-8", "replace")[:800]
            log("prompt falhou", r.status, msg)
            HUB.publish({
                "type": "supernova.error",
                "properties": {"sessionID": session_id, "message": f"O opencode recusou a mensagem ({r.status}): {msg}"},
            })
    except Exception as e:  # noqa: BLE001
        HUB.publish({
            "type": "supernova.error",
            "properties": {"sessionID": session_id, "message": f"Falha ao falar com o opencode: {e}"},
        })


def build_prompt_body(req):
    parts = []
    text = (req.get("text") or "").strip()
    if text:
        parts.append({"type": "text", "text": text})
    for att in req.get("attachments") or []:
        url = att.get("url", "")
        if url.startswith("data:"):
            parts.append({
                "type": "file",
                "mime": att.get("mime") or url[5:url.find(";")] or "application/octet-stream",
                "filename": att.get("filename") or "anexo",
                "url": url,
            })
    body = {"parts": parts}
    if req.get("model") and req["model"].get("providerID") and req["model"].get("modelID"):
        body["model"] = {"providerID": req["model"]["providerID"], "modelID": req["model"]["modelID"]}
    if req.get("agent"):
        body["agent"] = req["agent"]
    effort = EFFORT.get(req.get("effort") or "medio")
    if effort:
        body["system"] = effort
    return body


# --------------------------------------------------------------------------- zip

def zip_path(full):
    buf = io.BytesIO()
    base = os.path.dirname(full)
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        if os.path.isfile(full):
            z.write(full, os.path.basename(full))
        else:
            for root, dirs, files in os.walk(full):
                dirs[:] = [d for d in dirs if d not in SKIP_IN_ZIP]
                for f in files:
                    p = os.path.join(root, f)
                    z.write(p, os.path.relpath(p, base))
    return buf.getvalue()


# --------------------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "SupernovaBridge/" + VERSION
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # silencia o log padrão
        pass

    # ---- auth
    def _cookie_token(self):
        raw = self.headers.get("Cookie")
        if not raw:
            return None
        c = SimpleCookie()
        try:
            c.load(raw)
        except Exception:  # noqa: BLE001
            return None
        return c["sn_token"].value if "sn_token" in c else None

    def _authed(self, query):
        tok = self.headers.get("X-Supernova-Token") or self._cookie_token() or (query.get("t", [None])[0])
        return tok is not None and secrets.compare_digest(str(tok), TOKEN)

    def _cookie_header(self):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto", "").lower() == "https" else ""
        return f"sn_token={TOKEN}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000{secure}"

    # ---- respostas
    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, obj, headers=None):
        self._send(code, json.dumps(obj, ensure_ascii=False), headers=headers)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def _jbody(self):
        raw = self._body()
        if not raw:
            return {}
        try:
            return json.loads(raw)
        except ValueError:
            return {}

    # ---- roteamento
    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_PUT(self):
        self._route()

    def do_PATCH(self):
        self._route()

    def do_DELETE(self):
        self._route()

    def _route(self):
        u = urllib.parse.urlsplit(self.path)
        path = u.path
        query = urllib.parse.parse_qs(u.query)
        try:
            if path in ("/", "/index.html"):
                return self._serve_ui()
            if path == "/sn/ping":
                return self._json(200, {"ok": True, "auth": self._authed(query), "version": VERSION})
            if path == "/sn/login" and self.command == "POST":
                tok = str(self._jbody().get("token", ""))
                if tok and secrets.compare_digest(tok, TOKEN):
                    return self._json(200, {"ok": True}, headers={"Set-Cookie": self._cookie_header()})
                return self._json(401, {"ok": False, "error": "Código de acesso inválido."})

            if not self._authed(query):
                return self._json(401, {"error": "não autenticado"})
            extra = {}
            if query.get("t") and not self._cookie_token():
                extra["Set-Cookie"] = self._cookie_header()
            self._extra_headers = extra

            if path == "/sn/info":
                return self._info()
            if path == "/sn/events":
                return self._events()
            if path.startswith("/sn/prompt/") and self.command == "POST":
                sid = urllib.parse.unquote(path[len("/sn/prompt/"):])
                body = build_prompt_body(self._jbody())
                if not body["parts"]:
                    return self._json(400, {"error": "mensagem vazia"})
                threading.Thread(target=send_prompt, args=(sid, body), daemon=True).start()
                return self._json(202, {"queued": True})
            if path == "/sn/skills" and self.command == "GET":
                return self._json(200, list_skills())
            if path.startswith("/sn/skills/"):
                return self._skill(urllib.parse.unquote(path[len("/sn/skills/"):]))
            if path == "/sn/files":
                return self._files(query)
            if path == "/sn/download":
                return self._download(query)
            if path == "/sn/previews":
                return self._json(200, list_previews(query.get("session", [None])[0]))
            if path.startswith("/sn/preview/"):
                return self._preview_file(path[len("/sn/preview/"):])
            if path.startswith("/site/"):
                return self._site(path[len("/site/"):])
            if path.startswith("/live/"):
                return self._live(path, u.query)
            if path.startswith("/oc/"):
                return self._proxy(path[3:], u.query)
            return self._json(404, {"error": "rota desconhecida"})
        except ValueError as e:
            return self._json(400, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError):
            return None
        except Exception as e:  # noqa: BLE001
            log("erro", self.command, path, repr(e))
            try:
                return self._json(500, {"error": str(e)})
            except Exception:  # noqa: BLE001
                return None

    # ---- páginas
    def _serve_ui(self):
        try:
            html = open(UI_FILE, "rb").read()
        except OSError:
            return self._send(500, "ui/index.html não encontrado", "text/plain; charset=utf-8")
        return self._send(200, html, "text/html; charset=utf-8")

    def _info(self):
        oc = {"ok": False}
        try:
            st, data, _ = oc_request("GET", "/config/providers", timeout=5)
            oc["ok"] = st == 200
            oc["status"] = st
        except Exception as e:  # noqa: BLE001
            oc["error"] = str(e)
        return self._json(200, {
            "version": VERSION,
            "workspace": WORKSPACE,
            "opencode": oc,
            "events": HUB.upstream_ok,
            "efforts": list(EFFORT.keys()),
        }, headers=self._extra_headers)

    def _events(self):
        q = HUB.add()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "keep-alive")
        for k, v in self._extra_headers.items():
            self.send_header(k, v)
        self.end_headers()
        try:
            hello = {"type": "supernova.hello", "properties": {"upstream": HUB.upstream_ok, "version": VERSION}}
            self.wfile.write(f"data: {json.dumps(hello)}\n\n".encode())
            self.wfile.flush()
            while True:
                try:
                    data = q.get(timeout=15)
                    self.wfile.write(("data: " + data.replace("\n", "\ndata: ") + "\n\n").encode("utf-8"))
                except queue.Empty:
                    self.wfile.write(b": hb\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            HUB.remove(q)
            self.close_connection = True

    def _skill(self, name):
        if not SKILL_NAME.match(name or ""):
            raise ValueError("Nome de skill inválido: use letras minúsculas, números e hífen.")
        d = os.path.join(SKILLS_DIR, name)
        f = os.path.join(d, "SKILL.md")
        if self.command == "GET":
            if not os.path.isfile(f):
                return self._json(404, {"error": "skill não encontrada"})
            return self._json(200, {"name": name, "content": open(f, encoding="utf-8").read()})
        if self.command == "PUT":
            content = str(self._jbody().get("content", ""))
            if not content.strip():
                raise ValueError("O SKILL.md está vazio.")
            meta = parse_frontmatter(content)
            if not meta.get("description"):
                raise ValueError("Falta o campo description no cabeçalho (frontmatter) do SKILL.md.")
            os.makedirs(d, exist_ok=True)
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(content if content.endswith("\n") else content + "\n")
            write_agents_md()
            return self._json(200, {"ok": True, "skills": list_skills()})
        if self.command == "DELETE":
            if os.path.isdir(d):
                os.makedirs(TRASH_DIR, exist_ok=True)
                shutil.move(d, os.path.join(TRASH_DIR, f"{name}-{int(time.time())}"))
            write_agents_md()
            return self._json(200, {"ok": True, "skills": list_skills()})
        return self._json(405, {"error": "método não suportado"})

    def _files(self, query):
        rel = query.get("path", [""])[0]
        full = safe_rel(rel)
        if not os.path.isdir(full):
            raise ValueError("não é uma pasta")
        items = []
        for name in sorted(os.listdir(full), key=str.lower):
            if name.startswith(".") or name == "AGENTS.md":
                continue
            p = os.path.join(full, name)
            st = os.stat(p)
            items.append({
                "name": name,
                "path": os.path.relpath(p, WORKSPACE),
                "dir": os.path.isdir(p),
                "size": st.st_size,
                "mtime": st.st_mtime,
            })
        items.sort(key=lambda x: (not x["dir"], -x["mtime"]))
        return self._json(200, {"path": os.path.relpath(full, WORKSPACE), "items": items})

    def _download(self, query):
        rel = query.get("path", [""])[0]
        full = safe_rel(rel)
        if full == WORKSPACE:
            raise ValueError("escolha uma pasta de projeto")
        if not os.path.exists(full):
            return self._json(404, {"error": "não encontrado"})
        name = os.path.basename(full.rstrip(os.sep)) or "projeto"
        data = zip_path(full)
        ascii_name = re.sub(r"[^A-Za-z0-9._-]+", "_", name) or "projeto"
        disp = f"attachment; filename=\"{ascii_name}.zip\"; filename*=UTF-8''{urllib.parse.quote(name)}.zip"
        return self._send(200, data, "application/zip", {"Content-Disposition": disp, **self._extra_headers})

    def _preview_file(self, name):
        name = os.path.basename(urllib.parse.unquote(name))
        p = os.path.join(PREVIEW_DIR, name)
        if not os.path.isfile(p):
            return self._json(404, {"error": "prévia não encontrada"})
        ctype = mimetypes.guess_type(p)[0] or "application/octet-stream"
        return self._send(200, open(p, "rb").read(), ctype, {"Cache-Control": "max-age=86400"})

    def _site(self, rest):
        """Serve arquivos estáticos de um projeto para jogar a prévia ao vivo."""
        rest = urllib.parse.unquote(rest)
        full = safe_rel(rest)
        if os.path.isdir(full):
            if not rest.endswith("/"):
                return self._send(302, b"", "text/plain", {"Location": "/site/" + urllib.parse.quote(rest) + "/"})
            full = os.path.join(full, "index.html")
        if not os.path.isfile(full):
            return self._send(404, "Arquivo não encontrado neste projeto.", "text/plain; charset=utf-8")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js") or full.endswith(".mjs"):
            ctype = "text/javascript; charset=utf-8"
        return self._send(200, open(full, "rb").read(), ctype, self._extra_headers)

    def _live(self, path, qs):
        m = re.match(r"^/live/(\d{2,5})(/.*)?$", path)
        if not m:
            raise ValueError("use /live/<porta>/")
        port = int(m.group(1))
        if port in (PORT, OC_PORT) or port < 1024:
            raise ValueError("porta não permitida")
        sub = m.group(2) or "/"
        return self._forward("127.0.0.1", port, sub + (("?" + qs) if qs else ""), auth=False)

    def _proxy(self, sub, qs):
        return self._forward(OC_HOST, OC_PORT, sub + (("?" + qs) if qs else ""), auth=True)

    def _forward(self, host, port, target, auth):
        body = self._body() if self.command in ("POST", "PUT", "PATCH", "DELETE") else None
        headers = {"Accept": self.headers.get("Accept", "*/*")}
        if self.headers.get("Content-Type"):
            headers["Content-Type"] = self.headers["Content-Type"]
        if auth:
            headers.update(oc_headers())
        try:
            conn = http.client.HTTPConnection(host, port, timeout=120)
            conn.request(self.command, target, body=body, headers=headers)
            r = conn.getresponse()
            data = r.read()
            conn.close()
        except (ConnectionRefusedError, socket.timeout, OSError) as e:
            return self._json(502, {"error": f"serviço em {host}:{port} indisponível: {e}"})
        ctype = r.getheader("Content-Type") or "application/octet-stream"
        return self._send(r.status, data, ctype, self._extra_headers)


def main():
    os.makedirs(WORKSPACE, exist_ok=True)
    os.makedirs(SKILLS_DIR, exist_ok=True)
    os.makedirs(PREVIEW_DIR, exist_ok=True)
    write_agents_md()
    threading.Thread(target=upstream_reader, daemon=True).start()
    threading.Thread(target=preview_watcher, daemon=True).start()
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.daemon_threads = True
    log(f"Supernova bridge {VERSION} em http://127.0.0.1:{PORT}  (workspace: {WORKSPACE})")
    srv.serve_forever()


if __name__ == "__main__":
    main()
