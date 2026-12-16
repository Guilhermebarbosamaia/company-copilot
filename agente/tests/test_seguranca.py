import pytest

from agente import seguranca

TOKEN_FORTE = "a" * 32
URL_FORTE = "postgresql://copilot_agente:senha-gerada-forte@postgres:5432/company_copilot"


def env(**extra):
    return {"APP_ENV": "production", "AGENTE_TOKEN": TOKEN_FORTE, "AGENTE_DATABASE_URL": URL_FORTE, **extra}


def test_producao_com_segredos_fortes_sobe():
    seguranca.conferir(env())


@pytest.mark.parametrize("token", ["", "   ", "troque-este-token", "TROQUE-este-token-bem-comprido-com-32-chars", "curto"])
def test_producao_recusa_token_fraco(token):
    with pytest.raises(RuntimeError, match="AGENTE_TOKEN"):
        seguranca.conferir(env(AGENTE_TOKEN=token))


@pytest.mark.parametrize("url", [
    "postgresql://copilot_agente:troque-esta-senha@postgres:5432/company_copilot",
    "postgresql://copilot_agente:@postgres:5432/company_copilot",
    "postgresql://copilot_agente@postgres:5432/company_copilot",
    "",
])
def test_producao_recusa_senha_do_banco_fraca(url):
    with pytest.raises(RuntimeError, match="AGENTE_DB_PASSWORD"):
        seguranca.conferir(env(AGENTE_DATABASE_URL=url))


def test_mensagem_lista_todos_os_problemas_sem_mostrar_valores():
    with pytest.raises(RuntimeError) as erro:
        seguranca.conferir(env(AGENTE_TOKEN="troque-este-token",
                               AGENTE_DATABASE_URL="postgresql://u:troque-esta-senha@h/db"))
    mensagem = str(erro.value)
    assert "AGENTE_TOKEN" in mensagem and "AGENTE_DB_PASSWORD" in mensagem
    assert "troque-esta-senha" not in mensagem


@pytest.mark.parametrize("ambiente", ["local", "testing", "", None])
def test_fora_de_producao_nao_confere(ambiente):
    valores = {"AGENTE_TOKEN": "troque-este-token", "AGENTE_DATABASE_URL": ""}
    if ambiente is not None:
        valores["APP_ENV"] = ambiente
    seguranca.conferir(valores)
