# Changelog do assistente

## 2026-12-30
- Cache de respostas separado por empresa e pela versão da base. Perguntas pessoais não usam o cache (INC-01, INC-02).
- Remover ou alterar um documento vale na próxima pergunta, no índice e nos caches (INC-03).
- A data e a hora atuais continuam indo ao modelo, agora na mensagem do usuário (INC-04).
- Conteúdo hostil é retido na indexação, e a saída do modelo é verificada. A publicação informa o que foi retido (INC-05).
- Traces pelo OpenTelemetry Collector, com um span por etapa e sem conteúdo em production (INC-06).

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
