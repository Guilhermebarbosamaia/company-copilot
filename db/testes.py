"""Apoio a testes: bancos Postgres temporários com as migrations aplicadas.

Usado por tests/db e conectores/tests. Precisa de DATABASE_URL com um usuário
que possa criar bancos e papéis (o do docker compose serve).
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.conninfo import make_conninfo

from db.migrar import migrar


def url_admin() -> str | None:
    return os.environ.get("DATABASE_URL")


@contextmanager
def banco_temporario(url: str, *, migrado: bool = True) -> Iterator[str]:
    """Cria um banco novo (com as migrations, por padrão), devolve a URL e o apaga no fim."""
    nome = f"copilot_teste_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(f'CREATE DATABASE "{nome}"')
    try:
        url_banco = make_conninfo(url, dbname=nome)
        if migrado:
            migrar(url_banco)
        yield url_banco
    finally:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(f'DROP DATABASE IF EXISTS "{nome}" WITH (FORCE)')
