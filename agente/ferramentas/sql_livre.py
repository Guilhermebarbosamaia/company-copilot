"""consultar_sql: reserva para perguntas que nenhuma ferramenta pronta cobre.

Defesa em camadas: (1) roda na conexão do agente (papel só leitura, transação só leitura,
timeout), que é a proteção principal; (2) antes disso, um parser só deixa passar um único
SELECT ou WITH ... SELECT, sem confundir o conteúdo de textos com comandos;
(3) resultado limitado por LIMIT. Cada uso é registrado: perguntas que caem aqui
com frequência viram ferramentas prontas.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

import psycopg
import sqlglot
from psycopg.rows import dict_row
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.tokens import TokenType

from agente.ferramentas.base import Resultado, grafico

log = logging.getLogger("agente.consulta_livre")

DIALETO = "postgres"
INICIO = {TokenType.SELECT, TokenType.WITH, TokenType.L_PAREN}
CONSULTA = (exp.Select, exp.SetOperation, exp.Subquery)
# Nós que escrevem, criam tabela (SELECT INTO) ou travam linhas (FOR UPDATE), em qualquer nível.
NOS_PROIBIDOS = (exp.DML, exp.DDL, exp.Command, exp.Into, exp.Lock)
# Funções que leem arquivos, esperam, mudam a sessão ou executam SQL passado como texto.
FUNCOES_PROIBIDAS = ("pg_", "lo_", "dblink", "set_config", "query_to_", "cursor_to_", "table_to_",
                     "schema_to_", "database_to_")
SO_CONSULTAS = "apenas consultas SELECT (ou WITH ... SELECT)"
LIMITE_PADRAO = 200


class ConsultaRecusada(ValueError):
    pass


def validar(consulta: str) -> str:
    """Devolve a consulta limpa ou levanta ConsultaRecusada explicando o motivo."""
    texto = (consulta or "").strip().rstrip(";").strip()
    if not texto:
        raise ConsultaRecusada("consulta vazia")
    try:
        tokens = sqlglot.tokenize(texto, read=DIALETO)
        _validar_tokens(tokens)
        arvore = sqlglot.parse_one(texto, read=DIALETO)
    except (SqlglotError, RecursionError) as e:
        raise ConsultaRecusada(f"não entendi a consulta; reescreva de forma mais simples: {e}") from None
    if not isinstance(arvore, CONSULTA):
        raise ConsultaRecusada(SO_CONSULTAS)
    proibido = next(arvore.find_all(*NOS_PROIBIDOS), None)
    if proibido is not None:
        raise ConsultaRecusada(f"comando não permitido: {proibido.key.upper()}")
    return texto


def _validar_tokens(tokens: list) -> None:
    """O que dá para decidir sem a árvore. Textos entre aspas são um token só: o conteúdo não conta."""
    if any(t.comments for t in tokens):
        raise ConsultaRecusada("comentários não são permitidos")
    if any(t.token_type == TokenType.SEMICOLON for t in tokens):
        raise ConsultaRecusada("apenas um comando por vez")
    if not tokens or tokens[0].token_type not in INICIO:
        raise ConsultaRecusada(SO_CONSULTAS)
    for nome, seguinte in zip(tokens, tokens[1:]):
        if (seguinte.token_type == TokenType.L_PAREN and nome.token_type != TokenType.STRING
                and nome.text.lower().startswith(FUNCOES_PROIBIDAS)):
            raise ConsultaRecusada(f"função não permitida: {nome.text.lower()}")


def consultar_sql(conn, consulta: str, motivo: str = "", limite: int = LIMITE_PADRAO) -> Resultado:
    texto = validar(consulta)
    limite = max(1, min(int(limite), 1000))
    log.info("consulta livre | motivo=%s | sql=%s", motivo, texto)
    try:
        with conn.cursor(row_factory=dict_row) as cur:
            # uma linha a mais que o limite diz se houve corte; só então vale contar o total
            dados = cur.execute(f"SELECT * FROM ({texto}) AS consulta LIMIT {limite + 1}").fetchall()
            total = len(dados)
            if total > limite:
                dados = dados[:limite]
                total = cur.execute(f"SELECT COUNT(*) AS total FROM ({texto}) AS consulta").fetchone()["total"]
    except psycopg.Error as e:
        raise ConsultaRecusada(f"o banco recusou a consulta: {e.diag.message_primary or e}") from None
    avisos = ["Resposta obtida por consulta livre (não há ferramenta pronta para esta pergunta)."]
    if total > len(dados):
        avisos.append(f"Mostrando {len(dados)} de {total} linhas.")
    if not dados:
        avisos.append("A consulta não retornou nenhuma linha.")
    return Resultado(
        ferramenta="consultar_sql",
        dados=dados,
        resumo={"linhas": len(dados), "motivo": motivo},
        total=total,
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
