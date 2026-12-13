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


def test_painel_roda_as_migrations_do_laravel_ao_subir():
    # Sem as tabelas do painel não há login nem `painel:usuario` numa instalação nova.
    entrypoint = (RAIZ / "painel" / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
    linhas = [l.strip() for l in entrypoint.splitlines() if not l.strip().startswith("#")]
    migrate = next((i for i, l in enumerate(linhas) if l.startswith("php artisan migrate --force")), None)
    assert migrate is not None, "entrypoint do painel não roda `php artisan migrate --force`"
    assert migrate < linhas.index('exec "$@"'), "o migrate precisa rodar antes de subir o servidor"


def test_healthcheck_do_painel_usa_rota_up():
    compose = (RAIZ / "docker-compose.yml").read_text(encoding="utf-8")
    bloco_painel = compose.split("\n  painel:")[1].split("\n  postgres:")[0]
    assert "localhost:8000/up" in bloco_painel
