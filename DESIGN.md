# Orion — design system

## Visão

Assistente desktop para um único usuário: painel escuro em estilo HUD, com a cabeça holográfica no centro.

## Stack de UI

PySide6 6.12.1 (widgets, QSS e `QPainter`). Fontes embutidas em `app/fontes/` (licença OFL): Orbitron no logotipo; Rajdhani em títulos, valores e botões; Segoe UI no texto e no chat.

Componentes: painel de vidro (`app/paineis.py`), histórico recolhível (`app/historico.py`, com a linha “Resumo do começo” no topo quando a conversa é longa, editável e apagável como as outras), cartão de confirmação (`app/confirmacao.py`), cartão de aviso no palco (`app/avisos.py`), assistente de primeira execução (`app/assistente.py`, 4 passos com VOLTAR, AVANÇAR e PULAR ASSISTENTE), linha do tempo (`app/linha_do_tempo.py`), painel de notificações (`app/notificacoes.py`), cartão do Desk (`app/desk.py`), painéis de clima, calendário e mapa (`app/painel_clima.py`, `app/painel_calendario.py`, `app/painel_mapa.py`), janela do Cérebro (`app/painel_cerebro.py`) e janela de configurações (`app/configuracoes.py`, abas LLM, Segurança, Integrações, Aparência, Uso e Dados). Maquete em [.docs/mockup.png](.docs/mockup.png): é uma captura da própria implementação, usada como linha de base.

## Tokens e componentes

A fonte da verdade é [.docs/00-ORION-Indice.md, seção 8](.docs/00-ORION-Indice.md#8-base-visual-vale-para-todas-as-fases); os componentes estão descritos em [.docs/01-ORION-v1.md](.docs/01-ORION-v1.md#design-da-v1) e [.docs/02-ORION-v2.md](.docs/02-ORION-v2.md#design-da-v2). No código, os tokens vivem em `app/tema.py`.

## Acessibilidade e movimento

- Foco visível na entrada, no histórico e nos botões; Tab percorre os controles.
- Enter envia; Shift+Enter quebra linha.
- O estado aparece em texto no cabeçalho, não só na cor da cabeça.
- Com "Mostrar animações" desligado no Windows, ou "Reduzir animações" marcado na aba Aparência, a cabeça não gira, não varre e não orbita partículas, e a poeira do fundo some.
- Aguardando confirmação: halo, malha e contorno em `warn` no palco e em volta da cabeça, pulsando (fixo com animações reduzidas).
- Escala da interface (90, 100, 110 ou 125%) pelo `QT_SCALE_FACTOR`; vale na próxima abertura.
- Caixa de mensagem: antes da primeira mensagem, o texto de apoio alterna exemplos de comando a cada 4 s (fixo com animações reduzidas).
- Os olhos piscam a cada 4,5 s; com animações reduzidas, ficam abertos.
- Palco: linhas de fundo fixas e cantoneiras na cor do estado. Ao terminar uma ação, um anel cresce e some em 800 ms (`ok` concluída, `warn` não concluída); com animações reduzidas, não há anel.
- Painéis Sistema e GPU: uma barra de 4 px por medida (`accent`; `warn` acima de 80%, `danger` acima de 95%), com o número ao lado; atualizam a cada 1 s e param com a janela minimizada.
- Confirmação de ação: borda e etiqueta de nível em `warn` (`danger` se irreversível), ação, modo ativo e conteúdo completo; CANCELAR é o padrão, e Enter nunca autoriza.
- Linha do tempo: cada passo tem ícone, horário e texto, não só cor; clicar abre os detalhes. O indicador de andamento para quando as animações estão desligadas.
- Selo `🔒 segredos ocultados` ao lado do ENVIAR, só quando algo foi mascarado.
- Notificações: a mais nova no topo, com ícone, horário e texto curto (ok, aviso, erro); destaque `accent` por 2 s; até 50, só em memória. Trazem o nome da ação, nunca o conteúdo do resultado.
- Cartão de aviso: borda `warn`, ícone e texto, a ação e DISPENSAR; usado no limite da API (contagem regressiva, trocar de perfil), na pasta não liberada e na sugestão de repetir com o Pesado. Não bloqueia a janela.
- Sem conexão: "● MODO OFFLINE" em `warn` no cabeçalho, com TENTAR DE NOVO. Durante um pedido, vale o estado do pedido; cada nova tentativa e a troca automática de perfil viram notificação `warn`.
- Medida sem valor: traço e a legenda "sem dados" na mesma linha, sem aumentar o painel.
- Notificação com ação termina em "abrir AJUSTES" e responde a clique ou Enter.
- Configurações abrem com 760 × 660 e a aba Segurança rola: as listas de pastas e programas crescem sem passar de uma tela de 720 px.
- Cabeça a 60 ou 30 quadros por segundo (aba Aparência). Troca de estado: a cor da cabeça e do halo vai à nova em 300 ms.
- Na abertura, os painéis surgem com fade e 8 px de subida em 250 ms, 60 ms um após o outro; só uma vez. Com animações reduzidas, não há entrada nem transição de cor.
- Janela minimizada pausa a animação; em segundo plano, cai para 10 quadros por segundo.

- Voz: ouvindo, ondas ciano se afastam da cabeça; falando, o anel acompanha a força do som; interrompida, um anel âmbar se fecha em 350 ms. Com animações reduzidas, as ondas ficam paradas, o brilho da fala é fixo e não há anel de corte. O botão VOZ diz o estado em texto.
- Gravação de reunião: selo `● GRAVANDO` com o tempo no cabeçalho (clicar para) e contorno `danger` na cabeça.
- Clima, calendário e mapa: sem fonte configurada, o painel mostra "conectar" no lugar dos dados.

## Microcopy

Português, tratamento por "você", mensagens curtas e sem jargão.

## Palco e janela

- Cabeçalho: modos COMANDO, AGENTE e AUTO, perfis RÁPIDO e PESADO, VOZ, CÉREBRO e AJUSTES. Abaixo de 1150 px de largura, o logotipo some e o selo de gravação mostra só ● e o tempo.
- Atalhos: `Ctrl+,` (AJUSTES), `Ctrl+K` (Cérebro), `F9` (falar), `Esc` (cortar a fala, cancelar ou fechar).
- Fundo do palco: 48 pontos fracos que sobem devagar (`PARTICULAS`, `app/cabeca.py`).
- Halo: três arcos que somem nas pontas.
- `Esc` cancela o pedido ao modelo (o que já foi executado continua feito; um comando direto não é cancelável) ou, sem pedido, fecha o histórico. Se o provedor ainda não respondeu, o indicador mostra CANCELANDO até ele responder, no máximo 30 s sem resposta.
- Janela mínima de 1000 × 640, padrão de 1280 × 720. Abaixo de 1280 px de largura, a coluna direita mostra um painel por vez, em abas (PASSOS e AVISOS, este com o número de avisos não vistos); clima, calendário e mapa ficam ocultos. As abas funcionam pelo teclado.
