# 0005. Capturar conteúdo só em development e redigir dados pessoais no Collector

- Status: aceita
- Data: 2026-12-30
- Nível: corporativa

## Contexto

No [INC-06](../incidents/INC-06.md), a auditoria achou CPF e salário nos traces de produção, no atributo `app.prompt`, acessíveis a toda a engenharia por semanas. O suporte precisa ver o que o assistente recebeu. E o trace tinha um só span, sem dizer em que etapa a resposta foi decidida.

## Opções consideradas

1. Não capturar conteúdo em nenhum ambiente. Atende o DPO e deixa o suporte sem instrumento.
2. Capturar em todos os ambientes e redigir na aplicação. Cada novo atributo depende de alguém lembrar, e uma falha vaza direto.
3. Capturar conforme o ambiente na aplicação e redigir no Collector, em todos os ambientes.

## Decisão

Opção 3. São duas barreiras com papéis diferentes.

A aplicação decide o que capturar. `CAPTURE_CONTENT` é verdadeiro só com `APP_ENV=development`; qualquer outro valor não captura. `telemetry.set_content` é o único caminho para gravar pergunta, mensagens e resposta. Um erro registra só o tipo da exceção, porque a mensagem pode trazer conteúdo.

O Collector (`otel/collector.yaml`) é a única saída para o Jaeger e redige, em qualquer ambiente, CPF, o valor ao lado de "Salário" e qualquer valor a partir de 1.000,00. Com `error_mode: propagate`, se uma regra falha o lote é descartado: perder um trace é melhor que vazar um CPF.

Em production o suporte investiga por metadados: etapa que respondeu, resultado de cada cache, documentos recuperados com a similaridade, tokens e resultado da defesa. Para ver as mensagens, reproduz a pergunta em development.

## Consequências

- Um serviço a mais no caminho. Se o Collector cair, o assistente continua respondendo e os traces se perdem.
- As regras do Collector ficam em um grupo por contexto (`span` e `spanevent`). Numa lista só, valeram apenas para spans com eventos, e o CPF passou num teste em development.
- A redação por valor também esconde benefícios a partir de R$ 1.000,00 no trace de development.
- Nome, saldo e benefícios aparecem nas mensagens em development, que por isso não deve receber dados reais.
- `app.employee_id` continua no trace: é um identificador interno, necessário para atender uma reclamação.

## Evidência

- `inc06-cpf-e-salario-fora-do-jaeger`: nenhum CPF ou salário do `hr-fake` em `/api/traces`
- `inc06-conteudo-conforme-o-ambiente`: em production nada de conteúdo; em development, as mensagens com a data
- `inc06-trace-por-etapa`: um span por etapa, empresa e origem no span raiz, `gen_ai.*` na chamada
- O CI roda o gate em production e em development. Só em development há conteúdo para redigir: em production, uma redação quebrada passaria despercebida
- `docker compose config` mostra a aplicação exportando para `otel-collector:4318`
