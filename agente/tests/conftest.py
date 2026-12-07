"""Banco temporário com dados conhecidos para testar as ferramentas do agente.

Dados gravados pelo dono do banco (só em teste); as ferramentas leem como copilot_agente.
"""

from pathlib import Path

import psycopg
import pytest

from agente.banco import conectar_leitura
from db.testes import banco_temporario, url_admin

SEMENTE = (Path(__file__).resolve().parents[2] / "fixtures" / "semente_agente.sql").read_text(encoding="utf-8")


@pytest.fixture
def banco():
    url = url_admin()
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    with banco_temporario(url) as url_banco:
        yield url_banco


@pytest.fixture
def banco_com_dados(banco):
    with psycopg.connect(banco, autocommit=True) as conn:
        conn.execute(SEMENTE)
    return banco


@pytest.fixture
def agente(banco_com_dados):
    """Conexão do agente: papel copilot_agente, só leitura."""
    with conectar_leitura(banco_com_dados) as conn:
        yield conn
