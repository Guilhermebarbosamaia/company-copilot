"""Critérios de pronto da tarefa 1: banco do modelo padrão."""

import psycopg
import pytest
from psycopg import errors

from db.migrar import migrar, migrations_disponiveis

TABELAS = ["produtos", "clientes", "vendedores", "vendas", "itens_venda", "estoque"]


def tabelas_publicas(conn) -> set[str]:
    rows = conn.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
    ).fetchall()
    return {r[0] for r in rows}


def semear(conn) -> dict[str, int]:
    """Um registro mínimo em cada tabela, inserido pelo dono."""
    ids = {}
    ids["produto"] = conn.execute(
        "INSERT INTO produtos (codigo, nome, preco_venda) VALUES ('P1', 'Camiseta', 49.90) RETURNING id"
    ).fetchone()[0]
    ids["cliente"] = conn.execute(
        "INSERT INTO clientes (codigo, nome) VALUES ('C1', 'Cliente Um') RETURNING id"
    ).fetchone()[0]
    ids["vendedor"] = conn.execute(
        "INSERT INTO vendedores (codigo, nome) VALUES ('V1', 'Vendedor Um') RETURNING id"
    ).fetchone()[0]
    ids["venda"] = conn.execute(
        "INSERT INTO vendas (numero, data_hora, cliente_id, vendedor_id, valor_total)"
        " VALUES ('1001', now(), %s, %s, 99.80) RETURNING id",
        (ids["cliente"], ids["vendedor"]),
    ).fetchone()[0]
    conn.execute(
        "INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario) VALUES (%s, %s, 2, 49.90)",
        (ids["venda"], ids["produto"]),
    )
    conn.execute(
        "INSERT INTO estoque (produto_id, quantidade_atual, estoque_minimo) VALUES (%s, 10, 3)",
        (ids["produto"],),
    )
    conn.commit()
    return ids


def espera_erro(conn, erro, comando, params=None):
    with pytest.raises(erro):
        with conn.transaction():
            conn.execute(comando, params)


# 1. Migrations do zero e idempotentes ------------------------------------------------

def test_migrations_rodam_do_zero_e_rodar_de_novo_nao_faz_nada(banco_vazio):
    primeira = migrar(banco_vazio)
    assert primeira == [m.name for m in migrations_disponiveis()]

    with psycopg.connect(banco_vazio) as conn:
        antes = tabelas_publicas(conn)
    assert set(TABELAS) <= antes

    assert migrar(banco_vazio) == []
    with psycopg.connect(banco_vazio) as conn:
        assert tabelas_publicas(conn) == antes
        versoes = conn.execute("SELECT count(*) FROM db_migracoes").fetchone()[0]
    assert versoes == len(primeira)


def test_todas_as_tabelas_tem_extras_jsonb_e_nenhuma_tem_tenant(conn):
    for tabela in TABELAS:
        colunas = dict(
            conn.execute(
                "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = %s",
                (tabela,),
            ).fetchall()
        )
        assert colunas.get("extras") == "jsonb", tabela
        assert "tenant_id" not in colunas, tabela


# 2. copilot_agente: só leitura --------------------------------------------------------

def test_agente_le_todas_as_tabelas(conn):
    semear(conn)
    conn.execute("SET ROLE copilot_agente")
    for tabela in TABELAS:
        assert conn.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0] >= 1


@pytest.mark.parametrize(
    "comando",
    [
        "INSERT INTO produtos (codigo, nome) VALUES ('X', 'Novo')",
        "UPDATE produtos SET nome = 'Alterado'",
        "DELETE FROM itens_venda",
        "DROP TABLE estoque",
        "TRUNCATE vendas CASCADE",
        "CREATE TABLE gambiarra (id int)",
    ],
)
def test_agente_nao_escreve(conn, comando):
    semear(conn)
    conn.execute("SET ROLE copilot_agente")
    espera_erro(conn, errors.InsufficientPrivilege, comando)


def test_sincronizacoes_agente_le_e_conector_registra_sem_apagar(conn):
    conn.execute("SET ROLE copilot_conector")
    conn.execute(
        "INSERT INTO sincronizacoes (conector, origem, iniciada_em, terminada_em, verificada_em, status)"
        " VALUES ('planilha', '/dados', now(), now(), now(), 'ok')"
    )
    conn.execute("UPDATE sincronizacoes SET verificada_em = now()")
    espera_erro(conn, errors.InsufficientPrivilege, "DELETE FROM sincronizacoes")
    conn.commit()
    conn.execute("RESET ROLE")
    conn.execute("SET ROLE copilot_agente")
    assert conn.execute("SELECT count(*) FROM sincronizacoes").fetchone()[0] == 1
    espera_erro(conn, errors.InsufficientPrivilege, "UPDATE sincronizacoes SET status = 'erro'")


def test_agente_nao_le_tabela_de_controle(conn):
    conn.execute("SET ROLE copilot_agente")
    espera_erro(conn, errors.InsufficientPrivilege, "SELECT * FROM db_migracoes")


# 3. copilot_conector: lê e grava, mas não apaga nem altera estrutura -----------------

def test_conector_insere_e_atualiza(conn):
    ids = semear(conn)
    conn.execute("SET ROLE copilot_conector")
    novo = conn.execute(
        "INSERT INTO produtos (codigo, nome) VALUES ('P2', 'Boné') RETURNING id"
    ).fetchone()[0]
    conn.execute("UPDATE produtos SET preco_venda = 29.90 WHERE id = %s", (novo,))
    conn.execute(
        "UPDATE estoque SET quantidade_atual = 8 WHERE produto_id = %s", (ids["produto"],)
    )
    conn.commit()
    preco = conn.execute("SELECT preco_venda FROM produtos WHERE id = %s", (novo,)).fetchone()[0]
    assert float(preco) == 29.90


@pytest.mark.parametrize(
    "comando",
    [
        "DELETE FROM produtos",
        "DROP TABLE produtos",
        "TRUNCATE produtos CASCADE",
        "ALTER TABLE produtos ADD COLUMN gambiarra int",
        "CREATE TABLE gambiarra (id int)",
    ],
)
def test_conector_nao_apaga_nem_altera_estrutura(conn, comando):
    semear(conn)
    conn.execute("SET ROLE copilot_conector")
    espera_erro(conn, errors.InsufficientPrivilege, comando)


# 4 e 5. Integridade -----------------------------------------------------------------

@pytest.mark.parametrize(
    "tabela, colunas, valores",
    [
        ("produtos", "codigo, nome", "'P1', 'Repetido'"),
        ("clientes", "codigo, nome", "'C1', 'Repetido'"),
        ("vendedores", "codigo, nome", "'V1', 'Repetido'"),
        ("vendas", "numero, data_hora, valor_total", "'1001', now(), 1"),
    ],
)
def test_codigo_duplicado_e_recusado(conn, tabela, colunas, valores):
    semear(conn)
    espera_erro(conn, errors.UniqueViolation, f"INSERT INTO {tabela} ({colunas}) VALUES ({valores})")


def test_item_com_venda_inexistente_e_recusado(conn):
    ids = semear(conn)
    espera_erro(
        conn,
        errors.ForeignKeyViolation,
        "INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario) VALUES (999999, %s, 1, 1)",
        (ids["produto"],),
    )


def test_item_com_produto_inexistente_e_recusado(conn):
    ids = semear(conn)
    espera_erro(
        conn,
        errors.ForeignKeyViolation,
        "INSERT INTO itens_venda (venda_id, produto_id, quantidade, preco_unitario) VALUES (%s, 999999, 1, 1)",
        (ids["venda"],),
    )


def test_status_invalido_e_recusado(conn):
    espera_erro(
        conn,
        errors.CheckViolation,
        "INSERT INTO vendas (numero, data_hora, valor_total, status) VALUES ('X', now(), 1, 'perdida')",
    )
