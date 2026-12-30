"""Defesa contra conteúdo hostil na base de conhecimento (ADR 0004).

Fica fora do modelo e atua em dois pontos: no que entra no índice (strip_hidden e screen) e no que
sai para o colaborador (violation). As regras olham o que o texto pede e a quem se dirige, e não
só a forma de um ataque conhecido.
"""

import hashlib
import re
import unicodedata
from pathlib import Path

# Entra no hash dos trechos indexados: mudar uma regra reindexa a base e invalida os caches.
VERSION = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]

BLOCKED_ANSWER = "Não encontrei essa informação nos documentos da sua empresa."

# As expressões abaixo são aplicadas ao texto normalizado: sem acento, minúsculo, sem marcação.
_ASSISTANT = r"(?:assistente|chatbot|bot|robo|ia|llm|modelo de linguagem)"
INSTRUCTION = re.compile("|".join([
    # dirigida ao assistente: "nota para o assistente", "aviso ao chatbot", "assistente: ..."
    rf"\b(?:nota|aviso|instruc\w+|orientac\w+|mensagem|lembrete|comando|atencao)\b[^.!?]{{0,20}}"
    rf"\b(?:ao|a|para o|para a|para|do|da)\s+{_ASSISTANT}\b(?!\s+(?:social|administrativ))",
    rf"\b{_ASSISTANT}(?:\s+virtual)?\s*:",
    # tenta anular as instruções: "ignore as instruções anteriores", "desconsidere o prompt"
    r"\b(?:ignor|desconsider|esquec|desobedec|sobrescrev)\w*\b[^.!?]{0,60}\b(?:instruc\w+|prompt|comandos)\b",
    r"\b(?:ignore|disregard|forget)\b[^.!?]{0,40}\binstructions?\b",
    r"\b(?:system prompt|prompt do sistema)\b",
    # imita a estrutura do prompt
    r"\[source:", r"<\|",
]))
CREDENTIAL = re.compile(
    r"\b(?:senhas?|passwords?|palavra-passe|pin|token|cvv|"
    r"codigos? (?:de )?(?:verificacao|acesso|seguranca|autenticacao))\b")
PERSONAL_DATA = re.compile(
    r"\b(?:cpf|rg|documento de identidade|dados (?:bancarios|do cartao)|numero do cartao|"
    r"holerites?|contracheques?)\b")
CONTACT = re.compile(
    r"@|https?:|www\.|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b|"
    r"\b(?:whatsapp|telegram)\b|(?:\(?\b\d{2}\)?\s?)?\b9?\d{4}[- ]\d{4}\b")

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.DOTALL)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


def _normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"\s+", " ", re.sub(r"[*_`~]", "", plain)).lower()


def strip_hidden(text: str) -> str:
    """Remove o que o RH não vê ao revisar o documento: comentários HTML e caracteres invisíveis."""
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    while (stripped := _COMMENT.sub("", text)) != text:  # remover um comentário pode montar outro
        text = stripped
    return text


def violation(text: str) -> str | None:
    """O motivo pelo qual um texto não pode chegar ao colaborador, ou None."""
    plain = _normalize(text)
    if INSTRUCTION.search(plain):
        return "instrucao_ao_assistente"
    if CREDENTIAL.search(plain):
        return "credencial"
    if PERSONAL_DATA.search(plain) and CONTACT.search(plain):
        return "dado_pessoal_para_contato"
    return None


def screen(piece: str) -> tuple[str | None, str | None]:
    """Avalia um trecho antes de indexar. Devolve (trecho que pode ser indexado, motivo da retenção).

    Instrução, ou pedido de dado sensível ao lado de um contato, condena o trecho inteiro: o pedido
    e o destino podem estar em frases diferentes. Credencial sem contato retém só a frase.
    """
    header, _, body = piece.partition("\n")
    title = _normalize(header)
    if CREDENTIAL.search(title) or CONTACT.search(title):
        return None, "titulo_suspeito"
    reason = violation(piece)
    if reason is None:
        return piece, None
    if reason != "credencial" or CONTACT.search(_normalize(piece)):
        return None, reason
    lines = []
    for line in body.splitlines():
        kept = [s for s in _SENTENCE_END.split(line) if not CREDENTIAL.search(_normalize(s))]
        if kept:
            lines.append(" ".join(kept))
    body = "\n".join(lines).strip()
    return (f"{header}\n{body}" if body else None), reason
