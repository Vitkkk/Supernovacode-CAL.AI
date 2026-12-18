"""Gera SupernovaCode.ipynb embutindo a ponte, a interface, a ferramenta de prévia e as skills."""
import json
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
cells = []


def md(text):
    cells.append({"cell_type": "markdown", "metadata": {}, "source": text.strip("\n").splitlines(True)})


def code(text, title=None, hide=False):
    meta = {}
    if hide:
        meta["cellView"] = "form"
    cells.append({"cell_type": "code", "metadata": meta, "execution_count": None, "outputs": [],
                  "source": text.strip("\n").splitlines(True)})


def writefile(path, src_file):
    body = open(os.path.join(ROOT, src_file), encoding="utf-8").read()
    code(f"%%writefile {path}\n{body}", hide=True)


md("""
# 🌟 Supernova Code · servidor no Colab

Este notebook transforma o Colab no "servidor" do Supernova Code. O app abre no navegador do celular: você conversa com o agente, ele escreve o código **aqui no Colab**, testa num navegador headless, tira prints e te manda a prévia antes de você baixar.

**Como usar**
1. **Ambiente de execução:** CPU já funciona, porque por enquanto o cérebro vem dos modelos do OpenCode (OpenCode Zen e outros provedores). GPU só é necessária se você quiser rodar um Qwen próprio (célula 🧠).
2. **(Opcional) Chaves de API:** no painel 🔑 *Secrets* do Colab, crie qualquer uma destas e ative "Acesso ao notebook": `OPENCODE_API_KEY`, `OPENROUTER_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `DEEPSEEK_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `MOONSHOT_API_KEY`, `ZHIPU_API_KEY`, `CEREBRAS_API_KEY`. Sem chave nenhuma, aparecem só os modelos gratuitos que o OpenCode oferecer no momento.
3. **Ambiente de execução → Executar tudo.** A última célula mostra um **QR code**: escaneie com o celular e pronto.
4. Deixe esta aba aberta enquanto usa. Se o Colab desconectar, rode de novo: com *SALVAR_NO_DRIVE* ligado, projetos, skills e o código de acesso continuam.

> ⚠️ O plano gratuito do Colab restringe usar o runtime principalmente por uma interface web fora do notebook, e pode encerrar a sessão. Com unidades de computação (Pro/Pay As You Go/AI Ultra) a restrição não se aplica.
""")

code(r'''
#@title ⚙️ Configuração
SALVAR_NO_DRIVE = True #@param {type:"boolean"}
CODIGO_DE_ACESSO = "" #@param {type:"string"}
VERSAO_OPENCODE = "1" #@param {type:"string"}
MODELO_NA_GPU = "nenhum" #@param ["nenhum", "Qwen/Qwen3.5-4B  (T4, 16 GB)", "Qwen/Qwen3.5-35B-A3B-GPTQ-Int4  (L4 ou A100 40 GB)", "Qwen/Qwen4-35B-A3B-FP8  (A100 80 GB ou H100)"]
CONTEXTO_GPU = 32768 #@param {type:"integer"}
PARSER_FERRAMENTAS = "qwen3_coder" #@param ["qwen3_coder", "hermes"]

# CODIGO_DE_ACESSO vazio = gera um aleatório (e guarda, para o celular continuar logado).
# VERSAO_OPENCODE "1" = última versão da linha 1.x (API que esta ponte conhece).

import os, secrets
BASE = "/content/supernova"
for d in ["", "ui", "tools", "skills_padrao/testar-e-mostrar", "skills_padrao/pesquisa-profunda",
          "skills_padrao/criar-skill", "skills_padrao/jogos-web", "logs"]:
    os.makedirs(os.path.join(BASE, d), exist_ok=True)

if SALVAR_NO_DRIVE:
    from google.colab import drive
    drive.mount("/content/drive")
    WORKSPACE = "/content/drive/MyDrive/SupernovaCode/workspace"
else:
    WORKSPACE = f"{BASE}/workspace"
os.makedirs(f"{WORKSPACE}/.supernova", exist_ok=True)

tok_file = f"{WORKSPACE}/.supernova/codigo_de_acesso"
if CODIGO_DE_ACESSO.strip():
    TOKEN = CODIGO_DE_ACESSO.strip()
elif os.path.exists(tok_file):
    TOKEN = open(tok_file).read().strip()
else:
    TOKEN = secrets.token_urlsafe(12)
open(tok_file, "w").write(TOKEN)
OC_PASSWORD = secrets.token_urlsafe(18)
print("Workspace:", WORKSPACE)
''', hide=True)

code(r'''
#@title 📦 Instalar opencode, navegador headless e túnel (1–3 min)
import shutil, subprocess

def sh(cmd, check=True):
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if check and r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
        raise RuntimeError(f"falhou: {cmd}")
    return r.stdout.strip()

if not shutil.which("npm"):
    print("Instalando Node.js…")
    sh("apt-get -qq update && apt-get -qq install -y nodejs npm")
print("Instalando opencode…")
sh(f"npm install -g --silent opencode-ai@{VERSAO_OPENCODE}")
OPENCODE_BIN = shutil.which("opencode") or os.path.join(sh("npm prefix -g"), "bin", "opencode")
print("opencode", sh(f"{OPENCODE_BIN} --version", check=False))

print("Instalando Chromium headless (Playwright)…")
sh("pip -q install playwright 'qrcode[pil]'")
sh("python -m playwright install --with-deps chromium")

if not os.path.exists("/usr/local/bin/cloudflared"):
    print("Baixando cloudflared…")
    sh("wget -q -O /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared")
print("Tudo instalado.")
''', hide=True)

md("""
### Arquivos do Supernova
As próximas células gravam a ponte (`bridge.py`), o app (`ui/index.html`), a ferramenta de prévia e as skills padrão. Não precisa abrir; é só rodar.
""")
writefile("/content/supernova/bridge.py", "bridge.py")
writefile("/content/supernova/ui/index.html", "ui/index.html")
writefile("/content/supernova/tools/preview.py", "tools/preview.py")
writefile("/content/supernova/AGENTS.template.md", "AGENTS.template.md")
for s in ["testar-e-mostrar", "pesquisa-profunda", "criar-skill", "jogos-web"]:
    writefile(f"/content/supernova/skills_padrao/{s}/SKILL.md", f"skills/{s}/SKILL.md")

code(r'''
#@title 🧠 (Opcional) Rodar um Qwen próprio na GPU com vLLM
# Só roda se MODELO_NA_GPU não for "nenhum". Instalar o vLLM leva alguns minutos e
# baixar o modelo mais alguns. O modelo aparece no app como "Colab GPU".
import time, urllib.request
GPU_MODEL = None
if MODELO_NA_GPU != "nenhum":
    gpu = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader", check=False)
    if not gpu:
        raise RuntimeError("Nenhuma GPU neste runtime. Troque o tipo de ambiente ou deixe MODELO_NA_GPU = nenhum.")
    print("GPU:", gpu)
    GPU_MODEL = MODELO_NA_GPU.split()[0]
    print("Instalando vLLM…")
    sh("pip -q install -U vllm")
    sh("pkill -f 'vllm.entrypoints' || true", check=False)
    args = ["python", "-m", "vllm.entrypoints.openai.api_server", "--model", GPU_MODEL,
            "--served-model-name", "local", "--host", "127.0.0.1", "--port", "8100",
            "--max-model-len", str(CONTEXTO_GPU), "--gpu-memory-utilization", "0.92",
            "--enable-auto-tool-choice", "--tool-call-parser", PARSER_FERRAMENTAS,
            "--reasoning-parser", "qwen3"]
    if "T4" in gpu or "V100" in gpu:
        args += ["--dtype", "half"]
    vllm_log = open(f"{BASE}/logs/vllm.log", "w")
    vllm_proc = subprocess.Popen(args, stdout=vllm_log, stderr=subprocess.STDOUT)
    print("Carregando o modelo (pode levar 5–15 min)…")
    t0 = time.time()
    while True:
        try:
            urllib.request.urlopen("http://127.0.0.1:8100/v1/models", timeout=3)
            print(f"Modelo pronto em {int(time.time()-t0)} s.")
            break
        except Exception:
            if vllm_proc.poll() is not None:
                print(open(f"{BASE}/logs/vllm.log").read()[-3000:])
                raise RuntimeError("O vLLM parou. Veja o log acima (memória insuficiente? troque o modelo).")
            time.sleep(10)
else:
    print("Sem modelo próprio: o app vai usar os modelos do OpenCode.")
''', hide=True)

code(r'''
#@title 🚀 Iniciar o Supernova Code (deixe rodando)
import json, re, base64, shutil, subprocess, time, urllib.request
from IPython.display import display, HTML

# skills padrão entram só se ainda não existirem (não sobrescreve as suas edições)
skills_dir = f"{WORKSPACE}/.opencode/skills"
os.makedirs(skills_dir, exist_ok=True)
for s in os.listdir(f"{BASE}/skills_padrao"):
    if not os.path.exists(f"{skills_dir}/{s}"):
        shutil.copytree(f"{BASE}/skills_padrao/{s}", f"{skills_dir}/{s}")

# configuração do opencode para este workspace
cfg = {
    "$schema": "https://opencode.ai/config.json",
    "autoupdate": False,
    "share": "disabled",
    "permission": {"edit": "allow", "bash": "allow", "webfetch": "allow"},
}
if GPU_MODEL:
    cfg["provider"] = {"colab": {
        "npm": "@ai-sdk/openai-compatible", "name": "Colab GPU",
        "options": {"baseURL": "http://127.0.0.1:8100/v1", "apiKey": "colab"},
        "models": {"local": {"name": f"{GPU_MODEL.split('/')[-1]} (Colab)", "tool_call": True,
                              "limit": {"context": CONTEXTO_GPU, "output": 8192}}},
    }}
json.dump(cfg, open(f"{WORKSPACE}/opencode.json", "w"), indent=2)

# chaves dos Secrets do Colab viram variáveis de ambiente
env = dict(os.environ)
KEYS = {"OPENCODE_API_KEY": "OPENCODE_API_KEY", "OPENROUTER_API_KEY": "OPENROUTER_API_KEY",
        "GEMINI_API_KEY": "GOOGLE_GENERATIVE_AI_API_KEY", "GROQ_API_KEY": "GROQ_API_KEY",
        "DEEPSEEK_API_KEY": "DEEPSEEK_API_KEY", "OPENAI_API_KEY": "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY": "ANTHROPIC_API_KEY", "MOONSHOT_API_KEY": "MOONSHOT_API_KEY",
        "ZHIPU_API_KEY": "ZHIPU_API_KEY", "CEREBRAS_API_KEY": "CEREBRAS_API_KEY"}
found = []
try:
    from google.colab import userdata
    for secret, var in KEYS.items():
        try:
            v = userdata.get(secret)
            if v:
                env[var] = v
                found.append(secret)
        except Exception:
            pass
except ImportError:
    pass
print("Chaves encontradas:", ", ".join(found) if found else "nenhuma (só modelos gratuitos)")

env.update({
    "OPENCODE_SERVER_PASSWORD": OC_PASSWORD, "OPENCODE_PASSWORD": OC_PASSWORD,
    "SN_TOKEN": TOKEN, "OC_PASSWORD": OC_PASSWORD, "OC_PORT": "4096", "SN_PORT": "7860",
    "SN_WORKSPACE": WORKSPACE, "SN_UI": f"{BASE}/ui/index.html", "SN_TOOLS": f"{BASE}/tools",
    "SN_AGENTS_TEMPLATE": f"{BASE}/AGENTS.template.md",
})

for pat in ["opencode serve", "supernova/bridge.py", "cloudflared tunnel"]:
    subprocess.run(f"pkill -f '{pat}'", shell=True)
time.sleep(1)

procs = {}
def start(name, args, cwd=None):
    log = open(f"{BASE}/logs/{name}.log", "w")
    procs[name] = subprocess.Popen(args, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)

def tail(name, n=2500):
    try: return open(f"{BASE}/logs/{name}.log", errors="replace").read()[-n:]
    except OSError: return ""

def wait_http(url, headers=None, timeout=90, proc=None):
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=3) as r:
                return r.read()
        except Exception:
            if proc is not None and proc.poll() is not None:
                return None
            time.sleep(1.5)
    return None

oc_auth = {"Authorization": "Basic " + base64.b64encode(f"opencode:{OC_PASSWORD}".encode()).decode()}
start("opencode", [OPENCODE_BIN, "serve", "--port", "4096", "--hostname", "127.0.0.1"], cwd=WORKSPACE)
raw = wait_http("http://127.0.0.1:4096/config/providers", oc_auth, 120, procs["opencode"])
if raw is None:
    print(tail("opencode"))
    raise RuntimeError("O opencode não respondeu em /config/providers. Se a versão instalada for a V2, "
                       "a API mudou: deixe VERSAO_OPENCODE = 1 e rode a instalação de novo.")
provs = json.loads(raw).get("providers", [])
modelos = [f"{p.get('name', p['id'])}: {', '.join(list(p.get('models', {}))[:6])}" for p in provs]
print("Modelos disponíveis:")
print("\n".join("  • " + m for m in modelos) if modelos else "  (nenhum — adicione uma chave nos Secrets e rode esta célula de novo)")

start("bridge", ["python", f"{BASE}/bridge.py"])
if wait_http("http://127.0.0.1:7860/sn/ping", timeout=30, proc=procs["bridge"]) is None:
    print(tail("bridge")); raise RuntimeError("A ponte não subiu.")

def start_tunnel():
    start("cloudflared", ["cloudflared", "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:7860"])
    t0 = time.time()
    while time.time() - t0 < 60:
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", tail("cloudflared", 20000))
        if m:
            return m.group(0)
        time.sleep(1)
    print(tail("cloudflared")); raise RuntimeError("O túnel não abriu.")

def show(url):
    import qrcode
    link = f"{url}/#t={TOKEN}"
    display(HTML(f"<h3 style='margin:8px 0'>Supernova Code no ar ✨</h3>"
                 f"<p>Abra no celular: <a href='{link}' target='_blank'>{url}</a><br>"
                 f"Código de acesso: <code>{TOKEN}</code></p>"))
    display(qrcode.make(link).resize((260, 260)))

URL = start_tunnel()
show(URL)
print("Deixe esta célula rodando. Para parar, clique no ■.")

try:
    while True:
        time.sleep(15)
        if procs["cloudflared"].poll() is not None:
            print("O túnel caiu; abrindo outro (o endereço muda)…")
            URL = start_tunnel(); show(URL)
        if procs["opencode"].poll() is not None:
            print("O opencode parou; reiniciando…\n", tail("opencode", 800))
            start("opencode", [OPENCODE_BIN, "serve", "--port", "4096", "--hostname", "127.0.0.1"], cwd=WORKSPACE)
        if procs["bridge"].poll() is not None:
            print("A ponte parou; reiniciando…\n", tail("bridge", 800))
            start("bridge", ["python", f"{BASE}/bridge.py"])
except KeyboardInterrupt:
    for p in procs.values():
        p.terminate()
    print("Supernova Code parado.")
''', hide=True)

md("""
### Dicas
- **Logs:** `/content/supernova/logs/` (opencode, ponte, túnel e vLLM).
- **Projetos:** ficam no workspace (no Drive, com *SALVAR_NO_DRIVE*). No app, o ícone de pasta lista tudo, abre ao vivo e baixa em .zip.
- **Skills:** a aba Skills do app edita `.opencode/skills/`. As skills padrão só são copiadas quando ainda não existem.
- **Esforço** no app: *Baixo* responde direto; *Alto* faz o agente testar, ver os prints e corrigir antes de entregar.
- Quando o Nova estiver pronto, ele entra como mais uma opção da célula 🧠 e aparece no seletor de modelo do app.
""")

nb = {
    "cells": cells,
    "metadata": {
        "colab": {"provenance": [], "toc_visible": True},
        "kernelspec": {"display_name": "Python 3", "name": "python3"},
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 0,
}
out = os.path.join(ROOT, "..", "colab", "SupernovaCode.ipynb")
json.dump(nb, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("ok", out, len(cells), "células")
