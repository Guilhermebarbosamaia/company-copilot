"""Leitura de planilhas CSV e Excel como texto (a conversão de tipos fica para depois)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from conectores.planilha.conversao import NumeroNativo

EXTENSOES = {".csv", ".xlsx"}


def ler(caminho: Path) -> pd.DataFrame:
    """Lê todas as células como texto, sem transformar vazio em NaN.

    Números nativos do Excel viram NumeroNativo, para não serem confundidos com texto digitado."""
    if caminho.suffix.lower() == ".xlsx":
        df = pd.read_excel(caminho, dtype=object, keep_default_na=False)
    else:
        df = _ler_csv(caminho)
    # dtype=object: o tipo texto do pandas trocaria NumeroNativo por str comum.
    linhas = [[_celula(v) for v in linha] for linha in df.itertuples(index=False, name=None)]
    return pd.DataFrame(linhas, columns=[str(c).strip() for c in df.columns], dtype=object)


def _celula(valor) -> str:
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return NumeroNativo(valor)
    return str(valor).strip()


def _ler_csv(caminho: Path) -> pd.DataFrame:
    ultimo_erro: Exception | None = None
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            # sep=None detecta ; ou , sozinho (planilhas brasileiras costumam usar ;)
            return pd.read_csv(
                caminho, dtype=str, keep_default_na=False, sep=None, engine="python", encoding=encoding
            )
        except UnicodeDecodeError as e:
            ultimo_erro = e
    raise ValueError(f"não consegui ler {caminho.name}: {ultimo_erro}")
