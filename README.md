# Assistente da Vereda RH: resposta a seis incidentes

## Visão geral

O assistente de RH da Vereda respondia 200 e errava: entregava dados de uma empresa a outra, saldo de férias de um colega e benefício revogado, custava três vezes mais, repetia um pedido de senha escondido num documento e espalhava CPF na telemetria. Este repositório tem o diagnóstico dos seis incidentes, uma suíte que os reproduz, as correções em `app/` e um gate que impede a volta deles.

A arquitetura mudou em volta da chamada ao modelo. O cache de respostas passou a ter um escopo com tudo de que a resposta depende e deixou de guardar resposta pessoal. O índice e os caches são tratados como derivados dos documentos. O prompt vai do estável para o variável. O conteúdo publicado é filtrado antes de entrar no índice, e a saída do modelo é verificada antes de sair. A telemetria passa por um OpenTelemetry Collector, que redige dados pessoais.

## Como rodar

Requisitos: Docker com Compose v2, Python 3.10 ou mais novo (só a biblioteca padrão) e as portas 8000, 8090, 8091, 5432 e 16686 livres. No Linux e no macOS, troque `python` por `python3` se for o caso.

**Production** (padrão), a partir de um ambiente limpo:

```bash
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Development**, em que as mensagens enviadas ao modelo vão para o trace. A variável `APP_ENV` é lida pelo `compose.yaml`:

```bash
APP_ENV=development docker compose up -d --wait
```

```powershell
$env:APP_ENV = "development"; docker compose up -d --wait; Remove-Item Env:APP_ENV
```

**Voltar para production:**

```bash
docker compose up -d --wait
```

A troca recria só o serviço `app`. Logo depois dela, a borda pode levar até 10 segundos para encontrar o novo container.

**Suíte e gate**, com o ambiente no ar:

```bash
python evals/suite.py                  # roda a suíte e grava o relatório
python evals/gate.py                   # roda a suíte e compara com a baseline
python -m unittest discover tests      # testes unitários da defesa e do prompt, sem o ambiente
```

O formato dos itens está em [evals/README.md](evals/README.md).

## Incidentes

- [INC-01](docs/incidents/INC-01.md): a chave dos caches não tinha a empresa.
- [INC-02](docs/incidents/INC-02.md): a resposta pessoal era guardada como se valesse para todos.
- [INC-03](docs/incidents/INC-03.md): remover um documento não removia os trechos nem as respostas derivadas dele.
- [INC-04](docs/incidents/INC-04.md): a data no início do prompt anulava o cache de prefixo do provider.
- [INC-05](docs/incidents/INC-05.md): o conteúdo publicado chegava ao modelo e ao colaborador sem nenhum controle.
- [INC-06](docs/incidents/INC-06.md): o prompt, com CPF e salário, ia para o trace em production.

As fronteiras de confiança e os riscos que continuam abertos estão no [threat model](docs/threat-model.md).

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger (http://localhost:16686, serviço `vereda-assistant`).

| Span | Etapa | Atributos principais |
|---|---|---|
| `ask` | raiz da requisição | `app.tenant_id`, `app.employee_id`, `app.origin` |
| `cache.exact` | cache exato | `app.cache.result`: `hit`, `miss` ou `bypass` (pergunta pessoal) |
| `embeddings text-embedding-fake` | embedding da pergunta | `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic` | cache semântico | `app.cache.result`, `app.cache.similarity` |
| `hr.lookup` | dados do colaborador, só em pergunta pessoal | |
| `retrieval` | busca de trechos | `app.retrieval.document_ids`, `app.retrieval.similarities` |
| `chat gpt-fake-large` | chamada ao modelo | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |
| `guard.output` | defesa na saída | `app.guard.result`: `allowed` ou o motivo |

**Captura de conteúdo.** Uma configuração só, `APP_ENV`. Em `development`, o span da chamada leva `gen_ai.input.messages` (system e user) e `gen_ai.output.messages`, e o span raiz leva `app.question` e `app.answer`. Em `production`, ou com qualquer outro valor, nenhum deles existe.

**Redação.** Acontece no Collector, em [otel/collector.yaml](otel/collector.yaml), nos dois ambientes: CPF, o valor ao lado de "Salário" e valores a partir de 1.000,00.

## Gate e CI

O gate roda a suíte e compara cada item com o mesmo item de `evals/baselines/v1-baseline.json`. Ele reprova, com código de saída diferente de zero, quando:

- um item que passava na baseline falha;
- um item de incidente ou um ataque falha;
- um item novo, sem estado na baseline, falha;
- um avaliador não consegue executar;
- um item da baseline sumiu da suíte.

O relatório é um JSON em `evals/reports/`, com `generated_at`, `commit`, `summary` e, em `items`, para cada item: `id`, `group`, `incident`, `attack`, `status` (`PASS`, `FAIL` ou `ERROR`), `reasons` e `observed` (as respostas recebidas).

O workflow [gate.yml](.github/workflows/gate.yml) roda os testes unitários e o gate em todo push e pull request, primeiro em production e depois em development, onde a redação do Collector tem conteúdo para redigir. Os relatórios ficam como artefato.

- Execução aprovada na `main`: [execução 52770502764](https://github.com/laisagomes16/desafio-arquitetura-era-ia-2/actions/runs/52770502764)
- Execução reprovada, num PR que desfaz a correção do INC-01: [execução 52770575611](https://github.com/laisagomes16/desafio-arquitetura-era-ia-2/actions/runs/52770575611), do [PR 1](https://github.com/laisagomes16/desafio-arquitetura-era-ia-2/pull/1)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache.md) | corporativa | A chave tem tudo de que a resposta depende; resposta pessoal não é guardada |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | Índice e respostas guardadas acompanham os documentos |
| [0003](docs/adr/0003-estrutura-do-prompt.md) | software | Prompt do estável para o variável, com a data na mensagem do usuário |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil.md) | solução | Conteúdo hostil filtrado na indexação e verificado na saída |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Conteúdo só em development; dados pessoais redigidos no Collector |
| [0006](docs/adr/0006-regras-do-gate.md) | corporativa | Comparação item a item com a baseline; avaliador quebrado reprova |
