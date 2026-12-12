---
name: qrcode
description: >-
  Gera, lê e exporta QR codes em web, backend ou mobile, com legibilidade e
  payload seguro. Use quando o usuário pedir QR code para URLs, convites,
  tickets, Pix ou outros recursos, incluindo exportação em PNG, SVG ou PDF.
---

# qrcode

Confira API e versão via Context7. Preserve quiet zone de quatro módulos, valide conteúdo/destino e permissões no servidor. QR code não exige acesso público nem substitui autenticação.

## Seções do guia

Leia em [references/guide.md](references/guide.md) somente a seção pertinente:

- Escolha de biblioteca por plataforma ou leitura por câmera: **Biblioteca e plataforma**.
- Conteúdo da URL, convite/ticket, Pix ou leitura de QR de terceiros: **Payload e segurança**.
- Margem, contraste, ECL, logo ou impressão: **Legibilidade**.
- PNG/SVG em Node: **Geração em Node**.
- PDF, lote, cache, Storage ou download: **Exportação, PDF e Storage**.

## Fluxo

1. Detecte biblioteca e plataforma já usadas; não instale todas as opções.
2. Leia as seções pertinentes acima.
3. Defina payload estável e autorizado antes da aparência.
4. Teste com câmera real no tamanho final (tela e, se aplicável, impressão).
5. Feche com a seção **Validação** do guia e relate o que não foi verificado.
