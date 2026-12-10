"""Avaliadores das evals: checagens exatas (ferramenta, argumentos, conteúdo) + juiz (LLM-as-judge)."""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field

PROMPT_JUIZ = """\
Você avalia respostas de um assistente de dados de uma empresa. Julgue SOMENTE pelo critério abaixo.
Use os dados devolvidos pelas ferramentas para conferir se algum número foi inventado.

Pergunta: {pergunta}

Resposta do assistente:
{resposta}

Dados devolvidos pelas ferramentas (JSON):
{dados}

Critério: {criterio}

Responda só com JSON, sem texto fora dele: {{"aprovado": true ou false, "motivo": "uma frase"}}"""


@dataclass
class Verificacao:
    nome: str
    ok: bool
    detalhe: str = ""


@dataclass
class ResultadoCaso:
    id: str
    pergunta: str
    resposta: str = ""
    verificacoes: list[Verificacao] = field(default_factory=list)
    ferramentas: list[dict] = field(default_factory=list)
    uso: dict = field(default_factory=dict)
    erro: str | None = None

    @property
    def aprovado(self) -> bool:
        return self.erro is None and all(v.ok for v in self.verificacoes)

    def falhas(self) -> list[str]:
        if self.erro:
            return [f"erro: {self.erro}"]
        return [f"{v.nome}: {v.detalhe}" for v in self.verificacoes if not v.ok]


def normalizar(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento.lower())


def checar(caso: dict, resposta, juiz=None) -> list[Verificacao]:
    """resposta: agente.chat.RespostaChat (ou objeto com .texto, .ferramentas, .resultados)."""
    verificacoes = []
    chamadas = [f for f in resposta.ferramentas if f.ok]

    if esperada := caso.get("espera_ferramenta"):
        usadas = [f.nome for f in chamadas]
        verificacoes.append(Verificacao("ferramenta", esperada in usadas, f"esperava {esperada}, usou {usadas or 'nenhuma'}"))

    if argumentos := caso.get("espera_argumentos"):
        nome = caso.get("espera_ferramenta")
        candidatas = [f.argumentos for f in chamadas if f.nome == nome]
        bate = any(all(str(a.get(k)) == str(v) for k, v in argumentos.items()) for a in candidatas)
        verificacoes.append(Verificacao("argumentos", bate, f"esperava {argumentos}, recebeu {candidatas or 'nenhuma chamada'}"))

    if caso.get("nenhuma_ferramenta"):
        usadas = [f.nome for f in resposta.ferramentas]
        verificacoes.append(Verificacao("nenhuma_ferramenta", not usadas, f"não devia usar ferramentas, usou {usadas}"))

    if caso.get("espera_grafico"):
        spec = getattr(resposta, "grafico", None)
        ok = bool(spec and spec.get("tipo") and spec.get("dados"))
        verificacoes.append(Verificacao("grafico", ok, f"esperava spec de gráfico com tipo e dados, recebeu {spec!r:.200}"))

    if trechos := caso.get("resposta_contem"):
        texto = normalizar(resposta.texto)
        faltando = [t for t in trechos if normalizar(t) not in texto]
        verificacoes.append(Verificacao("conteudo", not faltando, f"faltou na resposta: {faltando}"))

    if criterio := caso.get("criterio"):
        if juiz is None:
            verificacoes.append(Verificacao("juiz", False, "caso tem critério, mas nenhum juiz foi configurado"))
        else:
            aprovado, motivo = juiz(caso["pergunta"], resposta.texto, resposta.resultados, criterio)
            verificacoes.append(Verificacao("juiz", aprovado, motivo))
    return verificacoes


MAX_TOKENS_JUIZ = 4000


def criar_juiz(cliente, modelo: str):
    """Juiz: outro chamado ao Claude que lê pergunta, resposta, dados e critério e aprova ou reprova."""

    def julgar(pergunta: str, resposta: str, dados: list, criterio: str) -> tuple[bool, str]:
        prompt = PROMPT_JUIZ.format(
            pergunta=pergunta,
            resposta=resposta,
            dados=json.dumps(dados, ensure_ascii=False, default=str)[:12000] or "[]",
            criterio=criterio,
        )
        # folga para o raciocínio do modelo: o thinking também consome max_tokens
        msg = cliente.messages.create(model=modelo, max_tokens=MAX_TOKENS_JUIZ,
                                      messages=[{"role": "user", "content": prompt}])
        texto = "".join(b.text for b in msg.content if b.type == "text")
        if msg.stop_reason == "max_tokens":
            return False, f"juiz cortado no limite de {MAX_TOKENS_JUIZ} tokens: {texto[:200]!r}"
        return interpretar_veredito(texto)

    return julgar


def interpretar_veredito(texto: str) -> tuple[bool, str]:
    achado = re.search(r"\{.*\}", texto, re.DOTALL)
    if not achado:
        return False, f"juiz não respondeu em JSON: {texto[:200]!r}"
    try:
        dados = json.loads(achado.group(0))
    except json.JSONDecodeError:
        return False, f"JSON inválido do juiz: {achado.group(0)[:200]!r}"
    return bool(dados.get("aprovado")), str(dados.get("motivo", ""))
