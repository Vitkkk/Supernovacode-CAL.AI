#!/usr/bin/env python3
"""Supernova · prévia visual

Abre um projeto web num Chromium headless, captura erros do console e tira prints.

  python preview.py PASTA_OU_ARQUIVO_OU_URL [opções]

Sem --send: modo TESTE. Os prints vão para .supernova/testes/ (para você conferir) e
nada é mostrado ao usuário.
Com --send: os prints viram uma PRÉVIA no app do usuário (use só no fim, quando funcionar).

Exemplos
  python preview.py meu-jogo/                       # testa meu-jogo/index.html
  python preview.py meu-jogo/ --keys "w,w,w,space"  # aperta teclas entre os prints
  python preview.py meu-jogo/ --send --caption "Clone de Minecraft: mundo e construção"
  python preview.py http://localhost:5173 --send    # servidor de desenvolvimento já rodando
"""
import argparse
import functools
import http.server
import json
import os
import re
import socket
import sys
import threading
import time

WORKSPACE = os.path.abspath(os.environ.get("SN_WORKSPACE", os.getcwd()))
PREVIEWS = os.path.join(WORKSPACE, ".supernova", "previews")
TESTS = os.path.join(WORKSPACE, ".supernova", "testes")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


QuietHandler.extensions_map.update({".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"})


def serve_dir(directory):
    port = free_port()
    handler = functools.partial(QuietHandler, directory=directory)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, port


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "previa").lower()).strip("-")
    return s[:40] or "previa"


def looks_blank(png_path):
    """True se a imagem é praticamente de uma cor só (tela preta/branca)."""
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    try:
        im = Image.open(png_path).convert("L").resize((160, 90))
        return ImageStat.Stat(im).stddev[0] < 3.0
    except Exception:  # noqa: BLE001
        return None


def main():
    ap = argparse.ArgumentParser(description="Prévia visual do Supernova Code")
    ap.add_argument("target", help="pasta do projeto, arquivo .html ou URL")
    ap.add_argument("--send", action="store_true", help="envia os prints para o app do usuário")
    ap.add_argument("--caption", default="", help="legenda da prévia")
    ap.add_argument("--shots", type=int, default=2, help="quantos prints (padrão 2)")
    ap.add_argument("--wait", type=int, default=2500, help="ms de espera antes do 1º print")
    ap.add_argument("--interval", type=int, default=1500, help="ms entre prints")
    ap.add_argument("--keys", default="", help="teclas apertadas antes de cada print extra, ex.: 'w,w,space'")
    ap.add_argument("--hold", type=int, default=120, help="ms segurando cada tecla")
    ap.add_argument("--click", action="store_true", help="clica no centro da tela antes dos prints extras")
    ap.add_argument("--size", default="1280x720", help="tamanho da janela, ex.: 1280x720")
    ap.add_argument("--mobile", action="store_true", help="simula um celular (390x844, toque)")
    ap.add_argument("--entry", default="index.html", help="arquivo de entrada quando o alvo é pasta")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright

    server = None
    project = None
    entry = None
    target = args.target
    if re.match(r"^https?://", target):
        url = target
    else:
        path = os.path.abspath(target)
        if os.path.isdir(path):
            directory, entry = path, args.entry
        elif os.path.isfile(path):
            directory, entry = os.path.dirname(path), os.path.basename(path)
        else:
            print(json.dumps({"ok": False, "erro": f"não encontrei {target}"}, ensure_ascii=False))
            sys.exit(2)
        if not os.path.isfile(os.path.join(directory, entry)):
            print(json.dumps({"ok": False, "erro": f"falta {entry} em {directory}"}, ensure_ascii=False))
            sys.exit(2)
        server, port = serve_dir(directory)
        url = f"http://127.0.0.1:{port}/{entry}"
        if directory.startswith(WORKSPACE):
            project = os.path.relpath(directory, WORKSPACE)

    out_dir = PREVIEWS if args.send else TESTS
    os.makedirs(out_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base = f"{stamp}-{slug(args.caption or project or 'previa')}"

    console_errors, page_errors, failed = [], [], []
    files = []
    w, h = (int(x) for x in args.size.lower().split("x"))

    launch_args = [
        "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
        "--ignore-gpu-blocklist", "--autoplay-policy=no-user-gesture-required",
        "--no-sandbox",
    ]
    with sync_playwright() as p:
        exe = os.environ.get("PREVIEW_CHROME") or None
        browser = p.chromium.launch(headless=True, args=launch_args, executable_path=exe)
        if args.mobile:
            ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                      is_mobile=True, has_touch=True)
        else:
            ctx = browser.new_context(viewport={"width": w, "height": h})
        page = ctx.new_page()
        def on_console(m):
            # "Failed to load resource" já aparece com a URL em `failed`
            if m.type == "error" and not m.text.startswith("Failed to load resource"):
                console_errors.append(m.text)

        def ignorable(url):
            return url.split("?")[0].endswith("/favicon.ico")

        page.on("console", on_console)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("requestfailed", lambda r: None if ignorable(r.url) else failed.append(f"{r.url} ({r.failure})"))
        page.on("response", lambda r: failed.append(f"{r.url} (HTTP {r.status})") if r.status >= 400 and not ignorable(r.url) else None)
        try:
            page.goto(url, wait_until="load", timeout=30000)
        except Exception as e:  # noqa: BLE001
            page_errors.append(f"falha ao abrir a página: {e}")
        page.wait_for_timeout(args.wait)
        keys = [k.strip() for k in args.keys.split(",") if k.strip()]
        for i in range(max(1, args.shots)):
            if i > 0:
                if args.click:
                    try:
                        page.mouse.click(w // 2, h // 2)
                    except Exception:  # noqa: BLE001
                        pass
                for k in keys:
                    try:
                        page.keyboard.down(k)
                        page.wait_for_timeout(args.hold)
                        page.keyboard.up(k)
                    except Exception as e:  # noqa: BLE001
                        page_errors.append(f"tecla {k!r}: {e}")
                page.wait_for_timeout(args.interval)
            f = os.path.join(out_dir, f"{base}-{i + 1}.png")
            page.screenshot(path=f)
            files.append(f)
        browser.close()
    if server:
        server.shutdown()

    blanks = [os.path.basename(f) for f in files if looks_blank(f)]
    errors = (page_errors + console_errors + failed)[:30]
    result = {
        "ok": not errors and not blanks,
        "modo": "prévia enviada ao app" if args.send else "teste (não enviado ao usuário)",
        "url": url,
        "prints": [os.path.relpath(f, WORKSPACE) for f in files],
        "erros": errors,
        "prints_vazios": blanks,
    }
    if blanks:
        result["aviso"] = "Algum print parece uma tela de uma cor só (tela preta?). Confira o render."
    if args.send:
        meta = {
            "caption": args.caption,
            "images": [os.path.basename(f) for f in files],
            "errors": errors,
            "project": project,
            "entry": entry,
            "url": None if server else url,
            "time": time.time(),
        }
        with open(os.path.join(PREVIEWS, base + ".json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
