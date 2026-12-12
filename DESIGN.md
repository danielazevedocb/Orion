# Orion — design system

## Visão

Assistente desktop para um único usuário: painel escuro em estilo HUD, com a cabeça holográfica no centro.

## Stack de UI

PySide6 6.12.1 (widgets, QSS e `QPainter`). Fonte: Segoe UI. Orbitron e Rajdhani ainda não estão embutidas no app.

## Tokens e componentes

A fonte da verdade é [.docs/00-ORION-Indice.md, seção 8](.docs/00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases); os componentes estão descritos em [.docs/01-ORION-v1.md](.docs/01-ORION-v1.md#design-da-v1). No protótipo, os tokens vivem em `prototipo/tema.py`.

## Acessibilidade e movimento

- Foco visível na entrada, no histórico e no botão; Tab percorre os controles.
- Enter envia; Shift+Enter quebra linha.
- O estado aparece em texto no cabeçalho, não só na cor da cabeça.
- Com "Mostrar animações" desligado no Windows, a cabeça não gira, não varre e não orbita partículas.
- Janela minimizada pausa a animação; em segundo plano, cai para 10 quadros por segundo.

## Microcopy

Português, tratamento por "você", mensagens curtas e sem jargão.

## Pendências

- Embutir Orbitron e Rajdhani.
- Maquete em `docs/mockup.png`.
- O protótipo não tem os painéis laterais nem o cartão de confirmação.
