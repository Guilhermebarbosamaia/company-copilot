"""Loop do agente: pergunta -> Claude escolhe ferramentas -> executa no banco -> Claude responde.

O cliente da API e a conexão do banco são injetados: nos testes entram um mock da API e um
banco temporário; em produção, anthropic.Anthropic() e agente.banco.conectar_leitura().
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import date, datetime
from zoneinfo import ZoneInfo

from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode

from agente import telemetria as tel
from agente.config import Config
from agente.ferramentas import definicoes, executar
from agente.ferramentas.base import Resultado
from agente.prompt import montar_prompt

log_uso = logging.getLogger("agente.uso")


TEXTO_RECUSA = ("Não posso ajudar com esse pedido. Posso responder perguntas sobre vendas, "
                "produtos, cancelamentos e estoque da empresa.")
TEXTO_CORTADA = ("(A resposta ficou longa demais e foi interrompida. "
                 "Pergunte uma parte de cada vez para ver o resto.)")
TEXTO_SEM_RESPOSTA = ("Não consegui concluir a resposta: a pergunta exigiu mais do que o limite permite. "
                      "Tente dividi-la em perguntas menores.")


class ErroAgente(RuntimeError):
    """Falha ao falar com a API do Claude (rede, chave, limite)."""


@dataclass
class ChamadaFerramenta:
    nome: str
    argumentos: dict
    ok: bool
    erro: str | None = None


@dataclass
class RespostaChat:
    texto: str
    grafico: dict | None = None
    fonte: list[dict] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    ferramentas: list[ChamadaFerramenta] = field(default_factory=list)
    resultados: list[dict] = field(default_factory=list)  # saída das ferramentas (para evals)
    uso: dict = field(default_factory=dict)


def hoje_no_fuso(fuso: str) -> date:
    try:
        return datetime.now(ZoneInfo(fuso)).date()
    except Exception:  # sem base de fusos no sistema
        return date.today()


def _bloco_dict(bloco) -> dict:
    """Converte um bloco da resposta da API para o formato de mensagem.

    Blocos de thinking precisam voltar inteiros (texto e assinatura) no loop de ferramentas:
    a API rejeita thinking sem o campo `thinking`.
    """
    if bloco.type == "text":
        return {"type": "text", "text": bloco.text}
    if bloco.type == "tool_use":
        return {"type": "tool_use", "id": bloco.id, "name": bloco.name, "input": bloco.input}
    if bloco.type == "thinking":
        return {"type": "thinking", "thinking": bloco.thinking, "signature": bloco.signature}
    if bloco.type == "redacted_thinking":
        return {"type": "redacted_thinking", "data": bloco.data}
    if hasattr(bloco, "model_dump"):  # outros blocos do SDK: devolve como vieram
        return bloco.model_dump(exclude_none=True)
    return {"type": bloco.type}


def _tokens_cache(uso, campo: str) -> int:
    """Tokens de cache do `usage` (a API manda None quando não houve cache)."""
    return getattr(uso, campo, None) or 0


def _historico_para_mensagens(historico: list[dict]) -> list[dict]:
    papeis = {"usuario": "user", "assistente": "assistant", "user": "user", "assistant": "assistant"}
    mensagens = []
    for item in historico or []:
        papel = papeis.get(item.get("papel", ""))
        texto = (item.get("texto") or "").strip()
        if papel and texto:
            mensagens.append({"role": papel, "content": texto})
    # a API exige começar pelo usuário
    while mensagens and mensagens[0]["role"] != "user":
        mensagens.pop(0)
    return mensagens


class Agente:
    def __init__(
        self,
        cliente,  # anthropic.Anthropic ou um mock com .messages.create
        conectar: Callable[[], AbstractContextManager],
        config: Config | None = None,
        tracer: trace.Tracer | None = None,
    ):
        self.cliente = cliente
        self.conectar = conectar
        self.config = config or Config()
        self.tracer = tracer or tel.tracer()

    def responder(self, pergunta: str, historico: list[dict] | None = None,
                  usuario: str = "", hoje: date | None = None) -> RespostaChat:
        hoje = hoje or hoje_no_fuso(self.config.fuso)
        sistema = montar_prompt(hoje, self.config.fuso, self.config.prompt_cliente)
        mensagens = _historico_para_mensagens(historico or []) + [{"role": "user", "content": pergunta}]
        resposta = RespostaChat(texto="")
        tokens_entrada = tokens_saida = cache_escrita = cache_leitura = 0
        inicio = time.monotonic()

        with self.tracer.start_as_current_span("chat") as span, self.conectar() as conn:
            span.set_attribute(tel.TIPO, "AGENT")
            span.set_attribute(tel.ENTRADA, pergunta)
            span.set_attribute("usuario", usuario)
            span.set_attribute("llm.model_name", self.config.modelo)
            passos = 0
            texto_final = ""
            while True:
                passos += 1
                msg = self._chamar_claude(sistema, mensagens, passos)
                tokens_entrada += msg.usage.input_tokens
                tokens_saida += msg.usage.output_tokens
                cache_escrita += _tokens_cache(msg.usage, "cache_creation_input_tokens")
                cache_leitura += _tokens_cache(msg.usage, "cache_read_input_tokens")
                textos = [b.text for b in msg.content if b.type == "text"]
                usos = [b for b in msg.content if b.type == "tool_use"]
                if msg.stop_reason == "refusal":
                    texto_final = TEXTO_RECUSA
                    resposta.avisos.append("o modelo recusou o pedido")
                    break
                if msg.stop_reason == "max_tokens":
                    # cortada no meio: nunca executa uma chamada de ferramenta incompleta, e o texto
                    # parcial só segue com um aviso visível (não pode parecer resposta completa)
                    parcial = "\n".join(t.strip() for t in textos if t.strip())
                    texto_final = f"{parcial}\n\n{TEXTO_CORTADA}" if parcial else TEXTO_SEM_RESPOSTA
                    resposta.avisos.append(f"resposta cortada no limite de {self.config.max_tokens} tokens")
                    break
                if msg.stop_reason != "tool_use" or not usos:
                    texto_final = "\n".join(t.strip() for t in textos if t.strip())
                    break
                if passos >= self.config.max_passos:
                    texto_final = ("Não consegui concluir a resposta dentro do limite de etapas. "
                                   "Tente fazer a pergunta de forma mais específica.")
                    resposta.avisos.append(f"limite de {self.config.max_passos} etapas atingido")
                    break
                mensagens.append({"role": "assistant", "content": [_bloco_dict(b) for b in msg.content]})
                mensagens.append({"role": "user", "content": [self._usar_ferramenta(conn, b, resposta, hoje) for b in usos]})

            resposta.texto = texto_final or "Não consegui gerar uma resposta."
            resposta.uso = {
                "modelo": self.config.modelo,
                "tokens_entrada": tokens_entrada,
                "tokens_saida": tokens_saida,
                "tokens_cache_escrita": cache_escrita,
                "tokens_cache_leitura": cache_leitura,
                "passos": passos,
                "segundos": round(time.monotonic() - inicio, 2),
            }
            span.set_attribute(tel.SAIDA, resposta.texto)
            prompt_total = tokens_entrada + cache_escrita + cache_leitura
            span.set_attribute("llm.token_count.prompt", prompt_total)
            span.set_attribute("llm.token_count.prompt_details.cache_write", cache_escrita)
            span.set_attribute("llm.token_count.prompt_details.cache_read", cache_leitura)
            span.set_attribute("llm.token_count.completion", tokens_saida)
            span.set_attribute("llm.token_count.total", prompt_total + tokens_saida)

        log_uso.info(json.dumps({"usuario": usuario, **resposta.uso,
                                 "ferramentas": [f.nome for f in resposta.ferramentas]}, ensure_ascii=False))
        return resposta

    def _chamar_claude(self, sistema: str, mensagens: list[dict], passo: int):
        with self.tracer.start_as_current_span("claude") as span:
            span.set_attribute(tel.TIPO, "LLM")
            span.set_attribute("llm.model_name", self.config.modelo)
            span.set_attribute("passo", passo)
            span.set_attribute(tel.ENTRADA, tel.json_curto(mensagens[-1]))
            try:
                msg = self.cliente.messages.create(
                    model=self.config.modelo,
                    max_tokens=self.config.max_tokens,
                    # 1º ponto de cache: fim do prompt de sistema. Ferramentas + sistema são iguais em
                    # todas as perguntas do dia (a data só muda à meia-noite), então cada pergunta
                    # nova já começa lendo esse trecho do cache.
                    system=[{"type": "text", "text": sistema, "cache_control": {"type": "ephemeral"}}],
                    tools=definicoes(),
                    messages=mensagens,
                    # 2º ponto (automático): fim da requisição. O histórico do loop é reaproveitado
                    # no passo seguinte da mesma pergunta. Leitura custa ~0,05-0,1x da entrada.
                    cache_control={"type": "ephemeral"},
                )
            except Exception as e:  # anthropic.APIError e falhas de rede
                span.set_status(Status(StatusCode.ERROR, str(e)))
                raise ErroAgente(f"falha ao consultar o modelo: {e}") from e
            span.set_attribute(tel.SAIDA, tel.json_curto([_bloco_dict(b) for b in msg.content]))
            span.set_attribute("llm.token_count.prompt", msg.usage.input_tokens
                               + _tokens_cache(msg.usage, "cache_creation_input_tokens")
                               + _tokens_cache(msg.usage, "cache_read_input_tokens"))
            span.set_attribute("llm.token_count.completion", msg.usage.output_tokens)
            span.set_attribute("stop_reason", str(msg.stop_reason))
            return msg

    def _usar_ferramenta(self, conn, bloco, resposta: RespostaChat, hoje: date) -> dict:
        with self.tracer.start_as_current_span(f"ferramenta.{bloco.name}") as span:
            span.set_attribute(tel.TIPO, "TOOL")
            span.set_attribute("tool.name", bloco.name)
            span.set_attribute(tel.ENTRADA, tel.json_curto(bloco.input))
            try:
                resultado: Resultado = executar(conn, bloco.name, bloco.input, hoje=hoje)
            except Exception as e:  # argumento inválido, consulta recusada, erro de banco
                erro = str(e)
                span.set_status(Status(StatusCode.ERROR, erro))
                resposta.ferramentas.append(ChamadaFerramenta(bloco.name, dict(bloco.input or {}), False, erro))
                return {"type": "tool_result", "tool_use_id": bloco.id, "is_error": True, "content": erro}
            saida = resultado.para_json()
            span.set_attribute(tel.SAIDA, tel.json_curto(saida))
            span.set_attribute("linhas", len(resultado.dados))
            resposta.ferramentas.append(ChamadaFerramenta(bloco.name, dict(bloco.input or {}), True))
            resposta.resultados.append(saida)
            if saida["fonte"] not in resposta.fonte:
                resposta.fonte.append(saida["fonte"])
            if saida["grafico"]:
                resposta.grafico = saida["grafico"]  # o último gráfico é o que acompanha a resposta
            resposta.avisos.extend(a for a in saida["avisos"] if a not in resposta.avisos)
            return {"type": "tool_result", "tool_use_id": bloco.id,
                    "content": json.dumps(saida, ensure_ascii=False)}
