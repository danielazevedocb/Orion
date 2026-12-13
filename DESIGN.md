# Orion — design system

## Visão

Assistente desktop para um único usuário: painel escuro em estilo HUD, com a cabeça holográfica no centro.

## Stack de UI

PySide6 6.12.1 (widgets, QSS e `QPainter`). Fontes embutidas em `app/fontes/` (licença OFL): Orbitron no logotipo; Rajdhani em títulos, valores e botões; Segoe UI no texto e no chat.

Componentes: painel de vidro (`app/paineis.py`) histórico recolhível (`app/historico.py`), cartão de confirmação (`app/confirmacao.py`) e janela de configurações (`app/configuracoes.py`, por enquanto só a aba LLM). Maquete em [.docs/mockup.png](.docs/mockup.png): é uma captura da própria implementação, usada como linha de base.

## Tokens e componentes

A fonte da verdade é [.docs/00-ORION-Indice.md, seção 8](.docs/00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases); os componentes estão descritos em [.docs/01-ORION-v1.md](.docs/01-ORION-v1.md#design-da-v1). No protótipo, os tokens vivem em `app/tema.py`.

## Acessibilidade e movimento

- Foco visível na entrada, no histórico e nos botões; Tab percorre os controles.
- Enter envia; Shift+Enter quebra linha.
- O estado aparece em texto no cabeçalho, não só na cor da cabeça.
- Com "Mostrar animações" desligado no Windows, a cabeça não gira, não varre e não orbita partículas.
- Painéis Sistema e GPU: uma barra de 4 px por medida (`accent`; `warn` acima de 80%, `danger` acima de 95%), com o número ao lado; atualizam a cada 1 s e param com a janela minimizada.
- Confirmação de ação: borda `warn`, ação, nível e conteúdo completo; CANCELAR é o padrão, e Enter nunca autoriza.
- Janela minimizada pausa a animação; em segundo plano, cai para 10 quadros por segundo.

## Microcopy

Português, tratamento por "você", mensagens curtas e sem jargão.

## Pendências

- Painéis de Linha do tempo e Notificações ainda sem dados; falta a opção de ocultar o painel de GPU.
- Selo de segredos ocultados e modo de confirmação no cartão; abas Segurança e Aparência das configurações.
- Recolher a coluna direita em abas abaixo de 1280 px; hoje a janela tem mínimo de 1000 × 640.
