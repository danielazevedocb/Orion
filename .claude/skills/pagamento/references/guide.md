# Pagamentos e assinaturas

Preserve gateway, SDK, moeda e modelo de cobrança. Confira documentação da versão instalada e da conta antes de implementar. Pix, boleto, recorrência e previews dependem de gateway, região, conta e API; não use tabela estática como garantia.

## Contrato de cobrança

- Autorize customer, tenant, assinatura e operação no servidor. IDs ou metadata do cliente não comprovam vínculo.
- Resolva preço, moeda, descontos e recorrência no catálogo autorizado. Não aceite valor final calculado somente no browser.
- Use unidades/precisão exigidas pelo gateway; evite aritmética financeira com ponto flutuante sem estratégia de precisão.
- Defina trial, proration, grace period, cancelamento imediato/ao fim do período, reembolso e disputa conforme produto. Não imponha ciclo de status de tenant.
- Prefira Checkout/Elements/portal ou solução hospedada quando atender ao fluxo. Não armazene dados de cartão na aplicação por conveniência.

## Stripe

- Instale `stripe` pelo gerenciador existente só se necessário. SDK Node moderno inclui tipos; não adicione `@types/stripe` por padrão.
- Não fixe `apiVersion` antiga nem troque para `latest` automaticamente. Alinhe SDK, API e versão de eventos do endpoint. Preserve pin existente até planejar/validar migração.
- Para integração nova, confira versão padrão do SDK; override exige versão suportada/testada, sem cast para esconder incompatibilidade.

```typescript
import Stripe from 'stripe';

const key = process.env.STRIPE_SECRET_KEY;
if (!key) throw new Error('Configuração Stripe ausente');
const stripe = new Stripe(key);
```

O exemplo usa versão padrão do SDK; não substitui configuração de integração existente.

### Webhook Stripe

1. Preserve bytes do body. Verifique `Stripe-Signature` com `webhooks.constructEvent` e segredo do endpoint antes de processar.
2. Em NestJS, configure raw body conforme adapter/versão; `rawBody: true` é opção oficial com parser integrado. Em Next.js Route Handler, leia body cru uma única vez.
3. Segredo de endpoint e API key têm funções distintas. Segredo do listener CLI pode diferir do dashboard.
4. Não desabilite tolerância temporal de assinatura; investigue body, segredo, relógio e configuração.
5. Confira formato do evento. Campos de Invoice/Subscription e expansões como `latest_invoice.payment_intent` dependem da versão; não copie payload antigo nem force cast para ignorar mudança.

## Asaas

- Use cliente HTTP existente com timeout/erros; não imponha Axios nem afirme ausência de SDK sem conferir documentação atual.
- API v3: produção `https://api.asaas.com/v3`; Sandbox `https://api-sandbox.asaas.com/v3`. Use chave do mesmo ambiente.
- API calls usam credencial no mecanismo documentado (`access_token` na API v3). Webhook tem outro token: configure `authToken` forte e valide header `asaas-access-token` antes do payload. Não reutilize API key como token de webhook.
- Valide schema/tamanho e correlacione IDs de payment/customer/subscription com registros internos. Nome esperado do evento não autentica origem.
- Confira catálogo atual de eventos habilitados. Não presuma eventos de cobrança e assinatura intercambiáveis.

## Entrega, idempotência e ordem

Webhooks podem chegar repetidos, concorrentemente ou fora de ordem.

1. Autentique entrega e valide payload.
2. Registre evento com chave única por gateway, ambiente/conta e ID. Inclua vínculo interno validado.
3. Retorne `2xx` após persistência/aceite durável ou processamento concluído. Falha de enqueue/persistência exige erro apropriado para retry; não confirme trabalho só na memória.
4. No consumidor, aplique mudança de estado e conclusão atomicamente quando possível. Deduplicação sozinha não torna emails, chamadas externas ou efeitos financeiros idempotentes; use chave estável por operação e outbox/fila quando necessário.
5. Não marque concluído antes dos efeitos. Trate falha/retry e concorrência para que evento registrado e incompleto possa ser retomado.
6. Não deduza ordem pelo horário de chegada. Use transições válidas e, quando necessário, consulte gateway. Evento antigo não pode reativar assinatura cancelada indevidamente.

Requests de criação/cobrança usam idempotency key por operação lógica quando suportado. Retry da mesma operação reutiliza chave; nova operação usa outra. Não repita mutações financeiras cegamente após timeout.

## Status, períodos e acesso

- Use períodos/valores efetivos da API/evento na versão correta. Não calcule renovação com `new Date() + 1 mês`: ignora anualidade, trial, proration e eventos atrasados.
- Customer pode ter várias assinaturas. Não atualize todas só por customer ID; reconcilie assinatura/fatura/operação específica.
- Separe estado financeiro de permissão de uso. Atraso/cancelamento não implica suspensão imediata do tenant.
- Trate recursos ausentes, moeda divergente, duplicação, reembolso, chargeback, cancelamento pendente e pagamento assíncrono conforme contrato.
- Redirect de sucesso do checkout não confirma pagamento. Use estado validado no servidor e webhook/reconciliação.

## Validação

- [ ] Segredos no servidor, configuração validada e ambientes separados.
- [ ] Tenant/customer/assinatura e catálogo autorizados.
- [ ] Stripe valida assinatura/body cru; Asaas valida token dedicado.
- [ ] Duplicatas, concorrência, falha após persistência e eventos fora de ordem tratados.
- [ ] Períodos, cancelamento e proration respeitam contrato/gateway.
- [ ] Testes em Sandbox/test mode e monitoramento/reconciliação.

## Fontes oficiais

- [Stripe Node e TypeScript](https://github.com/stripe/stripe-node#typescript)
- [Stripe webhooks](https://docs.stripe.com/webhooks)
- [Stripe API versioning](https://docs.stripe.com/api/versioning)
- [Asaas Sandbox](https://docs.asaas.com/docs/sandbox)
- [Asaas — webhooks](https://docs.asaas.com/docs/receive-asaas-events-at-your-webhook-endpoint)