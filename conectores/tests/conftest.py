"""Fixtures dos testes dos conectores: banco temporário migrado e conexão como copilot_conector."""

from pathlib import Path

import psycopg
import pytest

from db.testes import banco_temporario, url_admin

RAIZ = Path(__file__).resolve().parents[2]
EXEMPLO = RAIZ / "fixtures" / "planilha_exemplo"


@pytest.fixture
def banco():
    url = url_admin()
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    with banco_temporario(url) as url_banco:
        yield url_banco


@pytest.fixture
def conector(banco):
    """Conexão com o papel do conector: insere e atualiza, nunca apaga."""
    with psycopg.connect(banco) as conn:
        conn.execute("SET ROLE copilot_conector")
        conn.commit()
        yield conn


@pytest.fixture
def leitura(banco):
    """Conexão separada (dono) para conferir o que ficou gravado."""
    with psycopg.connect(banco, autocommit=True) as conn:
        yield conn


@pytest.fixture
def exemplo() -> Path:
    return EXEMPLO
