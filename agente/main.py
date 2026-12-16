"""Serviço HTTP do agente. Só o painel chama, pela rede interna, com o token interno."""

from __future__ import annotations

import logging
import os
import secrets
from dataclasses import asdict

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from agente import seguranca, telemetria
from agente.chat import Agente, ErroAgente

# Em produção, não sobe com senha ou token de exemplo (o uvicorn para com o erro).
seguranca.conferir()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
telemetria.configurar()

app = FastAPI(title="Company Copilot — agente")


class Mensagem(BaseModel):
    papel: str = Field(pattern="^(usuario|assistente)$")
    texto: str


class PedidoChat(BaseModel):
    pergunta: str = Field(min_length=1, max_length=2000)
    usuario: str = ""
    historico: list[Mensagem] = Field(default_factory=list, max_length=40)


class RespostaHTTP(BaseModel):
    texto: str
    grafico: dict | None = None
    fonte: list[dict] = []
    avisos: list[str] = []
    ferramentas: list[dict] = []
    uso: dict = {}


def verificar_token(authorization: str = Header(default="")) -> None:
    esperado = os.environ.get("AGENTE_TOKEN", "")
    if not esperado:
        raise HTTPException(503, "AGENTE_TOKEN não configurado no agente.")
    recebido = authorization.removeprefix("Bearer ").strip()
    if not secrets.compare_digest(recebido.encode(), esperado.encode()):
        raise HTTPException(401, "Token inválido.")


def obter_agente(_: None = Depends(verificar_token)) -> Agente:
    """Monta o agente real. Nos testes, é substituído por um agente com mock da API."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise HTTPException(503, "ANTHROPIC_API_KEY não configurada no agente.")
    import anthropic

    from agente.banco import conectar_leitura

    return Agente(anthropic.Anthropic(), conectar_leitura)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=RespostaHTTP, dependencies=[Depends(verificar_token)])
def chat(pedido: PedidoChat, agente: Agente = Depends(obter_agente)) -> RespostaHTTP:
    try:
        r = agente.responder(
            pedido.pergunta,
            historico=[m.model_dump() for m in pedido.historico],
            usuario=pedido.usuario,
        )
    except ErroAgente as e:
        logging.getLogger("agente").error("erro no /chat: %s", e)
        raise HTTPException(502, "Não consegui falar com o modelo de IA agora. Tente de novo em instantes.") from e
    return RespostaHTTP(
        texto=r.texto,
        grafico=r.grafico,
        fonte=r.fonte,
        avisos=r.avisos,
        ferramentas=[asdict(f) for f in r.ferramentas],
        uso=r.uso,
    )
