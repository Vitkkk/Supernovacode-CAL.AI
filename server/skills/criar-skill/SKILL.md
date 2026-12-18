---
name: criar-skill
description: Use quando o usuário pedir para criar, transformar uma conversa em, ou melhorar uma skill do Supernova Code.
---

# Criar uma skill

Uma skill é uma pasta em `.opencode/skills/<nome>/` com um `SKILL.md`. Ela aparece no app (aba Skills) e passa a valer nas próximas tarefas.

## Formato

```
---
name: nome-em-kebab-case
description: Uma frase dizendo QUANDO usar a skill. É o que o agente lê para decidir se abre o arquivo, então seja específico.
---

# Título

Instruções em passos curtos, no imperativo.
```

- `name`: letras minúsculas, números e hífen, igual ao nome da pasta.
- `description`: obrigatória, até ~300 caracteres, focada no gatilho ("Use quando...").
- Scripts de apoio vão em `scripts/` dentro da pasta da skill; documentação longa em `references/`.

## Como escrever

1. Pergunte (ou deduza da conversa) qual tarefa a skill resolve e o que deu certo.
2. Escreva o método que funcionou, não teoria geral. Inclua comandos exatos e armadilhas encontradas.
3. Mantenha o SKILL.md curto (até ~150 linhas). O que for longo vai para `references/`.
4. Salve em `.opencode/skills/<nome>/SKILL.md` e avise o usuário que ela já aparece na aba Skills.
