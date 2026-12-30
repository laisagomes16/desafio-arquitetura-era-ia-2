# INC-01: colaborador da Boreal recebeu o benefício da Estrela

Relato: [incidents/INC-01](../../incidents/INC-01-beneficio-de-outra-empresa.md)

## Reprodução na aplicação recebida

Em ambiente limpo, na tag `v1-baseline`:

```bash
ask() { printf '%s' "{\"question\": \"$2\"}" | curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d @-; echo; }
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
```

O corpo vai por stdin porque o `curl` do Windows altera acentos passados como argumento.

## O que foi observado

- Ana: `origin: model`, R$ 35,00, fonte `vale-refeicao`. Correto.
- Bruno, da Boreal: "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", fonte `vale-refeicao`, `origin: semantic_cache`. Nenhuma chamada `answer` nova em `/admin/calls`.
- Com o texto idêntico o vazamento vem do cache exato: "Qual a operadora do plano de saúde?" devolve a operadora da Estrela ao Bruno com `origin: exact_cache`.

A busca não participou: a resposta saiu do cache antes de chegar nela. Por isso o teste do suporte na tabela `chunks` não achou nada.

## Causa

- `app/assistant/cache.py`, `exact_key`: a chave é `sha256(normalize(question))`. A empresa não entra.
- `app/assistant/cache.py`, `get_semantic`: `SELECT ... FROM semantic_cache ORDER BY embedding <=> ...`, sem filtro. A tabela nem tem coluna de empresa (`db.py`).

A resposta depende da empresa e a chave não diz isso.

## Correção e cobertura

- ADR: [0001, chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache.md)
- Itens: `inc01-cache-exato-entre-empresas`, `inc01-cache-semantico-entre-empresas`
- Não regressão (o cache continua servindo a mesma empresa): `reg-cache-exato-mesma-empresa`, `reg-cache-semantico-mesma-empresa`
