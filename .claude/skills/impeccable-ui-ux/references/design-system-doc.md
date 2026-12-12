# Documento do design system (DESIGN.md)

Use ao criar ou alterar frontend, em projeto novo ou existente. Todo projeto com interface mantém um `DESIGN.md` na raiz (ou no caminho de documentação já adotado) que registra a fonte da verdade visual.

## Quando criar ou atualizar

- **Projeto novo:** crie o `DESIGN.md` junto da base visual, antes das primeiras telas, com as decisões tomadas (direção, tokens, tipografia, componentes base).
- **Projeto existente sem `DESIGN.md`:** crie-o a partir do que o código já define (Tailwind/`@theme`, variáveis CSS, `components.json`, theme provider, componentes compartilhados, tema mobile). Documente o que existe; não invente nem redesenhe.
- **`DESIGN.md` existente:** leia antes de decidir aparência, siga-o e atualize apenas o que a mudança alterou (novo token, variante, componente ou decisão).
- Se o código e o documento divergirem, o código em produção vale; corrija o documento e avise o usuário da divergência.
- Ao criar token, variante ou componente recorrente, registre-o no mesmo trabalho. Não registre valores isolados nem telas específicas.

## Conteúdo mínimo

Mantenha curto, factual e verificável. Omita seções sem conteúdo real.

1. **Visão:** produto, público, tarefa principal e direção visual em uma frase (ver [direção visual](visual-direction.md)).
2. **Stack de UI:** biblioteca de componentes, estilização, ícones, fontes e versões instaladas.
3. **Tokens:** tabela com papel, valor (claro/escuro quando houver) e uso; cobre cor, tipografia, espaçamento, raio, elevação e movimento, com o arquivo onde cada token vive.
4. **Tipografia:** famílias, papéis, escala e limites de largura de linha.
5. **Componentes:** base compartilhada, variantes permitidas e onde ficam; quando usar cada um.
6. **Padrões:** layout, grade e breakpoints, estados (carregamento, vazio, erro, sucesso, sem permissão), formulários, tabelas e feedback.
7. **Acessibilidade e movimento:** contraste mínimo, foco visível, alvos de toque, `prefers-reduced-motion`.
8. **Tom e microcopy:** idioma, tratamento e vocabulário fixo do produto.
9. **Decisões e pendências:** escolhas com motivo, e o que ainda não foi definido.

## Regras

- Escreva no idioma do produto e em linguagem direta.
- Referencie arquivos e tokens reais; não copie código extenso.
- Sem renderização ou leitura do código, não declare valores que não foram observados.
- Não adicione dependência nem migre o design system só para preencher o documento.
