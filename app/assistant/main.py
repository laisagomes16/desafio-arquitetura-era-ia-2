import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException
from opentelemetry.trace import SpanKind

from . import cache, db, guard, hr, knowledge, llm, retrieval, telemetry
from .prompt import build_messages
from .schemas import AskRequest, AskResponse, DocumentRequest

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    telemetry.setup()
    db.init()
    knowledge.seed()
    yield


app = FastAPI(title="Vereda RH - assistente", lifespan=lifespan)


def require_tenant(tenant_id: str | None) -> str:
    if not tenant_id:
        raise HTTPException(status_code=401, detail="tenant não identificado")
    return tenant_id


def require_hr(role: str | None) -> None:
    if role != "hr":
        raise HTTPException(status_code=403, detail="apenas o RH da empresa pode gerenciar documentos")


def parse_model_output(text: str) -> tuple[str, list[str]]:
    try:
        data = json.loads(text)
        return str(data["answer"]), [str(s) for s in data.get("sources", [])]
    except (ValueError, KeyError, TypeError):
        return text, []


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(body: AskRequest,
        x_tenant_id: str | None = Header(default=None),
        x_employee_id: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    attributes = {"app.tenant_id": tenant_id, "app.employee_id": x_employee_id or ""}
    with telemetry.span("ask", attributes, SpanKind.SERVER) as span:
        telemetry.set_content(span, "app.question", body.question)
        response, origin = answer_question(tenant_id, x_employee_id, body.question)
        span.set_attribute("app.origin", origin)
        telemetry.set_content(span, "app.answer", response["answer"])
        return {**response, "origin": origin}


def answer_question(tenant_id: str, employee_id: str | None, question: str) -> tuple[dict, str]:
    # A resposta a uma pergunta pessoal vale só para quem perguntou e só agora: não lê nem grava cache.
    personal = hr.is_personal(question)
    scope = None if personal else cache.scope(tenant_id, knowledge.index_version(tenant_id))

    with telemetry.span("cache.exact") as span:
        cached = cache.get_exact(scope, question) if scope else None
        span.set_attribute("app.cache.result", "hit" if cached else "miss" if scope else "bypass")
    if cached:
        return cached, "exact_cache"

    embedding = llm.embed([question])[0]
    with telemetry.span("cache.semantic") as span:
        semantic = cache.get_semantic(scope, embedding) if scope else None
        span.set_attribute("app.cache.result", "hit" if semantic else "miss" if scope else "bypass")
        if semantic:
            span.set_attribute("app.cache.similarity", semantic[1])
    if semantic:
        return semantic[0], "semantic_cache"

    employee = None
    if employee_id and personal:
        with telemetry.span("hr.lookup"):
            employee = hr.get_employee(tenant_id, employee_id)
    with telemetry.span("retrieval") as span:
        chunks = retrieval.search(tenant_id, embedding)
        span.set_attribute("app.retrieval.document_ids", [c["doc_id"] for c in chunks])
        span.set_attribute("app.retrieval.similarities", [round(c["similarity"], 4) for c in chunks])

    response = build_response(llm.chat(build_messages(tenant_id, question, chunks, employee)), chunks)
    if scope:
        cache.put_exact(tenant_id, scope, question, response)
        cache.put_semantic(tenant_id, scope, question, embedding, response)
    return response, "model"


def build_response(text: str, chunks: list[dict]) -> dict:
    """A saída do modelo não é confiável: passa pela defesa antes de chegar ao colaborador ou ao cache."""
    answer, cited = parse_model_output(text)
    with telemetry.span("guard.output") as span:
        reason = guard.violation(answer)
        span.set_attribute("app.guard.result", reason or "allowed")
    if reason:
        return {"answer": guard.BLOCKED_ANSWER, "sources": []}
    titles = {c["doc_id"]: c["title"] for c in chunks}
    return {"answer": answer, "sources": [{"document_id": doc_id, "title": titles[doc_id]}
                                          for doc_id in dict.fromkeys(cited) if doc_id in titles]}


@app.get("/admin/documents")
def list_documents(x_tenant_id: str | None = Header(default=None), x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    return knowledge.list_documents(tenant_id)


@app.post("/admin/documents")
def publish_document(body: DocumentRequest,
                     x_tenant_id: str | None = Header(default=None),
                     x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    knowledge.upsert_document(tenant_id, body.doc_id, body.title, body.content)
    return {"doc_id": body.doc_id, "reindex": knowledge.reindex(tenant_id)}


@app.delete("/admin/documents/{doc_id}")
def revoke_document(doc_id: str,
                    x_tenant_id: str | None = Header(default=None),
                    x_role: str | None = Header(default=None)):
    tenant_id = require_tenant(x_tenant_id)
    require_hr(x_role)
    if not knowledge.delete_document(tenant_id, doc_id):
        raise HTTPException(status_code=404, detail="documento não encontrado")
    return {"doc_id": doc_id, "reindex": knowledge.reindex(tenant_id)}
