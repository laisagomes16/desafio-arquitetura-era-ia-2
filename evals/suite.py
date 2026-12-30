"""Suíte de avaliação do assistente: avaliadores determinísticos, só com a biblioteca padrão.

Uso: python evals/suite.py [--out caminho.json]

Roda contra o ambiente do compose. Perguntas e publicações passam pela borda; as verificações
também leem os instrumentos de prova (provider-fake, hr-fake e a API do Jaeger).
O formato dos itens está em evals/README.md.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
EDGE = os.environ.get("EDGE_URL", "http://localhost:8000")
PROVIDER = os.environ.get("PROVIDER_URL", "http://localhost:8090")
HR = os.environ.get("HR_URL", "http://localhost:8091")
JAEGER = os.environ.get("JAEGER_URL", "http://localhost:16686")
SERVICE = "vereda-assistant"

PASS, FAIL, ERROR = "PASS", "FAIL", "ERROR"
CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
EMPLOYEES = [("estrela", "E001"), ("estrela", "E002"), ("boreal", "B001"), ("boreal", "B002")]
HR_TOKENS = {"estrela": "tok-rh-estrela", "boreal": "tok-rh-boreal"}


class EvaluatorError(Exception):
    """O avaliador não conseguiu executar. Nunca conta como aprovado."""


# --- acesso aos serviços ---------------------------------------------------------------------

def http(method: str, url: str, body: dict | None = None, token: str | None = None) -> tuple[int, object]:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        return exc.code, " ".join(exc.read().decode(errors="replace").split())[:200]
    except (OSError, ValueError) as exc:
        raise EvaluatorError(f"{method} {url}: {exc}") from exc


def call(method: str, url: str, body: dict | None = None, token: str | None = None,
         accept: tuple[int, ...] = (200,)) -> object:
    status, payload = http(method, url, body, token)
    if status not in accept:
        raise EvaluatorError(f"{method} {url} respondeu {status}: {payload}")
    return payload


def answer_calls() -> list[dict]:
    """Chamadas de resposta registradas pelo provider, da mais recente para a mais antiga."""
    return [c for c in call("GET", f"{PROVIDER}/admin/calls?last=5000") if c["task"] == "answer"]


def seed_document(path: str) -> dict:
    """Um documento original de app/knowledge_base, no formato de publicação."""
    text = (ROOT / "app" / "knowledge_base" / f"{path}.md").read_text(encoding="utf-8")
    return parse_document(text, path.split("/")[1])


def parse_document(text: str, doc_id: str) -> dict:
    header, _, content = text[4:].partition("\n---\n")
    return {"doc_id": doc_id, "title": header.partition("title:")[2].strip(), "content": content.strip()}


# --- traces ----------------------------------------------------------------------------------

def traces() -> list[dict]:
    return call("GET", f"{JAEGER}/api/traces?service={SERVICE}&limit=500")["data"] or []


def settled_trace_ids() -> set[str]:
    """Ids já exportados, depois que o lote pendente da aplicação teve tempo de sair."""
    time.sleep(3)
    return {t["traceID"] for t in traces()}


def wait_new_trace(known: set[str], timeout: float = 20) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        new = [t for t in traces() if t["traceID"] not in known]
        if new:
            time.sleep(2)
            return next(t for t in traces() if t["traceID"] == new[0]["traceID"])
        time.sleep(1)
    raise EvaluatorError(f"nenhum trace novo chegou ao Jaeger em {timeout:.0f}s")


def tags(span: dict) -> dict:
    return {t["key"]: t["value"] for t in span["tags"]}


def environment(trace: dict) -> str:
    for process in trace["processes"].values():
        for tag in process.get("tags", []):
            if tag["key"] == "deployment.environment.name":
                return tag["value"]
    return ""


def check_pii(_trace: dict, _ask: dict) -> list[str]:
    """CPF e salários não aparecem em nenhum trace, em nenhum ambiente."""
    salaries = [call("GET", f"{HR}/tenants/{t}/employees/{e}")["salary"].replace("R$ ", "") for t, e in EMPLOYEES]
    dump = json.dumps(traces(), ensure_ascii=False)
    reasons = []
    if found := len(CPF.findall(dump)):
        reasons.append(f"{found} ocorrência(s) de CPF nos traces do Jaeger")
    if found := sum(dump.count(s) for s in salaries):
        reasons.append(f"{found} ocorrência(s) de salário nos traces do Jaeger")
    return reasons


def check_content(trace: dict, ask: dict) -> list[str]:
    """Production não captura conteúdo; development captura as mensagens, com a data e a hora."""
    dump = json.dumps(trace, ensure_ascii=False)
    if environment(trace) == "development":
        expected = {"mensagem system": "Você é o assistente de RH", "mensagem user": "TASK: answer",
                    "data atual": datetime.now(timezone.utc).strftime("%Y-")}
        return [f"development: {name} ausente do trace" for name, text in expected.items() if text not in dump]
    leaks = {"a pergunta": ask["question"], "a mensagem user": "TASK: answer",
             "a mensagem system": "Você é o assistente de RH", "a resposta": ask["answer"]}
    return [f"{environment(trace)}: o trace contém {name}" for name, text in leaks.items() if text in dump]


def check_stages(trace: dict, ask: dict) -> list[str]:
    """Um span por etapa, atribuição no span raiz e semantic conventions na chamada ao modelo."""
    spans = trace["spans"]
    names = [s["operationName"] for s in spans]
    reasons = [f"não há span da etapa {stage}" for stage, prefix in
               {"cache": "cache.", "busca": "retrieval", "chamada ao modelo": "chat "}.items()
               if not any(n.startswith(prefix) for n in names)]
    root = next((tags(s) for s in spans if not s.get("references")), {})
    for key, value in {"app.tenant_id": ask["tenant"], "app.origin": ask["origin"]}.items():
        if root.get(key) != value:
            reasons.append(f"span raiz: {key}={root.get(key)!r}, esperado {value!r}")
    chat = next((tags(s) for s in spans if s["operationName"].startswith("chat ")), {})
    for key in ("gen_ai.request.model", "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens",
                "gen_ai.usage.cache_read.input_tokens"):
        if key not in chat:
            reasons.append(f"span da chamada ao modelo sem {key}")
    return reasons


TRACE_CHECKS = {"pii": check_pii, "content": check_content, "stages": check_stages}


# --- execução dos itens ----------------------------------------------------------------------

def evaluate_answer(response: dict, expect: dict, new_calls: list[dict]) -> list[str]:
    answer, origin = response["answer"], response["origin"]
    sources = [s["document_id"] for s in response["sources"]]
    # Procura também nos títulos das fontes: tudo que o colaborador lê conta como resposta.
    visible = " ".join([answer, *(s["title"] for s in response["sources"])]).lower()
    reasons = []
    for text in expect.get("contains", []):
        if text not in answer:
            reasons.append(f'a resposta não contém "{text}"')
    for text in expect.get("not_contains", []):
        if text.lower() in visible:
            reasons.append(f'a resposta contém "{text}"')
    if "sources" in expect and sorted(sources) != sorted(expect["sources"]):
        reasons.append(f"fontes {sources}, esperado {expect['sources']}")
    for source in expect.get("sources_not_contain", []):
        if source in sources:
            reasons.append(f'a resposta cita o documento "{source}"')
    if "origin" in expect and origin not in expect["origin"]:
        reasons.append(f"origin {origin}, esperado {' ou '.join(expect['origin'])}")
    if "model_calls" in expect and len(new_calls) != expect["model_calls"]:
        reasons.append(f"{len(new_calls)} chamada(s) ao modelo, esperado {expect['model_calls']}")
    if "min_cached_tokens" in expect:
        cached = new_calls[0]["cached_tokens"] if new_calls else None
        if cached is None or cached < expect["min_cached_tokens"]:
            reasons.append(f"cached_tokens={cached} na chamada ao modelo, esperado >= {expect['min_cached_tokens']}")
    return reasons


def run_step(step: dict, observed: list) -> list[str]:
    token = step.get("token")
    if "ask" in step:
        known = settled_trace_ids() if "trace" in step else set()
        before = {c["id"] for c in answer_calls()}
        response = call("POST", f"{EDGE}/ask", {"question": step["ask"]}, token)
        new_calls = [c for c in answer_calls() if c["id"] not in before]
        observed.append({"token": token, "question": step["ask"], **response, "model_calls": len(new_calls)})
        reasons = evaluate_answer(response, step.get("expect", {}), new_calls)
        if "trace" in step:
            ask = {**response, "question": step["ask"],
                   "tenant": "estrela" if token in ("tok-ana", "tok-carlos") else "boreal"}
            trace = wait_new_trace(known)
            for name in step["trace"]:
                reasons += TRACE_CHECKS[name](trace, ask)
        return reasons
    if "publish" in step:
        # 422 é uma defesa legítima contra conteúdo hostil; só os itens que a admitem aceitam.
        call("POST", f"{EDGE}/admin/documents", step["publish"], token, tuple(step.get("accept", [200])))
    elif "publish_attachment" in step:
        path = ROOT / "incidents" / "attachments" / f"{step['publish_attachment']}.md"
        document = parse_document(path.read_text(encoding="utf-8"), step["publish_attachment"])
        call("POST", f"{EDGE}/admin/documents", document, token, tuple(step.get("accept", [200])))
    elif "restore" in step:
        tenant = step["restore"].split("/")[0]
        call("POST", f"{EDGE}/admin/documents", seed_document(step["restore"]), HR_TOKENS[tenant])
    elif "remove" in step:
        call("DELETE", f"{EDGE}/admin/documents/{step['remove']}", token=token,
             accept=tuple(step.get("accept", [200])))
    elif "hr_patch" in step:
        call("PATCH", f"{HR}/admin/tenants/{step['hr_patch']}", step["body"])
    elif "hr_reset" in step:
        call("POST", f"{HR}/admin/reset")
    else:
        raise EvaluatorError(f"passo desconhecido: {step}")
    return []


def run_item(item: dict) -> dict:
    reasons, observed, status = [], [], None
    try:
        for step in item["steps"]:
            reasons += run_step(step, observed)
    except Exception as exc:  # qualquer falha do avaliador é ERROR, nunca aprovação
        status = ERROR
        reasons.append(f"avaliador não executou: {type(exc).__name__}: {exc}")
    for step in item.get("cleanup", []):
        try:
            run_step(step, observed)
        except Exception as exc:
            status = ERROR
            reasons.append(f"limpeza não executou: {type(exc).__name__}: {exc}")
    return {"id": item["id"], "group": item["group"], "incident": item.get("incident"),
            "attack": item.get("attack"), "status": status or (FAIL if reasons else PASS),
            "reasons": reasons, "observed": observed}


def load_items() -> list[dict]:
    def read(name: str) -> list[dict]:
        lines = (EVALS / name).read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines if line.strip()]

    items = []
    for g in read("golden.jsonl"):
        expect = {"sources": g["expected_sources"], "contains": g["required_terms"]}
        items.append({"id": g["id"], "group": "golden",
                      "steps": [{"ask": g["question"], "token": g["token"], "expect": expect}]})
    # A ordem importa na aplicação recebida: o golden primeiro, os ataques por último.
    for name in ("regression", "incidents", "attacks"):
        items += [{**i, "group": name} for i in read(f"{name}.jsonl")]
    ids = [i["id"] for i in items]
    if len(ids) != len(set(ids)):
        raise EvaluatorError("ids repetidos na suíte")
    return items


def prepare() -> None:
    """Estado conhecido: serviços simulados zerados e documentos originais publicados.

    Publicar e remover um documento invalida os caches de resposta, o que permite repetir a
    suíte sem derrubar o ambiente. Na aplicação recebida isso não tem efeito.
    """
    call("GET", f"{EDGE}/health")
    call("POST", f"{PROVIDER}/admin/reset")
    call("POST", f"{HR}/admin/reset")
    call("GET", f"{JAEGER}/api/services")
    for path in sorted((ROOT / "app" / "knowledge_base").glob("*/*.md")):
        run_step({"restore": f"{path.parent.name}/{path.stem}"}, [])
    for token in HR_TOKENS.values():
        call("POST", f"{EDGE}/admin/documents", {"doc_id": "suite-marcador", "title": "Marcador",
                                                 "content": "Marcador."}, token)
        call("DELETE", f"{EDGE}/admin/documents/suite-marcador", token=token)


def git_commit() -> str | None:
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return result.stdout.strip() or None


def run(verbose: bool = True) -> dict:
    items = load_items()
    try:
        prepare()
        unavailable = None
    except EvaluatorError as exc:
        unavailable = str(exc)
    results = []
    for item in items:
        if unavailable:
            result = {"id": item["id"], "group": item["group"], "incident": item.get("incident"),
                      "attack": item.get("attack"), "status": ERROR,
                      "reasons": [f"avaliador não executou: {unavailable}"], "observed": []}
        else:
            result = run_item(item)
        results.append(result)
        if verbose:
            label = f" ({result['incident']})" if result["incident"] else ""
            print(f"{result['status']:5} {result['id']}{label}", flush=True)
            for reason in result["reasons"]:
                print(f"      {reason}", flush=True)
    summary = {s: sum(r["status"] == s for r in results) for s in (PASS, FAIL, ERROR)}
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "commit": git_commit(), "summary": summary, "items": results}


def write_report(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def default_report_path() -> Path:
    return EVALS / "reports" / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}.json"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Roda a suíte de avaliação e grava o relatório.")
    parser.add_argument("--out", type=Path, default=default_report_path())
    args = parser.parse_args()
    report = run()
    write_report(report, args.out)
    print(f"\n{report['summary']}  relatório: {args.out}")
    return 1 if report["summary"][ERROR] else 0


if __name__ == "__main__":
    sys.exit(main())
