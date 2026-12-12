# Orion

Assistente desktop para Windows que entende pedidos em linguagem natural e executa ações no computador. Feito em Python e PySide6.

**Status:** v1 em desenvolvimento. Há a janela em três colunas, a cabeça holográfica animada, o chat com histórico editável e a ferramenta de abrir aplicativos. O caminho com o LLM ainda não foi testado com uma chave real.

## Requisitos

- Windows 10 ou 11
- Python 3.11 ou 3.12, **64 bits**
- Git
- Chave da API da NVIDIA ([build.nvidia.com](https://build.nvidia.com)), só para conversar com o modelo

## Instalação

No PowerShell, na pasta do projeto:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install PySide6==6.12.1 openai==3.68.0 python-dotenv==1.2.4
```

Não é preciso ativar o ambiente virtual: os comandos abaixo chamam o Python dele diretamente.

## Execução

```powershell
.venv\Scripts\python -m app
```

O cabeçalho tem dois modos. **COMANDO** funciona sem chave, com pedidos como `abrir calculadora`. **AGENTE** usa o modelo e exige a chave. O app abre em AGENTE quando há chave e em COMANDO quando não há. Programas permitidos: bloco de notas, calculadora, explorador de arquivos, paint e chrome.

Para conversar com o modelo, copie `.env.example` para `.env` e preencha `NVIDIA_API_KEY`. O `.env` não vai para o git, mas guarda a chave em texto puro: use só em desenvolvimento e não o compartilhe.

Outra opção, sem gravar a chave em disco, é defini-la no terminal antes de abrir o app:

```powershell
$env:NVIDIA_API_KEY = Read-Host "Chave"
.venv\Scripts\python -m app
```

A chave vale só para esse terminal. Não a escreva direto em um comando (fica no histórico) e não use `setx` (grava em texto puro no registro do Windows).

O modelo padrão é `nvidia/nemotron-3.5-lightning-30b-a3b`. Para trocar, defina a variável `ORION_MODELO`.

## Avaliar o modelo

Envia 8 pedidos de teste e mostra quantos o modelo resolveu corretamente, sem abrir nenhum programa. Exige a chave.

```powershell
.venv\Scripts\python -m app.avaliar
```

## Desenvolvimento

```powershell
.venv\Scripts\python -m pip install pytest==9.2.0 ruff==0.17.7 pre-commit==4.7.0
.venv\Scripts\pre-commit install
.venv\Scripts\python -m pytest
```

O hook de pre-commit roda `ruff check` e `ruff format`. Ele não roda os testes.

## Estrutura

| Caminho | Conteúdo |
|---|---|
| `app/` | Código do app: janela, painéis, histórico, cabeça animada, loop do LLM, ferramenta e fontes |
| `tests/` | Testes com pytest |
| `.docs/` | Planejamento das fases v1, v2 e v3 |
| `DESIGN.md` | Base visual |

Planejamento: comece pelo [índice](.docs/00-ORION-Indice.md).
