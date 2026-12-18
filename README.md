# Supernova Code

O app de programação agêntica do **CAL**. O agente roda no Google Colab (em cima do [opencode](https://opencode.ai)), escreve o código, testa num navegador headless, corrige os erros e manda prints de prévia para o celular antes de você baixar o projeto.

[![Abrir no Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/Vitkkk/Supernovacode-CAL.AI/blob/main/colab/SupernovaCode.ipynb)

## Como funciona

```
celular (app Android ou navegador)
        │  HTTPS (túnel Cloudflare)
        ▼
Colab ── ponte Supernova (server/bridge.py) ── opencode serve ── modelo
          │ interface, skills, prévias, .zip        │
          └──────────── workspace com os projetos ──┘
```

- **Modelos:** por enquanto, os do OpenCode (gratuitos e/ou com sua chave nos Secrets do Colab). Opcional: um Qwen próprio na GPU com vLLM. O Nova e o Oxygen entram aqui quando estiverem prontos.
- **Prévias:** `server/tools/preview.py` abre o projeto no Chromium headless, captura erros do console, detecta tela preta e tira prints.
- **Skills:** pastas com `SKILL.md` em `.opencode/skills/` do workspace, editáveis pelo app.

## Pastas

| Pasta | O que tem |
|---|---|
| `colab/` | `SupernovaCode.ipynb`, o notebook pronto para rodar |
| `server/` | ponte, interface web, ferramenta de prévia, skills padrão e o gerador do notebook |
| `android/` | app Android (WebView nativo com leitor de QR, downloads e anexos) |

## App Android

O GitHub Actions compila o APK a cada push em `android/`. Baixe em **Actions → APK Android → último run → Artifacts**.

Para o APK sair sempre com a mesma assinatura (e atualizar sem desinstalar), crie estes secrets no repositório: `SN_KEYSTORE_BASE64` (o `.jks` em base64), `SN_KEYSTORE_PASSWORD`, `SN_KEY_ALIAS` e `SN_KEY_PASSWORD`. Sem eles, o APK sai com assinatura de debug.

## Desenvolvimento

Depois de mudar algo em `server/`, gere o notebook de novo:

```
cd server && python build_notebook.py
```

Para testar sem Colab, `server/mock/mock_opencode.py` imita a API do opencode.
