---
name: threejs
description: >-
  Orienta Three.js e React Three Fiber: cena, câmera e renderer, geometria, materiais, luzes, texturas, carregamento e otimização de modelos glTF, animação, interação, shaders, pós-processamento e desempenho, em WebGL ou WebGPU/TSL. Use quando o projeto usar three ou @react-three/fiber ou o usuário pedir cena ou modelo 3D na web. Para animação de interface 2D, use impeccable-ui-ux ou gsap.
---

# Three.js

## Antes de usar

- Confira no package.json as versões de `three`, `@react-three/fiber` e `@react-three/drei`. As referências miram o three.js r186; em outra versão, confirme a API no Context7 ou no código instalado e não faça upgrade sem pedido.
- Preserve o renderer adotado (WebGL ou WebGPU); não migre sem pedido.
- Comandos `npx` e URLs de CDN nas referências são exemplos: use o gerenciador de pacotes do projeto, não adicione dependência sem necessidade e não sobrescreva o modelo original ao otimizar.
- Em Next.js, a cena fica em Client Component.
- Descarte geometrias, materiais e texturas ao desmontar.

## Referências

Leia somente as pertinentes à tarefa:

| Tarefa | Referência |
| --- | --- |
| Cena, câmera, renderer, loop, hierarquia, limpeza | [fundamentals](references/fundamentals.md) |
| React Three Fiber e drei | [react-three-fiber](references/react-three-fiber.md) |
| Formas, buffers, instancing, texto 3D | [geometry](references/geometry.md) |
| Materiais e PBR | [materials](references/materials.md) |
| Luzes, sombras, HDR | [lighting](references/lighting.md) |
| Texturas, UV, render targets | [textures](references/textures.md) |
| Carregar glTF, texturas e ambientes | [loaders](references/loaders.md) |
| Comprimir e validar modelos com gltf-transform | [asset-pipeline](references/asset-pipeline.md) |
| Clips, esqueleto, morph targets | [animation](references/animation.md) |
| Raycasting, controles, arraste | [interaction](references/interaction.md) |
| GLSL e TSL | [shaders](references/shaders.md) |
| Bloom, profundidade de campo e outros efeitos | [postprocessing](references/postprocessing.md) |
| Cena lenta ou memória alta | [performance](references/performance.md) |

## Verificação

Renderize no navegador, confira console, redimensionamento, desmontagem e desempenho em celular quando for alvo. Ofereça alternativa sem 3D quando o conteúdo for essencial e respeite movimento reduzido. Declare o que não foi observado.

Origem: cloudai-x/threejs-skills (MIT); ver [aviso de terceiros](NOTICE.md).
