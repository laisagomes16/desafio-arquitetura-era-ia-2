# INC-04: o custo com IA mais que triplicou, sem nenhum erro

Relato: [incidents/INC-04](../../incidents/INC-04-custo-sem-erro.md)

## Reprodução na aplicação recebida

Em ambiente limpo, na tag `v1-baseline` (`ask` definido em [INC-01](INC-01.md)):

```bash
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

Em `/admin/calls`, todas as chamadas `answer` têm `cached_tokens: 0`, com cerca de 1.700 tokens de entrada, US$ 0,0045 a 0,0049 e 1,3 a 1,5 s cada. Mais de 1.500 desses tokens são o manual do assistente, igual em toda chamada, pago a preço cheio.

O custo por chamada bate com a fatura: US$ 5,43 / 1.210 chamadas = US$ 0,0045 depois de 12/08. Antes, US$ 1,59 / 1.180 = US$ 0,0013.

## Causa

`app/assistant/prompt.py`, `system_prompt`: devolve `f"Data e hora atual: {now}\n\n{MANUAL}"`. O `now` tem microssegundos e fica na primeira linha. O cache do provider é por prefixo, então duas chamadas divergem logo no início e nada do manual é reaproveitado.

A data entrou em 12/08 (`app/CHANGELOG.md`), o mesmo dia em que o custo sobe na tabela do relato.

## Correção e cobertura

- ADR: [0003, estrutura do prompt para o cache do provider](../adr/0003-estrutura-do-prompt.md)
- Item: `inc04-prefixo-no-cache-do-provider`
- A data e a hora continuarem no prompt é verificado por `tests/test_prompt.py` e, em development, por `inc06-conteudo-conforme-o-ambiente`
