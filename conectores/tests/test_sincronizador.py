"""Sincronização periódica (RF06): importa quando a pasta muda, registra cada rodada e não duplica."""

import shutil

import psycopg
import pytest
from psycopg import errors

from conectores.sincronizador import assinar, main, sincronizar


@pytest.fixture
def pasta(tmp_path, exemplo):
    destino = tmp_path / "dados"
    shutil.copytree(exemplo, destino)
    return destino


def registros(leitura):
    return leitura.execute(
        "SELECT status, inseridas, atualizadas, rejeitadas, assinatura, verificada_em, terminada_em"
        " FROM sincronizacoes ORDER BY id"
    ).fetchall()


def contagens(leitura):
    return {t: leitura.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("produtos", "vendas", "itens_venda")}


def test_primeira_rodada_importa_e_registra(conector, leitura, pasta):
    r = sincronizar(conector, pasta)
    # a planilha de exemplo tem erros de propósito (fixtures/planilha_exemplo/LEIAME.md)
    assert r.status == "com_rejeicoes" and r.inseridas > 0 and r.rejeitadas > 0
    [(status, inseridas, atualizadas, rejeitadas, assinatura, *_)] = registros(leitura)
    assert (status, inseridas, atualizadas, rejeitadas) == (r.status, r.inseridas, r.atualizadas, r.rejeitadas)
    assert assinatura == assinar(pasta)
    assert contagens(leitura)["produtos"] > 0


def test_sem_mudancas_nao_reimporta_nem_cria_linha(conector, leitura, pasta):
    sincronizar(conector, pasta)
    antes = contagens(leitura)
    [primeira] = registros(leitura)

    r = sincronizar(conector, pasta)

    assert r.status == "sem_mudancas"
    [depois] = registros(leitura)
    assert depois[:5] == primeira[:5]
    assert depois[5] > primeira[5]  # verificada_em andou
    assert contagens(leitura) == antes


def test_arquivo_alterado_reimporta_sem_duplicar(conector, leitura, pasta):
    sincronizar(conector, pasta)
    antes = contagens(leitura)
    vendedores = pasta / "vendedores.csv"
    vendedores.write_bytes(vendedores.read_bytes() + b"\n")  # muda os bytes, não os dados

    r = sincronizar(conector, pasta)

    assert r.status in ("ok", "com_rejeicoes") and r.inseridas == 0 and r.atualizadas > 0
    assert len(registros(leitura)) == 2
    assert contagens(leitura) == antes


def test_forcar_reimporta_mesmo_sem_mudancas(conector, leitura, pasta):
    sincronizar(conector, pasta)
    assert sincronizar(conector, pasta, forcar=True).status != "sem_mudancas"
    assert len(registros(leitura)) == 2


def test_pasta_inexistente_registra_erro(conector, leitura, tmp_path):
    r = sincronizar(conector, tmp_path / "nao_existe")
    assert r.status == "erro" and "não existe" in r.detalhes
    [(status, *_)] = registros(leitura)
    assert status == "erro"


def test_erro_nao_conta_como_ultima_importacao(conector, leitura, pasta):
    """Depois de um erro, a mesma pasta é importada de novo em vez de dar 'sem mudanças'."""
    conector.execute(
        "INSERT INTO sincronizacoes (conector, origem, iniciada_em, terminada_em, verificada_em, assinatura, status)"
        " VALUES ('planilha', %s, now(), now(), now(), %s, 'erro')",
        (str(pasta), assinar(pasta)),
    )
    conector.commit()
    assert sincronizar(conector, pasta).status != "sem_mudancas"


def test_assinatura_ignora_arquivos_que_nao_sao_planilha(pasta):
    antes = assinar(pasta)
    (pasta / "LEIA-ME.txt").write_text("anotação", encoding="utf-8")
    (pasta / "mapeamento.json").write_text("{}", encoding="utf-8")
    assert assinar(pasta) == antes


def test_agente_le_e_conector_nao_apaga_sincronizacoes(banco, conector, pasta):
    sincronizar(conector, pasta)
    with psycopg.connect(banco) as conn:
        conn.execute("SET ROLE copilot_agente")
        assert conn.execute("SELECT count(*) FROM sincronizacoes").fetchone()[0] == 1
    with pytest.raises(errors.InsufficientPrivilege):
        conector.execute("DELETE FROM sincronizacoes")
    conector.rollback()


def test_main_uma_vez(monkeypatch, banco, leitura, pasta):
    monkeypatch.setenv("CONECTOR_DATABASE_URL", banco)
    assert main(["--pasta", str(pasta), "--uma-vez"]) == 0
    assert len(registros(leitura)) == 1
    assert main(["--pasta", str(pasta / "nao_existe"), "--uma-vez"]) == 1


def test_main_repete_no_intervalo(monkeypatch, banco, leitura, pasta):
    monkeypatch.setenv("CONECTOR_DATABASE_URL", banco)
    esperas = []

    def dormir(segundos):
        esperas.append(segundos)
        if len(esperas) == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        main(["--pasta", str(pasta), "--intervalo", "0.5"], dormir=dormir)
    assert esperas == [30.0, 30.0]
    assert [r[0] for r in registros(leitura)] == ["com_rejeicoes"]  # 2ª rodada: sem mudanças


@pytest.mark.parametrize("argv", [[], ["--pasta", "/x", "--intervalo", "0"]])
def test_main_valida_argumentos(monkeypatch, banco, argv):
    monkeypatch.setenv("CONECTOR_DATABASE_URL", banco)
    monkeypatch.delenv("SINC_PASTA", raising=False)
    assert main(argv) == 2
