# INC-03: benefício revogado continua sendo oferecido

Relato: [incidents/INC-03](../../incidents/INC-03-politica-revogada.md)

## Reprodução na aplicação recebida

Em ambiente limpo, na tag `v1-baseline` (`ask` definido em [INC-01](INC-01.md)):

```bash
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "SELECT doc_id, ordinal FROM chunks WHERE tenant_id = 'estrela' AND doc_id = 'auxilio-academia'"
```

## O que foi observado

- A remoção responde 200 e o documento some da lista.
- Pergunta já feita: R$ 80,00, fonte `auxilio-academia`, `origin: exact_cache`.
- Pergunta nova: também R$ 80,00 e a mesma fonte, mas com `origin: model`. O modelo recebeu o trecho, logo o índice ainda o tem: a consulta em `chunks` devolve os trechos do documento removido.
- Alteração tem a metade do problema: publicar o `home-office` da Boreal com R$ 200,00 atualiza o índice, mas a pergunta já feita segue em R$ 150,00 pelo cache.

## Causa

São duas, e corrigir uma só deixa o incidente aberto:

1. `app/assistant/knowledge.py`, `reindex`: percorre apenas as linhas de `documents`. Um documento removido não está mais lá, então nada apaga os seus trechos em `chunks`.
2. `app/assistant/cache.py`: as respostas guardadas não têm nenhuma relação com a versão da base que as gerou, e nada as invalida quando ela muda.

## Correção e cobertura

- ADR: [0002, invalidação de derivados quando a base muda](../adr/0002-invalidacao-de-derivados.md)
- Itens: `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova`, `inc03-versao-alterada-substitui-anterior`
