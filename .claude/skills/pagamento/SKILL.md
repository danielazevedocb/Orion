---
name: pagamento
description: >-
  Integra pagamentos e assinaturas SaaS: cobranças, planos, webhooks,
  idempotência e status de assinatura em gateways como Stripe ou Asaas. Use
  quando a tarefa envolver checkout, cobrança recorrente, webhook de gateway ou
  acesso condicionado a plano.
---

# pagamento

Confirme SDK, versão da API e eventos via Context7 e documentação oficial do gateway. Autentique webhooks conforme provedor (assinatura Stripe; token dedicado Asaas), trate idempotência e concorrência e mantenha segredos no servidor.

## Seções do guia

Leia em [references/guide.md](references/guide.md) somente a seção pertinente:

- Preço, moeda, trial, proration, cancelamento ou checkout hospedado: **Contrato de cobrança**.
- SDK, `apiVersion` ou webhook Stripe: **Stripe**.
- Ambientes, credenciais ou webhook Asaas: **Asaas**.
- Retry, duplicata, eventos fora de ordem ou idempotency key: **Entrega, idempotência e ordem**.
- Status de assinatura, renovação, várias assinaturas ou liberação de acesso: **Status, períodos e acesso**.

## Fluxo

1. Detecte gateway, SDK, versão de API e modelo de cobrança já usados. Não troque gateway nem fixe versão nova sem pedido.
2. Leia as seções pertinentes acima.
3. Implemente autenticação do webhook antes de qualquer processamento e persistência durável antes do `2xx`.
4. Teste em Sandbox/test mode, incluindo evento duplicado e fora de ordem.
5. Feche com a seção **Validação** do guia e relate o que não foi verificado.
