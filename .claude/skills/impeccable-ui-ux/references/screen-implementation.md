# Implementação de tela

Use quando pedido incluir criar ou modificar tela, fluxo ou componente.

1. Inspecione tela semelhante, componentes compartilhados, tokens, rotas, convenções de dados e estados já usados.
2. Modele fluxo real: entrada, ação principal, ações secundárias, confirmação, cancelamento, erro e recuperação.
3. Organize título, contexto, conteúdo e ações conforme ordem de leitura e decisão. Reuse componentes existentes antes de criar variantes.
4. Trate estados aplicáveis: carregamento, vazio, erro, sucesso, envio, desabilitado, sem permissão e dados parciais. Preserve layout durante carregamento quando possível.
5. Escreva textos de interface conforme a seção de microcopy abaixo. Não dependa somente de toast para informação crítica.
6. Planeje reflow por conteúdo. Verifique largura estreita, intermediária e ampla, zoom, texto longo, tabelas, formulários, menus e teclado virtual quando aplicável. Para tabelas e listas grandes, use [interfaces com muitos dados](data-dense.md).
7. Garanta teclado, foco, toque e semântica. Em fluxo interativo, aplique também [revisão de acessibilidade e interação](accessibility-review.md).
8. Integre com fonte de dados, validação e tratamento de erros existentes. Autorização e regra de negócio continuam no servidor.

## Microcopy

- Botões e links dizem a ação e o objeto: "Salvar alterações", "Excluir projeto", não "OK" ou "Enviar" genérico.
- Mensagem de erro diz o que ocorreu, o impacto e como corrigir, sem culpar o usuário nem expor detalhe interno.
- Estado vazio explica por que está vazio e oferece o próximo passo quando houver um.
- Confirmação destrutiva nomeia o objeto e a consequência; o botão de confirmação repete a ação ("Excluir 3 arquivos").
- Labels de formulário são persistentes; placeholder não substitui label.
- Use o idioma, o tratamento (você/o senhor) e a terminologia já adotados no produto. Mantenha o mesmo termo para a mesma coisa em toda a interface.

## Localização

- Formate datas, horas, números e moeda com `Intl` (ou utilitário já adotado) no locale do usuário, por exemplo `pt-BR` e `BRL`.
- Reserve espaço para textos mais longos que o rascunho; evite largura fixa em botões, abas e colunas com texto.
- Trate truncamento com reticências e texto completo acessível (tooltip ou detalhe) somente onde a perda for aceitável.

## Performance visual

- Imagens têm dimensões ou proporção definidas para evitar deslocamento de layout. Use o componente de imagem e a estratégia de fontes já adotados (`next/image`, `next/font` ou `font-display`).
- Anime preferencialmente `transform` e `opacity`; respeite movimento reduzido. Detalhes em [movimento e animação](motion.md).
- Para gargalo de bundle, renderização ou dados, aplique `vercel-react-best-practices` em projeto React/Next.js.

## Dados de pior caso

Use quando o pedido for testar limites ou casos extremos, e como amostra rápida ao entregar tela que mostra dados de usuário. Adaptado de emilkowalski/skills (MIT); ver [aviso de terceiros](../NOTICE.md).

1. Liste cada valor renderizado, a origem e o limite real (schema, coluna, contrato). Sem limite encontrado é um achado.
2. Use valores plausíveis, com domínios `example.com` ou `.test`: nome longo e nome de uma letra; e-mail ou URL sem espaços; acentos, CJK, RTL e emoji composto; campo ausente; contagem 0, 1 e acima de mil; número negativo, nulo e moeda grande; texto traduzido mais longo; avatar quebrado; lista vazia, com um item e muito grande.
3. Troque os dados na fronteira (fixture, mock ou props), sem editar markup para forçar a quebra. Alternador entre dados de exemplo e pior caso fica só em desenvolvimento.
4. Confira no tamanho real do contêiner, em 320 px e com zoom de 200%.
5. Reporte por gravidade: quebrado (ilegível, ação inalcançável, dado errado), feio e frágil, com valor, efeito, correção e `arquivo:linha`, e diga o que resistiu. Em pedido de teste, corrija só depois de pedido.

Correções frequentes: `min-width: 0` na coluna de texto, `flex-shrink: 0` em avatar e ações, `overflow-wrap: anywhere` em e-mail e URL, plural com `Intl.PluralRules` e iniciais por grafema. Decida por campo entre quebrar ou truncar; não trunque valor, data ou número que a pessoa compara.

## Verificação da tela

Siga a seção **Verificação** do SKILL.md. Para esta tela, confirme também:

- Resultado renderizado sem sobreposição, corte indevido ou deslocamento inesperado.
- Ação principal identificável; estados hover, focus, active, disabled e error coerentes.
- Conteúdo essencial acessível sem hover, animação ou cor isolada.
- Overflow ocorre apenas em região intencional.

Não crie scaffolding, dependência, design system paralelo ou estilo novo sem necessidade demonstrada. Estrutura deve seguir conteúdo e tarefa, não template fixo.
