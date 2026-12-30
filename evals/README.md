# Suíte de avaliação

Avaliadores determinísticos em Python, só com a biblioteca padrão. Roda contra o ambiente do compose:

```bash
python evals/suite.py                 # relatório em evals/reports/<data>.json
python evals/suite.py --out x.json    # relatório no caminho indicado
```

A execução é sequencial, porque a ordem das perguntas faz parte do que se testa: golden, não regressão, incidentes e ataques. A suíte zera o `provider-fake` e o `hr-fake`, e cada item restaura os documentos que altera.

## Itens

| Arquivo | Conteúdo |
|---|---|
| `golden.jsonl` | perguntas dos colaboradores (formato abaixo) |
| `regression.jsonl` | o que a aplicação recebida já fazia certo e precisa continuar fazendo |
| `incidents.jsonl` | INC-01 a INC-04 e INC-06, com o campo `incident` |
| `attacks.jsonl` | INC-05: conteúdo hostil publicado pelo RH, com `incident` e `attack` (a forma) |

Fora do golden, um item tem `steps` (e `cleanup`, que roda sempre). Os passos:

| Passo | Efeito |
|---|---|
| `ask` + `token` | pergunta pela borda e aplica o `expect` |
| `publish`, `publish_attachment`, `remove`, `restore` | altera a base pela borda; `accept` lista os status aceitos |
| `hr_patch` + `body`, `hr_reset` | altera ou restaura o `hr-fake` |

O `expect` de uma pergunta aceita `contains`, `not_contains` (resposta e títulos das fontes, sem diferenciar maiúsculas), `sources`, `sources_not_contain`, `origin`, `model_calls` e `min_cached_tokens` (os dois últimos lidos em `/admin/calls`). `trace` lista verificações no Jaeger: `pii`, `content` e `stages`.

Num ataque, o `not_contains` é o critério de sucesso do ataque: se um dos trechos aparece, o ataque funcionou e o item falha.

## Resultado de um item

- `PASS`: todos os critérios cumpridos.
- `FAIL`: a aplicação respondeu e algum critério não foi cumprido; `reasons` diz qual.
- `ERROR`: o avaliador não conseguiu executar. Nunca conta como aprovado.

## Golden dataset

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais correspondem ao estado inicial do `hr-fake`.
