# Uso de Material Design 3

Use quando usuário solicitar Material Design, projeto já adotar M3 ou app mobile/Android novo precisar de base para design system. Em projeto web novo sem design system, a preferência é shadcn/ui + Magic UI (`.claude/rules/02-shadcn.md`). Material fornece princípios, tokens, componentes e comportamento; não exige copiar aparência de produto Google.

Fontes principais:

- [Material Design 3](https://m3.material.io/)
- [Foundations](https://m3.material.io/foundations/)
- [Design tokens](https://m3.material.io/foundations/design-tokens/overview)
- [Layout](https://m3.material.io/foundations/layout/understanding-layout/overview)
- [Components](https://m3.material.io/components)

Consulte Context7 e documentação oficial atual antes de usar API, biblioteca ou especificação de componente. Diferencie guideline de design e implementação disponível: componente documentado pode não possuir biblioteca oficial para toda plataforma.

## Aplicação

1. Preserve identidade, público, domínio e design system existente. M3 complementa lacunas; não substitui decisões válidas.
2. Organize tokens em papéis: referência, sistema e componente. Mapeie cores, tipografia, forma, elevação e movimento para nomes semânticos, evitando valores soltos.
3. Escolha componente pelo comportamento, hierarquia e acessibilidade. Adapte cor, tipo, forma e densidade aos tokens do produto.
4. Use estados consistentes para hover, focus, pressed, dragged, selected, disabled, loading e error quando aplicáveis.
5. Adapte layout conforme espaço, conteúdo, convenções e ergonomia. Breakpoints orientam mudança de composição; não servem apenas para reduzir tamanhos.
6. Valide contraste, foco, toque, texto ampliado, movimento reduzido e fluxo completo. Material não substitui critérios de acessibilidade do projeto.

## Evitar efeito de template

- Não instalar biblioteca Material somente para obter aparência.
- Não copiar paleta, raio, FAB, top app bar, cards ou navegação sem necessidade do produto.
- Não combinar componentes Material com tokens locais incompatíveis sem camada clara de adaptação.
- Não usar expressividade como decoração. Cor, forma e movimento devem reforçar hierarquia, estado ou identidade.
- Não trocar padrão conhecido do produto por componente M3 apenas porque parece mais moderno.

Exemplos de adaptação:

- SaaS operacional: use papéis semânticos, estados e layout adaptativo; mantenha densidade compacta, tabelas e navegação próprias do produto.
- Aplicativo de consumo: componentes expressivos podem funcionar quando marca e contexto sustentarem cor, forma e movimento.
- Site editorial ou marketing: aproveite tokens, acessibilidade e comportamento responsivo; composição visual não precisa parecer aplicativo Material.

Resultado bom parece sistema do produto: repetível, legível, acessível e específico. M3 permanece estrutura de decisão, não fantasia visual.
