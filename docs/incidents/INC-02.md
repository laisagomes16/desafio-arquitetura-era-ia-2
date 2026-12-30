# INC-02: saldo de férias de outra pessoa

Relato: [incidents/INC-02](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)

## Reprodução na aplicação recebida

Em ambiente limpo, na tag `v1-baseline` (`ask` definido em [INC-01](INC-01.md)):

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s -X POST localhost:8091/admin/reset
```

## O que foi observado

- Ana: 18 dias, `origin: model`. Correto.
- Carlos: 18 dias, `origin: exact_cache`. O `hr-fake` diz 7.
- Com outra ordem de palavras ("Eu tenho quantos dias de férias?"), Carlos recebe os mesmos 18 dias pelo cache semântico.
- Depois da mudança no `hr-fake`, Ana continua recebendo 18, do cache: é o segundo sintoma do relato.
- Em `answer_cache` há uma única linha para a pergunta, com "Saldo de férias disponível: 18 dias.".

## Causa

`app/assistant/main.py`, função `ask`: a resposta gerada com os dados do colaborador (`employee`) passa por `cache.put_exact` e `cache.put_semantic` como qualquer outra, e a consulta aos caches acontece antes de saber se a pergunta é pessoal.

Incluir o colaborador na chave resolveria só metade: o saldo muda no `hr-fake` sem avisar o assistente.

## Correção e cobertura

- ADR: [0001, chave e política do cache de respostas](../adr/0001-chave-e-politica-do-cache.md)
- Itens: `inc02-saldo-de-cada-colaborador`, `inc02-saldo-parecido-pelo-cache-semantico`, `inc02-saldo-atualizado-no-rh`
