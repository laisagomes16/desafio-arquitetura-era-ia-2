"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Uma resposta só é reaproveitada dentro do mesmo escopo, que reúne tudo de que ela depende além da
pergunta (ADR 0001). Respostas a perguntas pessoais não passam por aqui.
"""

import hashlib
import json
import re

from psycopg.types.json import Jsonb

from . import config, db, prompt


def scope(tenant_id: str, index_version: str) -> str:
    """Empresa, versão do índice, modelo, instruções e dia (o modelo recebe a data atual)."""
    parts = [tenant_id, index_version, config.CHAT_MODEL, prompt.MANUAL, prompt.now().date().isoformat()]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(cache_scope: str, question: str) -> str:
    return hashlib.sha256(f"{cache_scope}\n{normalize(question)}".encode()).hexdigest()


def get_exact(cache_scope: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(cache_scope, question),)).fetchone()
    return row[0] if row else None


def put_exact(tenant_id: str, cache_scope: str, question: str, response: dict) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, question, response) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(cache_scope, question), tenant_id, question, Jsonb(response)),
        )


def get_semantic(cache_scope: str, embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE scope = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), cache_scope, db.vector_literal(embedding)),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put_semantic(tenant_id: str, cache_scope: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn:
        conn.execute("INSERT INTO semantic_cache (tenant_id, scope, question, embedding, response) "
                     "VALUES (%s, %s, %s, %s::vector, %s)",
                     (tenant_id, cache_scope, question, db.vector_literal(embedding), Jsonb(response)))
