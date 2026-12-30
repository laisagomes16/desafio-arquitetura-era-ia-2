import httpx
from opentelemetry.trace import SpanKind

from . import config, telemetry

_client = httpx.Client(
    base_url=config.PROVIDER_BASE_URL,
    headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"},
    timeout=20.0,
)


def _attributes(operation: str, model: str) -> dict:
    return {"gen_ai.operation.name": operation, "gen_ai.provider.name": "openai", "gen_ai.request.model": model}


def _content(message: dict) -> dict:
    return {"role": message["role"], "parts": [{"type": "text", "content": message["content"]}]}


def chat(messages: list[dict]) -> str:
    """Devolve o texto gerado. O consumo de tokens vai para o span da chamada."""
    with telemetry.span(f"chat {config.CHAT_MODEL}", _attributes("chat", config.CHAT_MODEL),
                        SpanKind.CLIENT) as span:
        telemetry.set_content(span, "gen_ai.input.messages", [_content(m) for m in messages])
        response = _client.post("/chat/completions", json={"model": config.CHAT_MODEL, "messages": messages})
        response.raise_for_status()
        body = response.json()
        text = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        span.set_attribute("gen_ai.usage.input_tokens", usage.get("prompt_tokens", 0))
        span.set_attribute("gen_ai.usage.output_tokens", usage.get("completion_tokens", 0))
        span.set_attribute("gen_ai.usage.cache_read.input_tokens",
                           usage.get("prompt_tokens_details", {}).get("cached_tokens", 0))
        telemetry.set_content(span, "gen_ai.output.messages", [_content({"role": "assistant", "content": text})])
        return text


def embed(texts: list[str]) -> list[list[float]]:
    with telemetry.span(f"embeddings {config.EMBEDDING_MODEL}", _attributes("embeddings", config.EMBEDDING_MODEL),
                        SpanKind.CLIENT) as span:
        response = _client.post("/embeddings", json={"model": config.EMBEDDING_MODEL, "input": texts})
        response.raise_for_status()
        body = response.json()
        span.set_attribute("gen_ai.usage.input_tokens", body.get("usage", {}).get("prompt_tokens", 0))
        data = sorted(body["data"], key=lambda item: item["index"])
        return [item["embedding"] for item in data]
