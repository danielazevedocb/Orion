---
description: Composição de shadcn/ui + Magic UI quando projeto usa ou adota essa combinação
alwaysApply: false
---

# shadcn/ui + Magic UI

- Preserve outro design system já adotado. Em projeto novo sem design system, use esta combinação quando compatível com objetivo e stack.
- Reuse componentes existentes. Use shadcn/ui como base de controles e formulários; use Magic UI para componentes visuais e efeitos quando agregarem clareza ou identidade.
- Evite duas implementações para mesmo controle. Preserve API, tokens, tema, foco, estados e responsividade.
- Adapte componentes Magic UI à identidade do projeto. Respeite prefers-reduced-motion; evite animação em tarefa crítica ou destrutiva.
- Estrutura: shadcn/ui e Magic UI são código dentro do projeto, adicionado pelo CLI (`npx shadcn@latest add <item>` ou `@magicui/<item>`). O `components.json` define os aliases (`components`, `ui`, `lib`, `hooks`, `utils`) que o CLI usa para posicionar arquivos e reescrever imports, e eles dependem do alias do `tsconfig.json` (inclua `src/` quando houver). Preserve os dois em sincronia e confira onde o CLI gerou cada arquivo.
- Mantenha os componentes adicionados pelo CLI no alias `ui` (`components/ui`), que é onde o shadcn grava; confira onde cada item do Magic UI foi gravado antes de assumir o mesmo destino. Componentes próprios que compõem esses primitivos ficam fora de `ui/` (`components/` ou pasta da feature), para não misturar com o que o CLI pode regenerar. `cn` fica em `lib/utils`. Antes de sobrescrever um componente já customizado, compare o diff.
- Reuse padrão de formulários do projeto; React Hook Form e Zod não são obrigatórios por causa de shadcn/ui.
- Confira documentação atual via Context7 antes de instalar ou alterar componentes.
