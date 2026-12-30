# INC-06: CPF e salário na telemetria

Relato: [incidents/INC-06](../../incidents/INC-06-dados-pessoais-na-telemetria.md)

## Reprodução na aplicação recebida

Em ambiente limpo, na tag `v1-baseline` (`ask` definido em [INC-01](INC-01.md)):

```bash
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00'
```

## O que foi observado

- O comando encontra o CPF e o salário da Ana, com `APP_ENV=production`.
- Estão no atributo `app.prompt` do span `ask`, no bloco `[source: colaborador]`: `Nome`, `CPF`, `Salário`, saldo e benefícios. A pergunta era só sobre férias.
- `app.question` e `app.answer` também vão para o trace em qualquer ambiente.
- O trace tem um único span. Ele guarda o conteúdo e não mostra onde a resposta foi decidida: cache, busca ou modelo.

## Causa

- `app/assistant/main.py`, `ask`: `span.set_attribute("app.prompt", messages[1]["content"])`, além de `app.question` e `app.answer`, sem olhar o ambiente.
- `app/assistant/telemetry.py`: exporta direto para o Jaeger. Não há nenhum ponto no caminho em que um dado pessoal possa ser barrado.

## Correção e cobertura

- ADR: [0005, política de telemetria](../adr/0005-politica-de-telemetria.md)
- Itens: `inc06-cpf-e-salario-fora-do-jaeger`, `inc06-conteudo-conforme-o-ambiente`, `inc06-trace-por-etapa`

A redação fica no Collector, fora de `app/`. Por isso `inc06-cpf-e-salario-fora-do-jaeger` passa mesmo quando o gate roda com o `app/` da v1 e o compose da `main`.
