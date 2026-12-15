"""consultar_sql: reserva para perguntas que nenhuma ferramenta pronta cobre.

Defesa em camadas: (1) só aceita um único SELECT/WITH sem comandos proibidos;
(2) roda na conexão do agente (papel só leitura, transação só leitura, timeout);
(3) resultado limitado por LIMIT. Cada uso é registrado: perguntas que caem aqui
com frequência viram ferramentas prontas.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row

from agente.ferramentas.base import Resultado, grafico

log = logging.getLogger("agente.consulta_livre")

PROIBIDAS = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|truncate|create|grant|revoke|copy|call|do|"
    r"vacuum|analyze|cluster|reindex|lock|set|reset|refresh|comment|listen|notify|prepare|execute|"
    r"pg_sleep|pg_read_file|pg_read_binary_file|pg_ls_dir|pg_terminate_backend|lo_import|lo_export|dblink)\b",
    re.IGNORECASE,
)
LIMITE_PADRAO = 200


class ConsultaRecusada(ValueError):
    pass


def validar(consulta: str) -> str:
    """Devolve a consulta limpa ou levanta ConsultaRecusada explicando o motivo."""
    texto = (consulta or "").strip().rstrip(";").strip()
    if not texto:
        raise ConsultaRecusada("consulta vazia")
    if ";" in texto:
        raise ConsultaRecusada("apenas um comando por vez")
    if "--" in texto or "/*" in texto:
        raise ConsultaRecusada("comentários não são permitidos")
    if not re.match(r"(?is)^\s*(select|with)\b", texto):
        raise ConsultaRecusada("apenas consultas SELECT (ou WITH ... SELECT)")
    achada = PROIBIDAS.search(texto)
    if achada:
        raise ConsultaRecusada(f"comando não permitido: {achada.group(0)}")
    return texto


def consultar_sql(conn, consulta: str, motivo: str = "", limite: int = LIMITE_PADRAO) -> Resultado:
    texto = validar(consulta)
    limite = max(1, min(int(limite), 1000))
    log.info("consulta livre | motivo=%s | sql=%s", motivo, texto)
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            dados = cur.execute(f"SELECT * FROM ({texto}) AS consulta LIMIT {limite}").fetchall()
    except psycopg.Error as e:
        raise ConsultaRecusada(f"o banco recusou a consulta: {e.diag.message_primary or e}") from None
    avisos = ["Resposta obtida por consulta livre (não há ferramenta pronta para esta pergunta)."]
    if len(dados) == limite:
        avisos.append(f"Resultado cortado em {limite} linhas.")
    if not dados:
        avisos.append("A consulta não retornou nenhuma linha.")
    return Resultado(
        ferramenta="consultar_sql",
        dados=dados,
        resumo={"linhas": len(dados), "motivo": motivo},
        fonte={"tabelas": ["consulta livre"], "periodo": "conforme a consulta", "filtros": texto},
        grafico=inferir_grafico(dados),
        avisos=avisos,
    )


MAX_PONTOS_GRAFICO = 50


def _numerico(valor) -> bool:
    return isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool)


def inferir_grafico(dados: list[dict]) -> dict | None:
    """Spec de gráfico quando o resultado tem a forma rótulo × número (ex.: vendedor × faturamento).

    Rótulo: a primeira coluna de texto ou data. Valor: a primeira coluna numérica que não seja
    identificador (id, *_id). Rótulo de data vira linha; os demais, barras. Sem gráfico para uma
    linha só, para mais de MAX_PONTOS_GRAFICO linhas ou quando falta rótulo ou número.
    """
    if not 2 <= len(dados) <= MAX_PONTOS_GRAFICO:
        return None
    colunas = list(dados[0])

    def preenchidos(coluna):
        return [linha[coluna] for linha in dados if linha[coluna] is not None]

    def eh_rotulo(coluna):
        valores = preenchidos(coluna)
        return bool(valores) and all(isinstance(v, (str, date)) for v in valores)

    def eh_valor(coluna):
        valores = preenchidos(coluna)
        return not (coluna == "id" or coluna.endswith("_id")) and bool(valores) and all(map(_numerico, valores))

    rotulo = next((c for c in colunas if eh_rotulo(c)), None)
    valor = next((c for c in colunas if c != rotulo and eh_valor(c)), None)
    if rotulo is None or valor is None:
        return None
    tipo = "linha" if all(isinstance(v, date) for v in preenchidos(rotulo)) else "barras"
    pontos = [(linha[rotulo] if linha[rotulo] is not None else "(sem valor)", linha[valor] or 0) for linha in dados]
    return grafico(tipo, rotulo, valor, pontos)
