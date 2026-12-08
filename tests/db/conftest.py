"""Fixtures dos testes do banco de negócio. Cada teste usa um banco novo e temporário."""

import psycopg
import pytest

from db.testes import banco_temporario, url_admin as _url_admin


@pytest.fixture(scope="session")
def url_admin() -> str:
    url = _url_admin()
    if not url:
        pytest.fail("Defina DATABASE_URL apontando para um Postgres (ver CLAUDE.md).")
    return url


@pytest.fixture
def banco_vazio(url_admin):
    """URL de um banco novo e vazio (sem migrations)."""
    with banco_temporario(url_admin, migrado=False) as url:
        yield url


@pytest.fixture
def banco(url_admin):
    """Banco temporário com todas as migrations aplicadas."""
    with banco_temporario(url_admin) as url:
        yield url


@pytest.fixture
def conn(banco):
    with psycopg.connect(banco) as c:
        yield c
