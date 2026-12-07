"""Leitura de planilhas CSV e Excel como texto (a conversão de tipos fica para depois)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

EXTENSOES = {".csv", ".xlsx"}


def ler(caminho: Path) -> pd.DataFrame:
    """Lê todas as células como texto, sem transformar vazio em NaN."""
    if caminho.suffix.lower() == ".xlsx":
        df = pd.read_excel(caminho, dtype=str, keep_default_na=False)
    else:
        df = _ler_csv(caminho)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.apply(lambda col: col.map(lambda v: str(v).strip()))
    return df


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
