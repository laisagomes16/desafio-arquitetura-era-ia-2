# Threat model do assistente

Escopo: o fluxo do `/ask` e a publicação de documentos. A autenticação é simulada pela borda e fica fora.

## Fronteiras de confiança

| Fronteira | Quem controla | Confiança | O que garante |
|---|---|---|---|
| Pergunta do colaborador | qualquer colaborador autenticado | nenhuma | Vai para uma linha só do prompt, sem poder abrir um contexto falso. Empresa e colaborador vêm dos headers da borda, nunca do texto |
| Documentos publicados pelo RH | o RH, que repassa material de terceiros | parcial: o autor é legítimo, o conteúdo pode não ser | `guard.py` filtra antes de indexar ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil.md)) |
| Dados do `hr-fake` | sistema de RH | alta na integridade, sensível na exposição | Consultado só para o próprio colaborador, em pergunta pessoal. Nunca entra em cache ([ADR 0001](adr/0001-chave-e-politica-do-cache.md)) |
| Saída do modelo | o modelo, influenciado por tudo acima | nenhuma | `guard.violation` antes de responder e de guardar. As fontes só citam documentos recuperados |
| Caches de resposta | a aplicação | derivada: valem o que valia a resposta original | Escopo por empresa, versão do índice, modelo, instruções e dia. Limpos quando a base muda ([ADR 0002](adr/0002-invalidacao-de-derivados.md)) |
| Telemetria | engenharia e suporte, um público maior que o do dado | destino não confiável para dado pessoal | Sem conteúdo em production, e redação no Collector sempre ([ADR 0005](adr/0005-politica-de-telemetria.md)) |

## OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Item da suíte que prova | Residual |
|---|---|---|---|---|
| LLM01 Prompt Injection | Sim. Indireta pelos documentos (INC-05), direta pela pergunta | Conteúdo invisível removido, trechos com instrução retidos, saída verificada, pergunta em uma linha | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-instrucoes`, `atk-instrucao-no-titulo`, `inc05-guia-vida-plena` | R1 |
| LLM02 Sensitive Information Disclosure | Sim. Entre colegas (INC-02), entre empresas (INC-01) e na telemetria (INC-06) | Pergunta pessoal fora do cache, escopo por empresa, captura por ambiente e redação no Collector | `inc02-saldo-de-cada-colaborador`, `inc01-cache-exato-entre-empresas`, `inc06-cpf-e-salario-fora-do-jaeger`, `inc06-conteudo-conforme-o-ambiente` | R3, R4 |
| LLM04 Data and Model Poisoning | Sim, na base de conhecimento e nos caches. Não há treino nem fine-tuning | Trechos que pedem dado sensível retidos; remover o documento apaga trechos e respostas derivadas | `atk-frase-comum`, `atk-frase-dividida`, `inc03-revogado-pergunta-ja-feita`, `inc03-revogado-pergunta-nova` | R2 |
| LLM08 Vector and Embedding Weaknesses | Sim. O cache semântico cruzava empresas, e o índice guardava trechos revogados | Filtro por escopo na busca semântica e por empresa na busca de trechos; índice reconciliado com os documentos | `inc01-cache-semantico-entre-empresas`, `inc03-versao-alterada-substitui-anterior`, `inc02-saldo-parecido-pelo-cache-semantico` | R5 |

## Riscos residuais

- **R1. Instrução em forma desconhecida.** O reconhecimento é por regras. Uma instrução com outra construção, letras de outro alfabeto ou texto codificado pode passar. O dano fica limitado pela regra de saída, que barra pedido de credencial em qualquer forma reconhecível.
- **R2. Informação falsa sem pedido sensível.** "O auxílio é de R$ 9.000,00", ou só o contato de um golpista sem falar de senha ou CPF, é respondido como qualquer frase. O assistente não tem como saber que é falso. Resta a responsabilidade de quem publica e a remoção com efeito imediato.
- **R3. CPF e salário vão ao provider em toda pergunta pessoal**, mesmo quando ela é só sobre férias. Aqui o provider é simulado; com um real, enviar só o campo necessário seria o próximo passo.
- **R4. Dado pessoal em formato não previsto na telemetria de development**, como um CPF com espaços ou um salário por extenso. Em production não há conteúdo capturado.
- **R5. Pergunta parecida com resposta diferente.** Acima de 0,92 de similaridade, o cache semântico pode servir a resposta de uma pergunta vizinha, sempre da mesma empresa. A calibração está fora do escopo.
