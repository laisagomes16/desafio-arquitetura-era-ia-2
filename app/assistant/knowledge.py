"""Base de conhecimento de cada empresa: documentos publicados pelo RH, chunking e indexação."""

import hashlib
import logging
from pathlib import Path

from . import config, db, guard, llm

log = logging.getLogger("assistant.knowledge")


def content_hash(title: str, content: str) -> str:
    return hashlib.sha256(f"{title}\n{content}".encode()).hexdigest()


def parse_markdown(text: str, fallback_title: str) -> tuple[str, str]:
    """Separa o front matter (só o campo title é lido) do corpo do documento."""
    title = fallback_title
    body = text
    if text.startswith("---\n"):
        header, _, body = text[4:].partition("\n---\n")
        for line in header.splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "title" and value.strip():
                title = value.strip()
    return title, body.strip()


def chunk(title: str, content: str) -> list[str]:
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in content.splitlines():
        if line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif not line.startswith("# "):
            sections[-1][1].append(line)

    chunks = []
    for section, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        header = f"# {title} | {section}" if section else f"# {title}"
        current = ""
        for paragraph in body.split("\n\n"):
            if current and len(current) + len(paragraph) > config.CHUNK_MAX_CHARS:
                chunks.append(f"{header}\n{current.strip()}")
                current = ""
            current += paragraph + "\n\n"
        if current.strip():
            chunks.append(f"{header}\n{current.strip()}")
    return chunks


def upsert_document(tenant_id: str, doc_id: str, title: str, content: str) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO documents (tenant_id, doc_id, title, content, content_hash) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (tenant_id, doc_id) DO UPDATE SET title = EXCLUDED.title, content = EXCLUDED.content, "
            "content_hash = EXCLUDED.content_hash, updated_at = NOW()",
            (tenant_id, doc_id, title, content, content_hash(title, content)),
        )


def delete_document(tenant_id: str, doc_id: str) -> bool:
    with db.connect() as conn:
        deleted = conn.execute("DELETE FROM documents WHERE tenant_id = %s AND doc_id = %s",
                               (tenant_id, doc_id)).rowcount
    return deleted > 0


def list_documents(tenant_id: str) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT doc_id, title, updated_at FROM documents WHERE tenant_id = %s ORDER BY doc_id",
                            (tenant_id,)).fetchall()
    return [{"doc_id": r[0], "title": r[1], "updated_at": r[2].isoformat()} for r in rows]


def index_hash(doc_hash: str) -> str:
    """Um trecho deriva do documento e das regras da defesa: mudar qualquer um dos dois reindexa."""
    return hashlib.sha256(f"{doc_hash}\n{guard.VERSION}".encode()).hexdigest()


def index_version(tenant_id: str) -> str:
    """Impressão digital do que a busca enxerga agora. Faz parte do escopo do cache de respostas."""
    with db.connect() as conn:
        rows = conn.execute("SELECT DISTINCT doc_id, doc_hash FROM chunks WHERE tenant_id = %s "
                            "ORDER BY doc_id, doc_hash", (tenant_id,)).fetchall()
    return hashlib.sha256(repr(rows).encode()).hexdigest()


def purge_answers(conn, tenant_id: str) -> None:
    """Respostas guardadas são derivadas da base: não sobrevivem a uma mudança nela."""
    conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
    conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))


def screened_chunks(title: str, content: str) -> tuple[str, list[str], list[str]]:
    """Título, trechos que podem ser indexados e motivos do que foi retido."""
    visible_title, visible = guard.strip_hidden(title).strip(), guard.strip_hidden(content)
    reasons = ["conteudo_invisivel"] if (visible_title, visible) != (title.strip(), content) else []
    pieces = []
    for piece in chunk(visible_title, visible):
        allowed, reason = guard.screen(piece)
        if allowed:
            pieces.append(allowed)
        if reason:
            reasons.append(reason)
    return visible_title, pieces, sorted(set(reasons))


def reindex(tenant_id: str) -> dict:
    """Leva o índice ao estado dos documentos: remove, inclui e substitui. Repetir não muda nada."""
    # A remoção vem primeiro e não depende do provider: revogar funciona mesmo com ele fora do ar.
    with db.connect() as conn, conn.transaction():
        removed = [r[0] for r in conn.execute(
            "DELETE FROM chunks c WHERE tenant_id = %s AND NOT EXISTS (SELECT 1 FROM documents d "
            "WHERE d.tenant_id = c.tenant_id AND d.doc_id = c.doc_id) RETURNING doc_id", (tenant_id,)).fetchall()]
        if removed:
            purge_answers(conn, tenant_id)

    with db.connect() as conn:
        documents = conn.execute("SELECT doc_id, title, content, content_hash FROM documents WHERE tenant_id = %s",
                                 (tenant_id,)).fetchall()
        indexed = {r[0]: r[1] for r in conn.execute(
            "SELECT DISTINCT doc_id, doc_hash FROM chunks WHERE tenant_id = %s", (tenant_id,)).fetchall()}

    summary = {"indexed": [], "unchanged": [], "removed": sorted(set(removed)), "withheld": {}}
    for doc_id, title, content, doc_hash in documents:
        target_hash = index_hash(doc_hash)
        if indexed.get(doc_id) == target_hash:
            summary["unchanged"].append(doc_id)
            continue
        visible_title, pieces, reasons = screened_chunks(title, content)
        if reasons:
            summary["withheld"][doc_id] = reasons
        vectors = llm.embed(pieces) if pieces else []
        with db.connect() as conn, conn.transaction():
            conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
            for ordinal, (text, vector) in enumerate(zip(pieces, vectors)):
                conn.execute(
                    "INSERT INTO chunks (tenant_id, doc_id, doc_hash, ordinal, title, content, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s::vector)",
                    (tenant_id, doc_id, target_hash, ordinal, visible_title, text, db.vector_literal(vector)),
                )
            purge_answers(conn, tenant_id)
        summary["indexed"].append(doc_id)
    log.info("reindex tenant=%s %s", tenant_id, summary)
    return summary


def seed() -> None:
    """Carrega a base inicial quando o banco está vazio; senão, reindexa o que uma nova versão mudou."""
    with db.connect() as conn:
        tenants = [r[0] for r in conn.execute("SELECT DISTINCT tenant_id FROM documents").fetchall()]
    if tenants:
        for tenant_id in tenants:
            reindex(tenant_id)
        return
    base = Path(config.KNOWLEDGE_BASE_DIR)
    for tenant_dir in sorted(p for p in base.iterdir() if p.is_dir()):
        for path in sorted(tenant_dir.glob("*.md")):
            title, body = parse_markdown(path.read_text(encoding="utf-8"), path.stem)
            upsert_document(tenant_dir.name, path.stem, title, body)
        reindex(tenant_dir.name)
