"""Conexão do agente com o banco: sempre só leitura.

O agente usa o papel copilot_agente (só SELECT), em transação só leitura e com
limite de tempo por consulta. Mesmo com um bug, não consegue alterar dados.
URL: AGENTE_DATABASE_URL (login do copilot_agente) ou, em desenvolvimento, DATABASE_URL.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg import sql

PAPEL = "copilot_agente"
TEMPO_LIMITE = "5s"
FUSO_PADRAO = "America/Sao_Paulo"


def url_padrao() -> str:
    url = os.environ.get("AGENTE_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("Defina AGENTE_DATABASE_URL (ou DATABASE_URL em desenvolvimento).")
    return url


@contextmanager
def conectar_leitura(url: str | None = None, fuso: str | None = None) -> Iterator[psycopg.Connection]:
    with psycopg.connect(url or url_padrao(), autocommit=True) as conn:
        conn.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(PAPEL)))
        conn.execute("SET default_transaction_read_only = on")
        conn.execute(sql.SQL("SET statement_timeout = {}").format(sql.Literal(TEMPO_LIMITE)))
        conn.execute(sql.SQL("SET TIME ZONE {}").format(sql.Literal(fuso or os.environ.get("FUSO_CLIENTE", FUSO_PADRAO))))
        yield conn
