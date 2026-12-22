# Orion — instruções para a documentação

Orion é um assistente desktop para Windows (Python 3.11 ou 3.12 + PySide6). Status: v1 concluída em 2026-12-14; v2 em desenvolvimento (código em `app/`). Decisões e pendências: [memory/MEMORY.MD](memory/MEMORY.MD).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| [00-ORION-Indice.md](00-ORION-Indice.md) | Base comum: visão, arquitetura, segurança, armazenamento (§7), base visual (§8), decisões (§9 e §10) |
| [01-ORION-v1.md](01-ORION-v1.md) | v1 (MVP): PRD e Design |
| [02-ORION-v2.md](02-ORION-v2.md) | v2: PRD e Design |
| [03-ORION-v3.md](03-ORION-v3.md) | v3: PRD, Design e futuro |

Abra o índice quando precisar da base comum e, das fases, só o arquivo da que está em trabalho.

## Convenções de edição

- Cada requisito mantém o mesmo número (RF-NN) em todas as fases.
- Quando um requisito evolui, a fase anterior recebe "→ **Evolui em:**" e a posterior "Depende de…", com link para o arquivo. Âncoras em uso: `rf-04`, `rf-18`, `questoes-vN`, `seguranca-vN`, `d-*`.
- Requisito novo ou movido: atualize "Onde cada requisito mora" (índice, §1).
- Decisão nova: registre no índice, §10, com data absoluta (AAAA-MM-DD).
- Questão respondida: risque com `~~texto~~`, escreva **decidido:** e aponte para onde está a decisão.
- Cores e tipografia são definidas no índice, §8; as cores extras do mapa estão em §8 e na v3.
- Regra de cada fase de implementação: ferramenta testada sozinha, registrada, testada por texto com o LLM, e só então a próxima.
- `orion-docs.zip` é uma cópia dos quatro documentos e fica desatualizada após edições. Só a gere de novo se o usuário pedir.
