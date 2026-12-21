"""Sincronização periódica dos conectores (RF06). MVP: pasta de planilhas.

Uso:
    python -m conectores.sincronizador [--pasta /dados] [--intervalo 15] [--mapeamento arq.json] [--uma-vez]

Variáveis (usadas quando o argumento não é passado):
    CONECTOR_DATABASE_URL (ou DATABASE_URL), SINC_PASTA, SINC_INTERVALO_MINUTOS, SINC_MAPEAMENTO, FUSO_CLIENTE

A cada intervalo, calcula a assinatura dos arquivos da pasta. Se nada mudou desde a última
importação, só marca verificada_em; se mudou, importa (upsert: reimportar não duplica) e grava
uma linha em `sincronizacoes`. Grava sempre com o papel copilot_conector, que não apaga nada.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from conectores.planilha.importador import FUSO_PADRAO, Mapeamento, importar
from conectores.planilha.leitura import EXTENSOES

log = logging.getLogger("conectores.sincronizador")

CONECTOR = "planilha"
MAX_DETALHES = 20_000


@dataclass
class Sincronizacao:
    status: str  # ok | com_rejeicoes | erro | sem_mudancas
    inseridas: int = 0
    atualizadas: int = 0
    rejeitadas: int = 0
    detalhes: str = ""
    avisos: list[str] = field(default_factory=list)


def assinar(pasta: Path) -> str:
    """Impressão digital do conteúdo das planilhas da pasta (nome + bytes de cada arquivo)."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FileNotFoundError(f"pasta {pasta} não existe")
    h = hashlib.sha256()
    for arquivo in sorted(p for p in pasta.iterdir() if p.is_file() and p.suffix.lower() in EXTENSOES):
        h.update(arquivo.name.encode())
        h.update(b"\0")
        h.update(hashlib.sha256(arquivo.read_bytes()).digest())
    return h.hexdigest()


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def sincronizar(
    conn: psycopg.Connection,
    pasta: str | Path,
    mapeamento: Mapeamento | dict | None = None,
    fuso: str = FUSO_PADRAO,
    forcar: bool = False,
) -> Sincronizacao:
    """Uma rodada: importa se os arquivos mudaram e registra em `sincronizacoes`."""
    pasta = Path(pasta)
    origem = str(pasta)
    iniciada = _agora()
    try:
        assinatura = assinar(pasta)
    except OSError as e:
        return _registrar(conn, origem, iniciada, None, Sincronizacao("erro", detalhes=str(e)))

    ultima = conn.execute(
        """SELECT id, assinatura FROM sincronizacoes
           WHERE conector = %s AND origem = %s AND status <> 'erro'
           ORDER BY id DESC LIMIT 1""",
        (CONECTOR, origem),
    ).fetchone()
    if ultima and ultima[1] == assinatura and not forcar:
        conn.execute("UPDATE sincronizacoes SET verificada_em = %s WHERE id = %s", (_agora(), ultima[0]))
        conn.commit()
        return Sincronizacao("sem_mudancas")

    try:
        relatorio = importar(conn, pasta, mapeamento, fuso=fuso)
    except Exception as e:  # mapeamento inválido, banco fora do ar no meio etc.
        conn.rollback()
        return _registrar(conn, origem, iniciada, assinatura, Sincronizacao("erro", detalhes=f"{type(e).__name__}: {e}"))

    rejeitadas = len(relatorio.rejeicoes)
    resultado = Sincronizacao(
        "com_rejeicoes" if rejeitadas else "ok",
        inseridas=relatorio.inseridas,
        atualizadas=relatorio.atualizadas,
        rejeitadas=rejeitadas,
        detalhes=relatorio.texto(),
        avisos=relatorio.avisos,
    )
    return _registrar(conn, origem, iniciada, assinatura, resultado)


def _registrar(conn, origem: str, iniciada: datetime, assinatura: str | None, r: Sincronizacao) -> Sincronizacao:
    terminada = _agora()
    conn.execute(
        """INSERT INTO sincronizacoes (conector, origem, iniciada_em, terminada_em, verificada_em, assinatura,
                                       status, inseridas, atualizadas, rejeitadas, detalhes)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (CONECTOR, origem, iniciada, terminada, terminada, assinatura, r.status,
         r.inseridas, r.atualizadas, r.rejeitadas, r.detalhes[:MAX_DETALHES]),
    )
    conn.commit()
    return r


def rodar_uma_vez(url: str, pasta: Path, mapeamento: Mapeamento, fuso: str) -> Sincronizacao:
    with psycopg.connect(url) as conn:
        conn.execute("SET ROLE copilot_conector")
        conn.commit()
        r = sincronizar(conn, pasta, mapeamento, fuso)
    if r.status == "sem_mudancas":
        log.info("%s: sem mudanças", pasta)
    else:
        log.info("%s: %s | %d inseridas, %d atualizadas, %d rejeitadas",
                 pasta, r.status, r.inseridas, r.atualizadas, r.rejeitadas)
        for aviso in r.avisos:
            log.warning("%s", aviso)
        if r.status == "erro":
            log.error("%s", r.detalhes)
    return r


def main(argv: list[str] | None = None, dormir=time.sleep) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="python -m conectores.sincronizador", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--pasta", type=Path, default=os.environ.get("SINC_PASTA") or None)
    parser.add_argument("--intervalo", type=float, default=float(os.environ.get("SINC_INTERVALO_MINUTOS") or 15),
                        help="minutos entre as rodadas (padrão 15)")
    parser.add_argument("--mapeamento", type=Path, default=os.environ.get("SINC_MAPEAMENTO") or None)
    parser.add_argument("--fuso", default=os.environ.get("FUSO_CLIENTE") or FUSO_PADRAO)
    parser.add_argument("--uma-vez", action="store_true", help="roda uma rodada e sai")
    args = parser.parse_args(argv)

    url = os.environ.get("CONECTOR_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        print("Defina CONECTOR_DATABASE_URL (ou DATABASE_URL).", file=sys.stderr)
        return 2
    if args.pasta is None:
        print("Informe --pasta ou SINC_PASTA.", file=sys.stderr)
        return 2
    if args.intervalo <= 0:
        print("--intervalo precisa ser maior que zero.", file=sys.stderr)
        return 2
    mapeamento = Mapeamento.de_arquivo(args.mapeamento) if args.mapeamento else Mapeamento()

    while True:
        try:
            r = rodar_uma_vez(url, args.pasta, mapeamento, args.fuso)
        except psycopg.Error as e:  # banco fora do ar, papel sem login antes do `make migrar`...
            log.error("não consegui sincronizar: %s", e)
            r = Sincronizacao("erro", detalhes=str(e))
        if args.uma_vez:
            return 1 if r.status == "erro" else 0
        dormir(args.intervalo * 60)


if __name__ == "__main__":
    sys.exit(main())
