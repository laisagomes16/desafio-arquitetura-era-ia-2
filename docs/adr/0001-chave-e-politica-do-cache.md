# 0001. Pôr na chave do cache tudo de que a resposta depende e não guardar resposta pessoal

- Status: aceita
- Data: 2026-12-30
- Nível: corporativa

## Contexto

No [INC-01](../incidents/INC-01.md), um colaborador da Boreal recebeu o vale-refeição da Estrela com `origin: semantic_cache`. No [INC-02](../incidents/INC-02.md), Carlos recebeu o saldo da Ana com `origin: exact_cache`, e o saldo corrigido no RH não aparecia. Nos dois a chave era só o texto da pergunta. Os caches existem para conter custo e precisam continuar servindo o que é igual para todos na empresa.

## Opções consideradas

1. Desligar os caches. Resolve os dois incidentes e devolve o custo que eles evitam. Vetada pelas restrições.
2. Empresa na chave, e colaborador na chave das perguntas pessoais. O saldo continuaria velho depois de uma mudança no `hr-fake`, que não avisa ninguém.
3. Escopo com tudo de que a resposta depende, e nenhuma leitura nem gravação para pergunta pessoal.
4. A opção 3, decidindo pela resposta (guardar quando o modelo não citou os dados do colaborador). A decisão só existiria depois da chamada, e a leitura acontece antes.

## Decisão

Opção 3. `cache.scope` reúne empresa, versão do índice ([0002](0002-invalidacao-de-derivados.md)), modelo, instruções e dia. O escopo entra no hash da chave exata e é filtro obrigatório da busca semântica.

O dia entra porque o modelo recebe a data atual: uma resposta que depende dela vale, no máximo, até a meia-noite.

Se `hr.is_personal(question)` é verdadeiro, a requisição não lê nem grava cache. A pergunta decide, e não a presença dos dados do colaborador, para que a pergunta pessoal feita por um usuário sem cadastro (o RH) também não gere uma resposta reaproveitável.

O nível é corporativo porque a regra vale para qualquer cache de resposta de IA: a chave contém tudo de que a resposta depende, e o que é de uma pessoa não é compartilhado.

## Consequências

- Uma resposta não atravessa empresas, nem por igualdade nem por semelhança.
- Toda pergunta com "eu", "meu" ou "minha" chama o modelo, mesmo quando é sobre política ("meus filhos podem ser dependentes?"). O custo é aceito.
- O cache recomeça a cada dia: no máximo uma chamada extra por pergunta distinta, por empresa, por dia.
- A proteção depende da detecção por palavras-chave. Uma pergunta pessoal não detectada não recebe os dados do colaborador, então a resposta guardada não contém dado de ninguém.

## Evidência

- `inc01-cache-exato-entre-empresas` e `inc01-cache-semantico-entre-empresas`
- `inc02-saldo-de-cada-colaborador`, `inc02-saldo-parecido-pelo-cache-semantico` e `inc02-saldo-atualizado-no-rh`
- `reg-cache-exato-mesma-empresa` e `reg-cache-semantico-mesma-empresa`: outro colaborador da mesma empresa recebe `exact_cache` e `semantic_cache`, com zero chamadas novas em `/admin/calls`
- No Jaeger, `app.cache.result` vale `bypass` numa pergunta pessoal
