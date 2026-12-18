---
name: testar-e-mostrar
description: Use antes de entregar qualquer projeto visual (jogo, site, app web, animação). Ensina a testar no navegador headless, corrigir erros do console e enviar 2 prints de prévia ao app do usuário.
---

# Testar e mostrar

O usuário está no celular e só vê o que você mostra. Um projeto visual só está pronto quando você viu ele rodando.

## Ciclo

1. Garanta que a pasta tem um `index.html` que abre sozinho (caminhos relativos, bibliotecas por CDN).
2. Rode o teste:
   `python /content/supernova/tools/preview.py PASTA/`
3. Leia o JSON do resultado:
   - `erros`: erros do console, exceções e arquivos que não carregaram. Corrija todos.
   - `prints_vazios`: o print saiu de uma cor só. Normalmente é canvas/WebGL que não desenhou, câmera olhando para o nada ou cena sem luz.
4. Abra os PNGs de `.supernova/testes/` com a ferramenta de leitura e confira se o visual faz sentido.
5. Para jogos, teste também a interação: `--keys "w,w,a,space"` (teclas apertadas entre os prints) e `--click` (clica no centro, útil para pointer lock ou botão "Jogar").
6. Repita até não ter erros. Com esforço alto, faça pelo menos uma rodada de melhoria visual depois que estiver funcionando.

## Entrega

- Rode uma única vez com `--send --caption "frase curta sobre o que aparece"`. Isso cria a prévia com 2 prints no app.
- Se o projeto tem versão mobile/toque, prefira `--mobile` no envio.
- Na mensagem final: o que foi feito, controles, e o nome da pasta para baixar.

## Dicas para WebGL headless

- O Chromium roda com SwiftShader (CPU). Evite sombras pesadas e milhões de vértices só para a prévia.
- Comece o render já no load (não dependa de clique) ou mostre algo bonito na tela inicial.
- Se usar pointer lock, deixe o jogo funcionar também sem ele.
