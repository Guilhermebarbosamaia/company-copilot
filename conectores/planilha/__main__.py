"""Uso: python -m conectores.planilha <pasta-ou-arquivo> [--mapeamento clientes/<nome>/mapeamento.json]

Conecta em DATABASE_URL e grava com o papel copilot_conector (insere e atualiza, nunca apaga).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

from conectores.planilha.importador import FUSO_PADRAO, Mapeamento, importar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m conectores.planilha", description=__doc__)
    parser.add_argument("caminho", type=Path, help="arquivo .csv/.xlsx ou pasta com as planilhas")
    parser.add_argument("--mapeamento", type=Path, help="JSON com nomes de arquivos e colunas do cliente")
    parser.add_argument("--fuso", default=FUSO_PADRAO, help=f"fuso das datas da planilha (padrão {FUSO_PADRAO})")
    args = parser.parse_args(argv)

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("Defina DATABASE_URL.", file=sys.stderr)
        return 1
    if not args.caminho.exists():
        print(f"Não encontrei {args.caminho}.", file=sys.stderr)
        return 1
    mapeamento = Mapeamento.de_arquivo(args.mapeamento) if args.mapeamento else Mapeamento()

    with psycopg.connect(url) as conn:
        conn.execute("SET ROLE copilot_conector")
        relatorio = importar(conn, args.caminho, mapeamento, fuso=args.fuso)
    print(relatorio.texto())
    return 0


if __name__ == "__main__":
    sys.exit(main())
