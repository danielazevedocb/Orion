# React Best Practices — cópia local

Este diretório adapta as guidelines da Vercel e preserva a atribuição original. A versão upstream em metadata não significa que as correções locais foram publicadas pela Vercel.

- `SKILL.md`: escopo, compatibilidade e seleção de regras.
- `rules/`: 70 regras canônicas; `_sections.md` define categorias e `_template.md` o formato.
- `AGENTS.md`: compilação das regras com data de revisão local.
- `metadata.json`: origem e revisão local.

Ao alterar uma regra, sincronize a seção correspondente no documento compilado e os títulos/índice se necessário. Não carregue o documento completo por padrão.

Esta cópia não inclui `package.json`, `src/`, scripts pnpm nem `test-cases.json` do projeto upstream. Não rode `pnpm install/build/validate` aqui como se esses arquivos existissem. Confira YAML/frontmatter, links locais e equivalência entre regras e seções compiladas com ferramentas disponíveis.

Use Context7 para APIs na versão instalada. Exemplos são recortes conceituais; imports/helpers da aplicação e guards de erro precisam ser adaptados ao projeto. Não use números de benchmarks como garantia universal nem adote novas dependências só por esta skill.

Origem: [Vercel agent skills](https://github.com/vercel-labs/agent-skills). Referências técnicas ficam em cada regra.
