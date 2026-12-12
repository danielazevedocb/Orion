# Interfaces com muitos dados

Use em tabelas, listas administrativas, dashboards operacionais, filtros, busca, paginação e ações em lote. Reuse o componente de tabela/lista e o data layer do projeto; não troque biblioteca para obter um recurso pontual.

## Estrutura

- Defina a tarefa principal da tela: encontrar um item, comparar valores, agir em lote ou monitorar mudança. Colunas, ordenação padrão e ações seguem essa tarefa.
- Mostre primeiro as colunas que decidem a ação. Alinhe números à direita, com unidade e precisão consistentes; texto à esquerda.
- Mantenha densidade compatível com uso frequente. Linhas compactas são válidas em ferramenta operacional; garanta alvo de clique e foco visíveis.
- Cabeçalho fixo e primeira coluna fixa quando a tabela rolar e o contexto se perder.

## Filtros, busca e ordenação

- Filtros ativos ficam visíveis e removíveis individualmente, com opção de limpar todos.
- Reflita filtros, busca, ordenação e página na URL quando o projeto já fizer isso ou quando o usuário precisar compartilhar a visão.
- Busca com debounce e estado de "buscando"; resultado vazio diz o que foi buscado e como ampliar.
- Ordenação expõe direção atual de forma visual e acessível (`aria-sort` em tabela HTML).

## Paginação e volume

- Escolha paginação, "carregar mais" ou scroll infinito conforme tarefa: comparação e retorno a um item favorecem paginação; consumo contínuo favorece scroll.
- Informe total ou faixa exibida quando o dado existir. Preserve posição e seleção ao voltar de um detalhe.
- Listas muito longas usam virtualização já disponível; não renderize milhares de linhas sem necessidade.
- Carregamento preserva layout com skeleton da mesma altura; atualização em segundo plano não pisca a tabela inteira.

## Seleção e ações em lote

- Seleção mostra contagem e escopo ("12 selecionados nesta página" × "todos os 340 resultados").
- Ações destrutivas em lote confirmam quantidade e objeto, e informam resultado parcial quando parte falhar.
- Autorização das ações continua no servidor; esconder botão não protege a operação.

## Responsividade

- Em largura estreita, não espreme todas as colunas. Prefira priorizar colunas, transformar linha em card resumido com acesso ao detalhe ou permitir rolagem horizontal intencional dentro da região da tabela.
- Ações por linha permanecem alcançáveis por teclado e toque.

## Acessibilidade

- Tabela de dados usa marcação de tabela real (`table`, `th`, `scope`) ou o padrão ARIA de grid apenas quando houver navegação por célula.
- Caption ou título associado descreve a tabela. Ícones de status têm texto ou nome acessível.
- Mudanças assíncronas relevantes (resultado de filtro, ação em lote) são anunciadas sem excesso.
