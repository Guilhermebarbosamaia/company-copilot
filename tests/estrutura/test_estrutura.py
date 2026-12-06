"""Regras de estrutura do repositório. Rodam no host (leem arquivos fora dos containers)."""

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TABELAS = ["produtos", "clientes", "vendedores", "vendas", "itens_venda", "estoque"]


def test_migrations_do_laravel_nao_tocam_tabelas_de_negocio():
    pasta = RAIZ / "painel" / "database" / "migrations"
    arquivos = list(pasta.glob("*.php"))
    assert arquivos, f"nenhuma migration do Laravel encontrada em {pasta}"
    padrao = re.compile(r"Schema::\w+\(\s*['\"](\w+)['\"]")
    tocadas = {t for a in arquivos for t in padrao.findall(a.read_text(encoding="utf-8"))}
    assert tocadas, "o padrão não encontrou nenhuma tabela; o teste não está verificando nada"
    assert not tocadas & set(TABELAS), f"Laravel mexe em tabelas de negócio: {tocadas & set(TABELAS)}"


def test_healthcheck_do_painel_usa_rota_up():
    compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    bloco_painel = compose.split("\n  painel:")[1].split("\n  postgres:")[0]
    assert "localhost:8000/up" in bloco_painel
