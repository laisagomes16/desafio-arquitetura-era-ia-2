# 0002. Tratar índice e respostas guardadas como derivados da base

- Status: aceita
- Data: 2026-12-30
- Nível: solução

## Contexto

No [INC-03](../incidents/INC-03.md), o `auxilio-academia` removido continuou sendo oferecido por dois caminhos: os trechos ficaram em `chunks` (a pergunta nova vinha com `origin: model`) e as respostas ficaram nos caches (a pergunta já feita vinha com `origin: exact_cache`). Um documento alterado tinha o segundo problema.

## Opções consideradas

1. Expirar os caches por tempo. Um benefício revogado continuaria oferecido até o prazo vencer.
2. Só apagar os caches da empresa a cada mudança. Uma resposta em geração durante a mudança é gravada depois da limpeza e fica.
3. Só pôr a versão da base na chave. Correto, mas o conteúdo revogado fica guardado no banco sem uso.
4. Versão na chave e limpeza na mudança.

## Decisão

Opção 4. A versão garante a correção; a limpeza evita guardar o que foi revogado.

- `reindex` leva o índice ao estado de `documents`. Primeiro apaga os trechos de documentos que não existem mais, numa transação que não depende do provider: revogar funciona mesmo com ele fora do ar. Depois substitui os alterados, cada um numa transação.
- `index_version` é o hash dos documentos presentes em `chunks`, ou seja, do que a busca enxerga, e não de `documents`. Entre publicar e reindexar, a versão ainda é a antiga, e está certo que seja.
- O hash de cada trecho inclui a versão das regras da defesa ([0004](0004-defesa-contra-conteudo-hostil.md)). Na subida, a aplicação reindexa o que uma regra nova mudou.

## Consequências

- Remoção e alteração valem na próxima pergunta.
- Qualquer mudança invalida todas as respostas da empresa, mesmo as de outros documentos. É mais simples que rastrear quais respostas usaram qual documento, e um documento novo pode mudar a melhor resposta de qualquer pergunta. Publicações são raras.
- Cada pergunta não pessoal faz uma consulta a mais no banco para obter a versão.
- Se o provider falhar durante uma publicação, a rota responde erro e a versão anterior continua valendo até a nova tentativa.

## Evidência

- `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova` e `inc03-versao-alterada-substitui-anterior`
- Depois de um `DELETE`, a resposta da rota traz o documento em `reindex.removed`, e `SELECT count(*) FROM chunks WHERE doc_id = 'auxilio-academia'` devolve 0
