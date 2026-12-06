"""Fixtures dos testes do banco de negócio.

Precisa de um Postgres em DATABASE_URL cujo usuário possa criar bancos e papéis
(o usuário do docker compose serve). Cada teste usa um banco novo e temporário.
"""

import os
import uuid

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from db.migrar import migrar


@pytest.fixture(scope="session")
def url_admin() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    return url


@pytest.fixture
def banco_vazio(url_admin):
    """URL de um banco novo e vazio, apagado ao fim do teste."""
    nome = f"copilot_teste_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(url_admin, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{nome}"')
    try:
        yield make_conninfo(url_admin, dbname=nome)
    finally:
        with psycopg.connect(url_admin, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)')


@pytest.fixture
def banco(banco_vazio):
    """Banco temporário com todas as migrations aplicadas."""
    migrar(banco_vazio)
    return banco_vazio


@pytest.fixture
def conn(banco):
    with psycopg.connect(banco) as c:
        yield c


def com_papel(conn, papel: str) -> None:
    conn.execute(f"SET ROLE {papel}")
