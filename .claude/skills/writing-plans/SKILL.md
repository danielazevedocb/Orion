---
name: writing-plans
description: >-
  Produz planos técnicos e de implementação em markdown: contexto, objetivos,
  fora de escopo, abordagem, passos ordenados, riscos, critérios de pronto e
  validação. Use quando o usuário pedir plano, desenho de solução, roadmap,
  especificação antes de codar ou revisão de plano existente. Para PRD de
  produto, use prd-generator.
---

# Writing plans

## Objetivo

Entregar **planos claros e acionáveis** (implementação, refator, migração, feature) quando o usuário pedir um plano. Se também pedir implementação, use plano como etapa interna e prossiga.

## Estrutura padrão do plano

Use a estrutura que facilitar execução; omita seções inaplicáveis sem criar texto apenas para justificar ausência.

1. **Contexto**: problema, estado atual, restrições (stack, prazo, compliance).
2. **Objetivos**: o que deve ser verdadeiro ao final (mensurável quando possível).
3. **Fora de escopo**: o que não será feito neste plano.
4. **Abordagem**: decisão principal em 1–2 parágrafos; alternativas descartadas em bullet curto (opcional).
5. **Plano de execução**: passos **ordenados**, com dependências; marcar o que é paralelizável.
6. **Arquivos / módulos tocados**: lista ou tabela enxuta (caminhos relativos ao repo).
7. **Riscos e mitigação**: apenas os riscos materiais; migrações podem exigir rollout e rollback.
8. **Critérios de pronto**: checklist objetiva (testes, métricas, revisão).
9. **Validação**: como verificar (comandos, cenários manuais, smoke).

## Regras de qualidade

- **Uma recomendação principal** quando houver trade-offs; opções extras só se forem equivalentes.
- **Sem código de produção** no plano, exceto pseudocódigo ou assinaturas quando esclarecem contrato.
- **Nomes e caminhos** alinhados ao projeto; se incerto, marcar como suposição.
- **Proporcional**: plano pequeno para mudança pequena; não inflar com burocracia.
- **Mudança trivial** (renomear, ajuste de uma linha, texto): responda com 3 a 6 passos curtos e uma linha de validação, sem as seções de contexto, objetivos, fora de escopo e riscos, a menos que algo concreto as justifique. Proporcional vale mais que a estrutura padrão.

## Integração com outras skills

- Se **brainstorming** estiver ativa: respeitar o escopo pedido pelo usuário. Só aguarde aprovação quando ela for parte explícita do pedido.
- Se o usuário pedir **modo compacto** com token-efficiency: manter a mesma estrutura lógica, mas seções em bullets mínimos.

## Saída

- Markdown limpo, hierarquia consistente (`##` / `###`).
- Se faltar informação crítica: listar **perguntas objetivas** no topo ou após Contexto, em vez de bloquear o plano inteiro.


