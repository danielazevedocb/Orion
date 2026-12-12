---
name: code-review
description: >-
  Revisa código com foco em riscos de correção, segurança, acessibilidade,
  performance e manutenção, alinhado às rules do projeto. Use quando o usuário
  pedir revisão de diff, PR ou branch, antes de merge ou após tarefa grande.
  Para auditoria de segurança Next.js/React, use security-audit-nextjs.
---

# Code review

## Escopo da revisão

Ajustar profundidade ao tamanho da mudança:

- **Pequena**: verificação rápida (correção, edge cases óbvios, estilo do repo).
- **Média**: fluxo completo, erros, testes faltantes, impacto em API/contratos.
- **Grande**: arquitetura, segurança, migração, rollback, observabilidade.

## Ordem de leitura sugerida

1. **Intenção**: o que a mudança deveria fazer (PR descrição ou resumo).
2. **Contratos**: tipos públicos, endpoints, eventos, schema.
3. **Lógica principal**: caminho feliz + erros.
4. **Segurança**: validação de entrada, authz, dados sensíveis, injeção, URLs.
5. **A11y/UI**: se houver mudança de interface, checar labels, foco, estados.
6. **Performance**: N+1, renders extras, payloads grandes.
7. **Manutenção**: duplicação, nomes, testes, comentários só onde necessário.

## Alinhamento com este projeto

- **Rules da stack**: identifique a stack pelos arquivos do projeto (`go.mod`, `pyproject.toml`, `next` no `package.json`, Expo) e leia só as rules aplicáveis em `.claude/rules/`. Cite a rule quando o achado decorrer dela; não cobre rule de outra stack.
- **Skills de domínio**: para mudança que toque tenant, pagamento ou Supabase, use as guias de `multitenant`, `pagamento` e `supabase` como checklist, lendo só a seção pertinente.
- **Context7** para uso correto de libs quando suspeitar de API incorreta.
- Mudanças **pequenas e revisáveis**; se o PR cresceu demais, sugerir divisão em PRs menores por tema ou dependência.
- Não pedir refactor não relacionado ao escopo do PR.
- Avalie diff e chamadores/contratos; reporte problemas introduzidos ou materialmente afetados pela mudança. Separe defeito comprovado de hipótese ou preferência.

## Formato da resposta

- Achados acionáveis primeiro, por impacto: arquivo/linha, cenário que dispara, consequência e correção proporcional.
- Separe bloqueadores de sugestões; omita categorias vazias e resumo que só repete diff.
- Informe validação e limites de evidência. Se nenhum problema for encontrado, diga isso sem garantir ausência absoluta de risco.
- Pergunte apenas quando informação do autor for essencial para decidir.

## Segunda passagem

Recomende revisão dedicada quando:

- a mudança toca autenticação, autorização, pagamento ou migração de dados: revisão por tema (segurança, dados, UI) por quem tem contexto do domínio;
- o diff passa de cerca de 500 linhas ou mistura temas: divisão em PRs menores antes de revisar a fundo;
- o repositório já tem CI, lint ou análise estática: confira se cobrem o risco antes de repetir o que a ferramenta já verifica.

Para auditoria de segurança Next.js/React, use `security-audit-nextjs`.

