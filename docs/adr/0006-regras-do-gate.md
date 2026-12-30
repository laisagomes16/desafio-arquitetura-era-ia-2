# 0006. Comparar item a item com a baseline e reprovar erro de avaliador

- Status: aceita
- Data: 2026-12-30
- Nível: corporativa

## Contexto

Os seis incidentes responderam 200. Uma média não os teria mostrado: na aplicação recebida os 11 itens do golden passam, com todos os incidentes abertos. O gate precisa dizer qual item piorou e não pode aprovar por engano quando ele mesmo quebra.

## Opções consideradas

1. Nota mínima na média da suíte. Um item crítico pode quebrar enquanto a média sobe.
2. Exigir que todos os itens passem, sem baseline. Não distingue regressão de falha conhecida e não mostra a evolução.
3. Comparação pareada com uma baseline fixa.

## Decisão

Opção 3, em `evals/gate.py`. Reprova quando:

- um item que passava na baseline falha agora;
- um item de incidente ou ataque falha, qualquer que fosse o estado dele na baseline;
- um item que não existia na baseline falha;
- um avaliador não consegue executar (`ERROR`);
- um item da baseline sumiu da suíte, para que apagar um teste não seja um jeito de passar.

Um item sem incidente que já falhava na baseline e continua falhando é listado e não reprova. Hoje não há nenhum.

A baseline é a da tag `v1-baseline` e não é regenerada na `main`. Os avaliadores são código e a execução é sequencial, porque o estado dos caches faz parte do teste.

## Consequências

- A saída aponta o item, o motivo e o estado anterior.
- Relaxar um critério exige editar um item versionado, visível no PR.
- O gate sobe o ambiente inteiro e leva alguns minutos no CI.

## Evidência

- Na `main`, `python evals/gate.py` termina com `gate: APROVADO` e código 0
- Com o `app/` da `v1-baseline`, reprova e lista os itens de incidente, como `inc01-cache-semantico-entre-empresas`
- Com `docker compose stop app`, reprova com `erro de avaliador`
- Os links das execuções no GitHub Actions estão no [README](../../README.md#gate-e-ci)
