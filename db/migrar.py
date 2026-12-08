#!/usr/bin/env python3
"""Aplica as migrations de negócio (db/migrations/*.sql) que ainda não foram aplicadas.

Uso:
    DATABASE_URL=postgresql://usuario:senha@host:5432/banco python db/migrar.py

O usuário de DATABASE_URL é o dono das tabelas e precisa poder criar papéis.
Cada migration roda na sua própria transação e é registrada em `db_migracoes`
(nome diferente da tabela `migrations` do Laravel, que cuida só das tabelas do painel).
Se AGENTE_DB_PASSWORD / CONECTOR_DB_PASSWORD estiverem definidas, ativa o login
dos papéis copilot_agente / copilot_conector com essas senhas.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

PASTA = Path(__file__).resolve().parent / "migrations"
TABELA_CONTROLE = "db_migracoes"
TRAVA = 7_310_001  # pg_advisory_lock: impede duas execuções simultâneas
SENHAS = {"copilot_agente": "AGENTE_DB_PASSWORD", "copilot_conector": "CONECTOR_DB_PASSWORD"}


def migrations_disponiveis(pasta: Path = PASTA) -> list[Path]:
    return sorted(pasta.glob("[0-9][0-9][0-9]_*.sql"))


def migrar(database_url: str, pasta: Path = PASTA) -> list[str]:
    """Aplica as migrations pendentes e devolve a lista das aplicadas agora."""
    aplicadas_agora: list[str] = []
    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("SELECT pg_advisory_lock(%s)", (TRAVA,))
        try:
            conn.execute(
                f"""CREATE TABLE IF NOT EXISTS {TABELA_CONTROLE} (
                        versao      text PRIMARY KEY,
                        aplicada_em timestamptz NOT NULL DEFAULT now()
                    )"""
            )
            ja = {r[0] for r in conn.execute(f"SELECT versao FROM {TABELA_CONTROLE}")}
            for arquivo in migrations_disponiveis(pasta):
                if arquivo.name in ja:
                    continue
                with conn.transaction():
                    conn.execute(arquivo.read_text(encoding="utf-8"))
                    conn.execute(
                        f"INSERT INTO {TABELA_CONTROLE} (versao) VALUES (%s)", (arquivo.name,)
                    )
                aplicadas_agora.append(arquivo.name)
            ativar_logins(conn)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (TRAVA,))
    return aplicadas_agora


def ativar_logins(conn: psycopg.Connection) -> None:
    for papel, variavel in SENHAS.items():
        senha = os.environ.get(variavel)
        if senha:
            conn.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(papel), sql.Literal(senha)
                )
            )


def main() -> int:
    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Defina DATABASE_URL (ex.: postgresql://copilot:senha@localhost:5432/company_copilot)", file=sys.stderr)
        return 1
    aplicadas = migrar(url)
    if aplicadas:
        print("Migrations aplicadas: " + ", ".join(aplicadas))
    else:
        print("Nenhuma migration pendente.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
