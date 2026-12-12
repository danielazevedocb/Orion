# QR codes — geração, leitura e exportação

Use biblioteca existente e confirme API/versão via Context7. QR code transporta conteúdo; não autentica usuário nem autoriza acesso.

## Biblioteca e plataforma

| Necessidade | Opção quando compatível |
|---|---|
| PNG, data URL ou SVG em Node | `qrcode` |
| Web | `react-qr-code` ou biblioteca existente |
| React Native/Expo | `react-native-qrcode-svg` e `react-native-svg` compatível |
| PDF | Biblioteca existente com formato suportado |
| Leitura por câmera | Scanner da plataforma; geradores não são scanners |

Não instale todas as opções. Em Expo, use `npx expo install` para dependências que precisam combinar com SDK, especialmente `react-native-svg`; confira Expo Go/Development Build.

## Payload e segurança

- URLs usam domínio/base configurado e protocolo permitido. Ao ler QR de terceiros, não abra links/execute conteúdo automaticamente; valide e mostre destino/ação quando apropriado.
- Use URL curta e estável com ID ou slug conforme produto. UUID não invalida QR; slug mutável pode invalidá-lo. Planeje redirecionamento quando endereço puder mudar.
- Acesso público só para recurso público por definição. Recursos privados preservam autenticação/autorização no destino e nos endpoints de geração/exportação.
- Não coloque credenciais permanentes ou PII na URL. Convite/ticket exige token opaco aleatório com escopo, expiração e consumo/revogação no servidor. ID previsível não comprova posse.
- QR de pagamento/Pix usa payload de fonte/gateway autorizado; confirme recebedor, valor e status no servidor. Imagem legível não prova pagamento.
- Limite tamanho/conteúdo e volume de geração para evitar abuso de memória/CPU.

## Legibilidade

- Preserve quiet zone de pelo menos quatro módulos em todos os lados. Em `qrcode`, `margin: 4` é padrão; não reduza para 2 por estética.
- SVG sem margem exige fundo/padding suficiente em torno do símbolo; preserve área na exportação.
- Use contraste, módulos nítidos e fundo opaco quando impressão for desconhecida. Não distorça proporção.
- Escolha ECL conforme ambiente. Mais correção aumenta densidade; H não garante que qualquer logo possa cobrir código.
- Impressão depende de módulos, tamanho físico e DPI. Não imponha 400px como garantia universal. Teste no tamanho final com câmeras reais.

## Geração em Node

Adapte import ao módulo/configuração TypeScript do projeto:

```typescript
import * as QRCode from 'qrcode';

const options = { margin: 4, errorCorrectionLevel: 'M' as const };

export async function generatePng(payload: string): Promise<Buffer> {
  return QRCode.toBuffer(payload, { ...options, type: 'png', scale: 6 });
}

export async function generateSvg(payload: string): Promise<string> {
  return QRCode.toString(payload, { ...options, type: 'svg' });
}
```

`toDataURL` retorna data URL, não apenas bytes/base64 puro. Defina resposta/armazenamento conforme contrato.

## Exportação, PDF e Storage

- Geração sob demanda ou cache/Storage depende de custo real; persistir não é obrigatório. Cache reflete payload, opções e escopo.
- PDF preserva margem, posição dentro da página e tamanho dos módulos. Confira suporte a SVG; caso contrário use PNG adequado. Trate fontes/Unicode e labels longos.
- Limite exports em lote/concorrência; não carregue volume ilimitado de imagens.
- Defina `Content-Type`/disposition e filename seguro; não interpole input cru em headers.
- Storage público ou URLs assinadas conforme conteúdo. Banco, geração e upload têm falhas parciais; trate limpeza/retry e invalidação.

## Validação

- [ ] Payload correto, estável e validado; acesso privado preservado.
- [ ] Quiet zone, contraste, proporção e ECL adequados.
- [ ] Câmera real, tela e impressão no tamanho final quando aplicável.
- [ ] PDF não corta símbolos/margens/labels.
- [ ] Expiração/revogação e ausência de credenciais permanentes quando QR concede acesso.
- [ ] Export/cache/Storage preservam isolamento e limites.

## Fontes

- [Node QRCode](https://github.com/soldair/node-qrcode)
- [DENSO WAVE — quiet zone](https://www.qrcode.com/en/howto/code.html)
- [Expo CLI](https://docs.expo.dev/more/expo-cli/)