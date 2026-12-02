"""Testes dos hooks PreToolUse em .claude/hooks/.

Cada teste roda o script como o Claude Code roda: JSON da ferramenta no stdin.
Código de saída 2 = bloqueado; 0 = permitido.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / ".claude" / "hooks"
BLOQUEADO, PERMITIDO = 2, 0


@pytest.fixture
def projeto(tmp_path):
    for pasta in ("fixtures", "agente/tests", "painel"):
        (tmp_path / pasta).mkdir(parents=True)
    return tmp_path


def rodar(script, ferramenta, entrada, projeto, cwd=None, env_extra=None):
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    env["CLAUDE_PROJECT_DIR"] = str(projeto)
    env.update(env_extra or {})
    dados = {"tool_name": ferramenta, "tool_input": entrada, "cwd": str(cwd or projeto)}
    r = subprocess.run(
        [sys.executable, str(HOOKS / script)],
        input=json.dumps(dados), capture_output=True, text=True, env=env, timeout=30,
    )
    return r.returncode, r.stderr


def bash(script, comando, projeto, **kw):
    return rodar(script, "Bash", {"command": comando}, projeto, **kw)


def repo_git(pasta, branch):
    def g(*a):
        subprocess.run(["git", *a], cwd=pasta, check=True, capture_output=True)

    g("init", "-q", "-b", branch)
    g("config", "user.email", "teste@example.com")
    g("config", "user.name", "Teste")
    return g


# --- Regra 1: git push para main --------------------------------------------

PUSH = "bloquear_push_main.py"


@pytest.mark.parametrize("comando", [
    "git push origin main",
    "git push origin main --force-with-lease",
    "git push -u origin HEAD:main",
    "git push --force origin +main",
    "git push origin refs/heads/main",
    "cd painel && git push origin main",
    "git -C . push origin feature/x:main",
])
def test_push_para_main_bloqueado(projeto, comando):
    codigo, erro = bash(PUSH, comando, projeto)
    assert codigo == BLOQUEADO
    assert "main" in erro


def test_push_sem_refspec_estando_na_main_bloqueado(projeto):
    repo_git(projeto, "main")
    assert bash(PUSH, "git push", projeto)[0] == BLOQUEADO


@pytest.mark.parametrize("comando", [
    "git push origin feature/calendario",
    "git push -u origin feature/main-menu",
    "git status && git log --oneline",
    "echo 'git push origin main'",
])
def test_push_para_outras_branches_permitido(projeto, comando):
    assert bash(PUSH, comando, projeto)[0] == PERMITIDO


def test_push_sem_refspec_em_branch_de_feature_permitido(projeto):
    repo_git(projeto, "feature/x")
    assert bash(PUSH, "git push", projeto)[0] == PERMITIDO


# --- Regra 2: .env no git ----------------------------------------------------

ENV_GIT = "bloquear_env_git.py"


@pytest.mark.parametrize("comando", [
    "git add .env",
    "git add -f .env",
    "git add painel/.env docs/",
    "git add .env.local",
    "git commit .env -m 'config'",
    "git add -f .",
])
def test_add_ou_commit_com_env_bloqueado(projeto, comando):
    assert bash(ENV_GIT, comando, projeto)[0] == BLOQUEADO


def test_commit_com_env_no_indice_bloqueado(projeto):
    g = repo_git(projeto, "feature/x")
    (projeto / ".env").write_text("DB_PASSWORD=segredo\n")
    g("add", "-f", ".env")
    codigo, erro = bash(ENV_GIT, "git commit -m 'teste'", projeto)
    assert codigo == BLOQUEADO
    assert ".env" in erro


@pytest.mark.parametrize("comando", [
    "git add .env.example",
    "git add docs/ painel/app",
    "git add .",
    "git commit -m 'adiciona .env.example'",
])
def test_add_ou_commit_sem_env_permitido(projeto, comando):
    repo_git(projeto, "feature/x")
    assert bash(ENV_GIT, comando, projeto)[0] == PERMITIDO


# --- Regra 3: planilhas fora de fixtures/ -------------------------------------

PLANILHAS = "bloquear_planilhas.py"


@pytest.mark.parametrize("caminho", [
    "/home/alguem/Downloads/vendas_cliente.xlsx",
    "dados/estoque.csv",
    "../clientes.xls",
])
def test_leitura_de_planilha_fora_de_fixtures_bloqueada(projeto, caminho):
    assert rodar(PLANILHAS, "Read", {"file_path": caminho}, projeto)[0] == BLOQUEADO


@pytest.mark.parametrize("comando", [
    "cp ~/Downloads/vendas.xlsx fixtures/",
    "head -5 /tmp/relatorio.csv",
    "python -c \"import pandas; pandas.read_excel('/srv/cliente/estoque.xlsx')\"",
    "cat fixtures/../segredo.csv",
])
def test_bash_com_planilha_fora_de_fixtures_bloqueado(projeto, comando):
    assert bash(PLANILHAS, comando, projeto)[0] == BLOQUEADO


def test_leitura_de_planilha_em_fixtures_permitida(projeto):
    caminho = str(projeto / "fixtures" / "vendas_teste.csv")
    assert rodar(PLANILHAS, "Read", {"file_path": caminho}, projeto)[0] == PERMITIDO


@pytest.mark.parametrize("comando", [
    "head -5 fixtures/vendas_teste.csv",
    "cp fixtures/a.xlsx fixtures/b.xlsx",
    "grep -rn '\\.csv' conectores/",
    "pytest conectores",
])
def test_bash_sem_planilha_real_permitido(projeto, comando):
    assert bash(PLANILHAS, comando, projeto)[0] == PERMITIDO


def test_leitura_de_codigo_permitida(projeto):
    assert rodar(PLANILHAS, "Read", {"file_path": str(projeto / "agente/main.py")}, projeto)[0] == PERMITIDO


# --- Regra 4: SQL de escrita em agente/ ----------------------------------------

SQL = "bloquear_sql_escrita_agente.py"


@pytest.mark.parametrize("codigo", [
    'sql = "INSERT INTO vendas (numero) VALUES (1)"\n',
    'cur.execute("update produtos set preco_venda = 0")\n',
    "q = '''\n  DELETE FROM estoque WHERE tenant_id = %s\n'''\n",
    'x = f"DROP TABLE {tabela}"\n',
    'ALTER = "ALTER TABLE vendas ADD COLUMN x int"\n',
    'limpar = "TRUNCATE vendas"\n',
])
def test_write_com_sql_de_escrita_no_agente_bloqueado(projeto, codigo):
    entrada = {"file_path": str(projeto / "agente/ferramentas.py"), "content": codigo}
    codigo_saida, erro = rodar(SQL, "Write", entrada, projeto)
    assert codigo_saida == BLOQUEADO
    assert "só leitura" in erro


def test_edit_com_sql_de_escrita_no_agente_bloqueado(projeto):
    entrada = {
        "file_path": "agente/sql.py",
        "old_string": "SELECT 1",
        "new_string": "query = 'DELETE FROM vendas'",
    }
    assert rodar(SQL, "Edit", entrada, projeto)[0] == BLOQUEADO


@pytest.mark.parametrize("arquivo, codigo", [
    ("agente/ferramentas.py", 'sql = "SELECT nome, preco_venda FROM produtos LIMIT 50"\n'),
    ("agente/ferramentas.py", "# nunca usamos INSERT INTO aqui\ndef top(): return []\n"),
    ("agente/textos.py", 'aviso = "Posso deletar? Não: só consulto, não faço update de dados."\n'),
    ("agente/tests/test_sql_recusado.py", 'def test_recusa():\n    assert recusa("DROP TABLE vendas")\n'),
    ("agente/test_guarda.py", 'CASOS = ["DELETE FROM vendas", "INSERT INTO x VALUES (1)"]\n'),
    ("conectores/carga.py", 'sql = "INSERT INTO vendas (numero) VALUES (%s)"\n'),
    ("painel/app/Models/Venda.php", '<?php $q = "DELETE FROM vendas";\n'),
])
def test_write_sem_sql_de_escrita_ou_fora_do_agente_permitido(projeto, arquivo, codigo):
    entrada = {"file_path": str(projeto / arquivo), "content": codigo}
    assert rodar(SQL, "Write", entrada, projeto)[0] == PERMITIDO


# --- Regra 5: pytest com ANTHROPIC_API_KEY -------------------------------------

PYTEST = "bloquear_pytest_com_chave.py"


@pytest.mark.parametrize("comando", [
    "ANTHROPIC_API_KEY=sk-ant-123 pytest",
    "export ANTHROPIC_API_KEY=sk-ant-123 && python -m pytest agente",
    "docker compose exec -e ANTHROPIC_API_KEY=sk-ant-123 agente pytest",
])
def test_pytest_com_chave_na_linha_bloqueado(projeto, comando):
    codigo, erro = bash(PYTEST, comando, projeto)
    assert codigo == BLOQUEADO
    assert "mock" in erro


def test_pytest_com_chave_no_ambiente_da_sessao_bloqueado(projeto):
    env = {"ANTHROPIC_API_KEY": "sk-ant-123"}
    assert bash(PYTEST, "pytest tests/hooks", projeto, env_extra=env)[0] == BLOQUEADO


def test_pytest_no_container_com_chave_no_dotenv_bloqueado(projeto):
    (projeto / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-123\n")
    assert bash(PYTEST, "docker compose exec agente pytest evals/", projeto)[0] == BLOQUEADO


@pytest.mark.parametrize("comando", [
    "pytest",
    "pytest tests/hooks",
    "ANTHROPIC_API_KEY= pytest agente",
    "docker compose exec agente pytest",
    "echo $ANTHROPIC_API_KEY",
])
def test_pytest_sem_chave_permitido(projeto, comando):
    (projeto / ".env").write_text("ANTHROPIC_API_KEY=\n")
    assert bash(PYTEST, comando, projeto)[0] == PERMITIDO


def test_chave_esvaziada_na_linha_ou_no_container_permitida(projeto):
    (projeto / ".env").write_text("ANTHROPIC_API_KEY=sk-ant-123\n")
    env = {"ANTHROPIC_API_KEY": "sk-ant-123"}
    assert bash(PYTEST, "ANTHROPIC_API_KEY= pytest", projeto, env_extra=env)[0] == PERMITIDO
    assert bash(PYTEST, "env -u ANTHROPIC_API_KEY pytest", projeto, env_extra=env)[0] == PERMITIDO
    assert bash(PYTEST, "docker compose exec -e ANTHROPIC_API_KEY= agente pytest", projeto)[0] == PERMITIDO
    assert bash(PYTEST, "make verify", projeto, env_extra=env)[0] == PERMITIDO
