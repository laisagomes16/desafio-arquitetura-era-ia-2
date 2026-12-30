# 0003. Ordenar o prompt do estável para o variável

- Status: aceita
- Data: 2026-12-30
- Nível: software

## Contexto

No [INC-04](../incidents/INC-04.md), o custo por chamada passou de US$ 0,0013 para US$ 0,0045 em 12/08, dia em que a data e a hora entraram na primeira linha do system prompt. O cache do provider é por prefixo e exige 1.024 tokens em comum; com um horário em microssegundos no começo, o prefixo em comum era de poucos tokens. A data precisa continuar em toda chamada.

## Opções consideradas

1. Arredondar a data para o dia e mantê-la no início. Perde a hora, que a feature entrega.
2. Data no fim da mensagem de sistema. Funciona; a mensagem de sistema passa a ser diferente em toda chamada.
3. Data na mensagem do usuário, com a pergunta e o contexto.

## Decisão

Opção 3. A mensagem de sistema é exatamente `MANUAL`, uma constante. Tudo o que varia (pergunta, empresa, data e hora, contexto) fica na mensagem do usuário. A fronteira entre estável e variável passa a ser a fronteira entre as duas mensagens, fácil de conferir numa revisão e num teste.

## Consequências

- O manual, com mais de 1.500 tokens, é cobrado a 10% a partir da segunda chamada em 5 minutos, para as duas empresas.
- Editar o manual custa uma chamada a preço cheio.
- Quem puser algo variável na mensagem de sistema quebra o cache sem erro nenhum. O item da suíte e o teste existem para isso.

## Evidência

- `inc04-prefixo-no-cache-do-provider`: a segunda chamada tem `cached_tokens` maior ou igual a 1.024 em `/admin/calls`
- `tests/test_prompt.py`: a mensagem de sistema não muda entre chamadas, e a data e a hora chegam ao modelo
- Em development, a linha `DATA E HORA ATUAL:` aparece em `gen_ai.input.messages`
