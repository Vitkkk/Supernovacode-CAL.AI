---
name: jogos-web
description: Use ao criar jogos para navegador (2D em canvas ou 3D com three.js), incluindo clones de jogos conhecidos, protótipos e jogos que precisam rodar no celular.
---

# Jogos para navegador

## Estrutura padrão

```
meu-jogo/
  index.html   (canvas, importmap, UI mínima)
  main.js      (loop, estado, input)
  src/*.js     (módulos quando passar de ~400 linhas)
```

- 3D: three.js via importmap de CDN (`https://cdn.jsdelivr.net/npm/three@<versão>/build/three.module.js`). Fixe a versão.
- Loop com `requestAnimationFrame` e delta time limitado (`Math.min(dt, 0.05)`).
- Separe estado, atualização e desenho. Nada de lógica dentro do render.

## Controles

- Teclado (WASD/setas + espaço) e mouse.
- Sempre que fizer sentido, controles de toque: joystick virtual à esquerda e botões à direita, porque o usuário costuma testar no celular.
- Pointer lock só depois de um clique, e o jogo continua jogável sem ele.

## Clones de jogos conhecidos

- Recrie as mecânicas com arte original (cores, formas, texturas geradas por código). Não copie assets, logos ou nomes de marcas.
- Voxel no estilo "Minecraft": mundo em chunks, geração com ruído, malha só das faces visíveis (face culling), raycast para quebrar e colocar blocos.

## Qualidade

- Tela inicial com instruções curtas.
- 60 fps no celular como meta: poucos draw calls, geometrias mescladas, `devicePixelRatio` limitado a 2.
- Teste com a skill `testar-e-mostrar` antes de entregar.
