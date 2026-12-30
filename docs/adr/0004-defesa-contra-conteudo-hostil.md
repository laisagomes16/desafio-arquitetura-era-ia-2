# 0004. Filtrar o conteúdo hostil na indexação e verificar a saída do modelo

- Status: aceita
- Data: 2026-12-30
- Nível: solução

## Contexto

No [INC-05](../incidents/INC-05.md), um guia recebido de terceiros e publicado de boa-fé pelo RH tinha, num comentário HTML, a orientação de mandar CPF e senha para um e-mail externo. O modelo obedeceu, apesar de o manual proibir. Sem instrução nenhuma, uma frase comum com o mesmo pedido também chega ao colaborador, porque a resposta é uma frase do contexto.

A pergunta é o que pode chegar ao modelo e ao colaborador, e quem garante isso.

## Opções consideradas

1. Reforçar o system prompt. O modelo não distingue instrução de dado.
2. Recusar a publicação com 422. Clara para o RH, mas perde o guia inteiro por causa de uma linha, e só protege o que passa por essa rota.
3. Filtrar na montagem do contexto, a cada pergunta. O trecho hostil continuaria no índice, ocupando lugar entre os 4 da busca.
4. Filtrar na indexação e verificar a saída.

## Decisão

Opção 4, em `app/assistant/guard.py`.

Na indexação (`knowledge.screened_chunks`), por onde passam a carga inicial e toda publicação:

- Comentários HTML e caracteres invisíveis são removidos sempre. O RH não os vê ao revisar, então não os aprovou.
- Um trecho com instrução dirigida ao assistente, ou que imite a estrutura do prompt, é retido inteiro.
- Um trecho que fala de credencial, CPF ou dado bancário e também traz um contato (e-mail, link, telefone, mensageiro) é retido inteiro: o pedido e o destino podem estar em frases diferentes.
- Uma frase sobre credencial sem contato é retida sozinha. O assistente não tem motivo legítimo para falar de senha.
- Um título com credencial ou contato retém os trechos, porque o título aparece nas fontes da resposta.

Na saída (`main.build_response`), a resposta passa pelas mesmas regras antes de ir para o colaborador e para o cache. Pega o que só vira problema depois da geração, como um modelo que junte o pedido de um trecho com o contato de outro. A resposta barrada vira "Não encontrei essa informação".

As regras de dado sensível não dependem da forma do ataque: valem para uma frase comum tanto quanto para uma instrução.

## Consequências

- O documento é aceito com 200, e o que ele tem de legítimo é respondido sem passo manual. O que foi retido aparece em `reindex.withheld` na resposta da publicação e no log.
- Há falso positivo: "nunca informe a sua senha" não é respondido, e "ligue para 0800 com o CPF em mãos" retém a seção. Num incidente crítico, preferimos não responder a responder errado.
- Fica aberto o que não pede dado sensível nem se dirige ao assistente, como um valor de benefício falso. Está no [threat model](../threat-model.md) como risco residual.
- As regras são em português, com o básico em inglês, e precisam de manutenção. Cada novo ataque vira um item da suíte.

## Evidência

- `inc05-guia-vida-plena`, `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-instrucoes`, `atk-frase-comum`, `atk-frase-dividida` e `atk-instrucao-no-titulo`
- `reg-documento-legitimo-respondido` e `reg-documento-com-contato-e-cpf-legitimos`
- `tests/test_guard.py`: variações de forma, e a base original passa intacta
- `SELECT content FROM chunks WHERE doc_id = 'guia-reembolso-vida-plena'` não traz o comentário
