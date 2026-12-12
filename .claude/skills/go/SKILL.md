---
name: go
description: >-
  Orienta Go moderno: módulos e versões, estrutura de pacotes, erros, context,
  concorrência (goroutines, canais, errgroup), interfaces, genéricos, net/http,
  slog, banco de dados, segurança, testes e ferramentas (gofmt, vet,
  golangci-lint, race, govulncheck). Use quando o projeto tiver go.mod ou o
  usuário pedir código, serviço, CLI, API ou testes em Go. Para revisão geral
  de diff ou PR use code-review (revisão de segurança de código Go fica aqui).
---

# Go

Identifique antes de alterar: versão em `go.mod` (`go` e `toolchain`), layout de módulos (`go.work`, múltiplos módulos), framework HTTP e ORM/driver em uso, e as ferramentas de lint e teste já configuradas. Preserve o que existe; não troque de router, logger ou biblioteca sem pedido. Consulte Context7 pela versão usada.

## Versões e módulos

- Versões com suporte (nov/2026): Go 1.26 e 1.27. Cada major tem suporte até duas novas saírem; a 1.25 saiu de suporte em ago/2026. Em projeto em versão sem suporte, sinalize o risco sem subir a diretiva `go` por conta própria. Confira em go.dev/doc/devel/release.
- Não use recurso acima da diretiva `go` do módulo. Marcos úteis: 1.21 `log/slog`, `slices`, `maps`, `min`/`max`, `clear`; 1.22 variável de loop por iteração e padrões de método/caminho no `http.ServeMux`; 1.23 `range` sobre funções (iteradores); 1.24 `testing.B.Loop`, `os.Root`, diretivas `tool` no `go.mod`; 1.25 `testing/synctest` e `sync.WaitGroup.Go`; 1.26 `new(expr)`; 1.27 métodos genéricos.
- Diretiva `go` define a semântica da linguagem: subir de `go 1.21` para `1.22` muda o escopo da variável de loop. Revise o código afetado ao subir.
- `go mod tidy` após mexer em dependências; commite `go.mod` e `go.sum`. Dependência nova só quando a stdlib não resolver. Em 1.24+, prefira a diretiva `tool` a um `tools.go` para ferramentas de desenvolvimento.
- `go fix` (1.26+) aplica modernizações automáticas; rode com `-diff` antes e revise o resultado.

## Estrutura

- Pacotes pequenos e coesos, nomeados pelo que fornecem (`user`, `billing`), em minúsculas e sem `util`/`common`/`helpers`. Evite `models`/`types` que viram depósito.
- `cmd/<app>/main.go` fino: lê configuração, monta dependências, inicia. Código reutilizável em pacotes. Use `internal/` para impedir importação externa. Não adote `pkg/` ou layouts de template só por convenção; siga o existente.
- Evite estado global mutável e `init()` com efeito colateral. Injete dependências por construtor (`NewService(repo Repo, log *slog.Logger)`), explícitas, sem container de DI.
- Retorne structs concretos, aceite interfaces. Defina a interface no consumidor, pequena (1 a 3 métodos), e só quando houver mais de uma implementação ou necessidade de fake em teste. Não crie interface para toda struct.
- Exporte o mínimo. Nomes sem repetir o pacote (`user.Service`, não `user.UserService`). Receptores curtos e consistentes; ponteiro quando muta ou o struct é grande, e não misture ponteiro e valor no mesmo tipo.
- Valor zero útil: projete tipos que funcionam sem construtor quando possível.

### Layout de projeto novo

Vale para projeto novo ou a pedido; em projeto existente, preserve o layout adotado.

- Comece simples: um módulo com `main.go` e poucos pacotes. Só crie diretórios quando houver código que os justifique.
- Servidor (binário próprio): comandos em `cmd/<app>/main.go`, lógica em `internal/`, e diretórios com arquivos não Go (migrações, deploy, scripts) no topo. Se surgirem pacotes úteis a outros projetos, separe-os em outro módulo.
- Biblioteca: pacote importável na raiz, apoio em `internal/`; comandos, se houver, em `cmd/`.
- Organize `internal/` por domínio ou funcionalidade (`internal/billing`, `internal/auth`), com handler, service e acesso a dados no mesmo pacote enquanto forem pequenos. Evite pastas por camada técnica (`controllers/`, `services/`, `repositories/`) em todo o projeto.
- Clean/Hexagonal (domain, usecase, ports/adapters) só quando o usuário pedir ou o projeto já usar, e de preferência no núcleo de um domínio complexo. Em serviço pequeno, avise do custo (mais pacotes, interfaces e mapeamentos) em vez de impor.
- Vários módulos no mesmo repositório: `go.work` para desenvolvimento local; não o commite se o projeto não o adota.

## Erros

- Erro é valor: verifique todo `err` imediatamente; nunca descarte com `_` sem motivo comentado. Retorne cedo (`if err != nil { return ... }`), caminho feliz sem indentação.
- Adicione contexto com `fmt.Errorf("carregar usuário %d: %w", id, err)`. Use `%w` para preservar a causa; sem prefixo "failed to" repetido em cada camada, em minúsculas e sem pontuação final.
- Compare com `errors.Is` e extraia tipo com `errors.As`, nunca com `==` ou comparação de string em erro embrulhado. Erros sentinela (`var ErrNotFound = errors.New(...)`) ou tipos de erro para o que o chamador precisa distinguir; use `errors.Join` para agregar.
- Trate o erro uma vez: ou registre no log, ou retorne. Log e retorno no mesmo ponto duplicam ruído.
- `panic` só para erro de programação irrecuperável ou invariante violada na inicialização; nunca para fluxo normal nem em código de biblioteca exposto. `recover` apenas na borda (handler HTTP, worker de goroutine) para evitar derrubar o processo, registrando o stack.
- Cuidado com interface nil: função que retorna `*MeuErro` nil como `error` produz erro não nulo. Retorne `nil` literal.
- Verifique o erro de `Close` em escrita (`defer` sem checagem esconde falha de flush); em leitura, `defer f.Close()` basta.

## Context

- Primeiro parâmetro `ctx context.Context` em toda função que faz I/O, espera ou pode ser cancelada. Não guarde `Context` em struct; propague.
- Use o contexto do request (`r.Context()`) e respeite `ctx.Done()` em loops longos e chamadas externas. Sempre `defer cancel()` após `WithCancel`, `WithTimeout` ou `WithDeadline`.
- `context.WithValue` só para dados do escopo da requisição (trace id, usuário autenticado), com chave de tipo próprio não exportado. Não passe parâmetros opcionais de função por ele.
- Defina timeouts em chamadas externas (HTTP, banco, gRPC). `http.Client` sem `Timeout` e sem contexto pode pendurar para sempre.

## Concorrência

- Antes de criar goroutine, saiba **quem a encerra** e **como ela termina**. Goroutine sem dono vaza. Todo `go func()` precisa de sinal de parada (contexto, canal fechado) e de espera (`sync.WaitGroup`, `errgroup`).
- Prefira `golang.org/x/sync/errgroup` (`g.SetLimit(n)` para limitar paralelismo) quando houver falha e cancelamento em grupo. Em 1.25+, `wg.Go(func(){...})` dispensa `Add`/`Done` manuais.
- Quem envia fecha o canal, nunca quem recebe; fechar duas vezes ou enviar em canal fechado dá panic. Canal sem buffer sincroniza; com buffer só quando o tamanho tem motivo. `select` com `ctx.Done()` em todo envio/recebimento que possa bloquear.
- Dado compartilhado: proteja com `sync.Mutex`/`RWMutex` (`defer mu.Unlock()`), `sync/atomic` ou confine a uma goroutine. Não copie structs que contêm mutex. "Compartilhe memória comunicando" não proíbe mutex quando ele é mais simples.
- Em Go 1.22+ cada iteração do `for` tem sua própria variável, então capturar `i`/`v` em closure é seguro. Em módulo com `go` menor que 1.22, ainda é preciso copiar a variável.
- Rode testes com `-race` no CI. Race condition é comportamento indefinido, não "flakiness".
- Limite concorrência (pool de workers, semáforo, `SetLimit`) em vez de uma goroutine por item de entrada ilimitada.
- Pare timers e tickers (`defer t.Stop()`). Use `time.NewTimer`/`context.WithTimeout` em vez de `time.After` dentro de loops quentes.

## Dados, slices e maps

- Pré-aloque quando o tamanho é conhecido (`make([]T, 0, n)`, `make(map[K]V, n)`). Slice nil e vazio são equivalentes para `len`/`range`/`append`; JSON os distingue (`null` vs `[]`).
- Fatiar compartilha o array subjacente: `append` em sub-slice pode sobrescrever o original. Copie (`slices.Clone`) antes de reter ou alterar. Sub-slice de dado grande mantém tudo vivo na memória.
- Map não é seguro para uso concorrente (nem leitura com escrita). Escrever em map nil dá panic. A ordem de iteração é aleatória: ordene chaves (`slices.Sorted(maps.Keys(m))`) quando a ordem importar.
- Use o pacote `slices` e `maps` (`slices.Contains`, `slices.SortFunc`, `maps.Clone`) em vez de laços manuais.
- Genéricos quando eliminam duplicação real de algoritmo ou contêiner (`func Map[T, U any]`); não substitua interface simples por genérico. `any` em API pública perde checagem de tipo.
- `string` é imutável e `[]byte`/`strings.Builder` evitam cópias em concatenação em laço. Conversão `string(b)` copia.

## HTTP (`net/http`)

- Em 1.22+, o `http.ServeMux` padrão atende a maioria das APIs: padrões `"GET /users/{id}"` e `r.PathValue("id")`. Use router de terceiros (chi, gin, echo) só se o projeto já usa ou se precisa de recurso que o mux não tem.
- Nunca use `http.ListenAndServe` ou `http.Server{}` nu em produção. Configure `ReadHeaderTimeout`, `ReadTimeout`, `WriteTimeout`, `IdleTimeout` e `MaxHeaderBytes`; o servidor sem timeout é vulnerável a conexões lentas (Slowloris).
- Limite o corpo com `http.MaxBytesReader`, valide o JSON com `json.NewDecoder(...).DisallowUnknownFields()` conforme o contrato, e trate erro de decode com 400.
- Desligamento limpo: `signal.NotifyContext(ctx, os.Interrupt, syscall.SIGTERM)` e `srv.Shutdown(ctx)` com prazo; feche pools e drene workers na ordem inversa da criação.
- Cliente: reuse um `http.Client` com `Timeout`; feche sempre `resp.Body` e **leia ou descarte o corpo** para reaproveitar a conexão. Confira `resp.StatusCode`, pois status de erro não vira `err`.
- Middleware como `func(http.Handler) http.Handler` (logging, recover, request id, autenticação). Não escreva no `ResponseWriter` depois de `WriteHeader` ou de corpo já enviado.
- Handlers finos: decodificam, validam, chamam o service, mapeiam erro de domínio para status. Retorne erro genérico ao cliente e registre o detalhe no log.

## Logging e observabilidade

- `log/slog` (1.21+) estruturado, logger injetado, `slog.With` para campos do escopo e `InfoContext(ctx, ...)` para correlação. JSON em produção. Não use `fmt.Println` nem `log.Fatal` fora do `main` (`Fatal` pula `defer`).
- Nada de segredo, token, senha ou dado pessoal em log ou mensagem de erro.
- Métricas e tracing com a stack do projeto (OpenTelemetry, Prometheus); propague o contexto para o trace seguir.
- `pprof` e `expvar` só em porta interna, nunca no listener público.

## Banco de dados

- `database/sql` (ou sqlx, pgx, GORM, sqlc, ent conforme o projeto): uma instância de `*sql.DB` compartilhada, que é um pool; configure `SetMaxOpenConns`, `SetMaxIdleConns`, `SetConnMaxLifetime`. Nunca abra conexão por request.
- Sempre variantes com contexto (`QueryContext`, `ExecContext`, `BeginTx`). Consulta parametrizada (`$1`/`?`), nunca `fmt.Sprintf` com entrada do usuário; nomes dinâmicos de coluna/tabela só de uma lista permitida.
- Feche `rows` (`defer rows.Close()`) e cheque `rows.Err()` após o laço. `sql.ErrNoRows` é tratado com `errors.Is`.
- Transação: `defer tx.Rollback()` logo após `BeginTx` (inofensivo depois do `Commit`) e `Commit` explícito com checagem de erro. Não faça chamada de rede dentro de transação aberta.
- Migrações versionadas (goose, golang-migrate, atlas ou a ferramenta do projeto), nunca alterar schema à mão ou por auto-migrate em produção. Garanta limites e unicidade com constraint no banco, não só checagem em código.
- Evite N+1; use `JOIN` ou consulta em lote.

## Segurança

- Entrada externa é hostil: valide tamanho, tipo e formato. Caminho de arquivo vindo do usuário com `filepath.Clean` não basta: use `os.Root`/`os.OpenRoot` (1.24+) ou valide que o resultado fica dentro do diretório base (path traversal).
- `os/exec`: passe comando e argumentos separados (`exec.Command("git", "log", ref)`), nunca `sh -c` com entrada do usuário. Valide o argumento contra injeção de flag (prefixo `-`).
- Segredos e números aleatórios de segurança com `crypto/rand`, não `math/rand`. Compare tokens com `subtle.ConstantTimeCompare` ou `hmac.Equal`. Senha com Argon2id/bcrypt/scrypt (`golang.org/x/crypto`), nunca SHA/MD5 simples.
- TLS: não use `InsecureSkipVerify: true` nem versão mínima baixa; deixe os padrões da stdlib. Em requisição a URL fornecida pelo usuário, bloqueie hosts internos (SSRF) e limite redirects.
- `html/template` (não `text/template`) para HTML, para escapar por contexto. JWT: valide `alg` esperado, `exp` e `aud`.
- Pacote `unsafe` e `cgo` só com justificativa revisada. Verifique também overflow em conversões de inteiro vindo de fora.
- Dependências: rode `govulncheck ./...` (analisa só o código alcançável) e mantenha-as atualizadas. Cuidado com módulos sem manutenção; confira o caminho de importação (typosquatting).
- Configuração por variáveis de ambiente/arquivo, validada na inicialização; falhe cedo se faltar valor obrigatório; documente em `.env.example`.

## Testes

- Pacote `testing` com testes em tabela e subtestes (`t.Run`), arquivos `*_test.go`. Use `t.Helper()` em helpers, `t.Cleanup`, `t.TempDir()`, `t.Setenv`, `t.Parallel()` quando os casos são independentes. Teste o comportamento observável (pacote `x_test` para API pública), não detalhe interno.
- Nomes de caso claros, comparação com `cmp.Diff` (`go-cmp`) ou `testify` se o projeto já usar; mensagem `got X, want Y`.
- Fakes e interfaces pequenas no lugar de mocks gerados em excesso. HTTP com `httptest.NewServer`/`httptest.NewRecorder`; banco real em container (testcontainers) ou transação revertida; nunca o banco de dev.
- Tempo e concorrência: injete relógio ou use `testing/synctest` (1.25+) em vez de `time.Sleep`. Rode `go test -race ./...`.
- Benchmarks com `b.Loop()` (1.24+) e `-benchmem`; meça antes de otimizar com `pprof`. Fuzzing (`FuzzXxx`) para parsers e dados externos.
- Cobertura é sinal, não meta: `go test -cover`, foque em caminhos e erros críticos.

## Ferramentas e qualidade

- Antes de concluir: `gofmt` (ou `goimports`/`gofumpt` do projeto), `go vet ./...`, `go test -race ./...`, e o linter do projeto (`golangci-lint run`; confira se a configuração é v1 ou v2 antes de editar `.golangci.yml`).
- Build reprodutível: `CGO_ENABLED=0` e `-trimpath` para binários estáticos quando não há cgo; `-ldflags "-s -w"` reduz tamanho. Imagem Docker multi-stage com binário em `scratch`/distroless; em container, o runtime ajusta `GOMAXPROCS` ao limite de CPU em 1.25+; antes disso, use `automaxprocs`.
- Documente pacotes e símbolos exportados com comentário começando pelo nome. `go doc` e `pkg.go.dev` leem isso.
- Não relate sucesso sem rodar o que foi pedido; informe o que não pôde ser verificado.

## Anti-padrões

- Ignorar `err`, ou fazer `panic` em vez de retornar erro.
- Goroutine sem condição de término; `go func()` sem `ctx`/`WaitGroup`.
- `http.Client` e `http.Server` sem timeout; `resp.Body` sem `Close`.
- Interface gigante definida no produtor, ou criada para tudo "por testabilidade".
- Estado global, `init()` com efeito colateral, singleton de banco acessado por import.
- `time.Sleep` para sincronizar testes; `time.After` dentro de laço.
- Comparar erro com `==` ou string em vez de `errors.Is`/`errors.As`.
- `context.Background()` no meio de handler em vez de propagar `r.Context()`.
- Pacotes `utils`, `common`, `helpers`; ciclo de import contornado com mais interfaces em vez de rever o desenho.
