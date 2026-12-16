"""Recusa subir em produção com senha ou token de exemplo.

Em APP_ENV=production o agente não sobe se o token interno ou a senha do banco estiverem vazios,
forem os valores de exemplo do .env.example ("troque-...") ou se o token for curto demais.
Fora de produção (local, CI, testes) nada é conferido.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from urllib.parse import urlsplit

PREFIXO_EXEMPLO = "troque-"
TOKEN_MINIMO = 32


def _fraco(valor: str | None) -> bool:
    valor = (valor or "").strip()
    return not valor or valor.lower().startswith(PREFIXO_EXEMPLO)


def problemas(env: Mapping[str, str]) -> list[str]:
    """Lista o que impede subir em produção (vazia = pode subir)."""
    encontrados = []

    token = env.get("AGENTE_TOKEN", "")
    if _fraco(token):
        encontrados.append("AGENTE_TOKEN está vazio ou com o valor de exemplo")
    elif len(token.strip()) < TOKEN_MINIMO:
        encontrados.append(f"AGENTE_TOKEN tem menos de {TOKEN_MINIMO} caracteres")

    try:
        senha_banco = urlsplit(env.get("AGENTE_DATABASE_URL", "")).password
    except ValueError:
        senha_banco = None
    if _fraco(senha_banco):
        encontrados.append("a senha em AGENTE_DATABASE_URL (AGENTE_DB_PASSWORD) está vazia ou com o valor de exemplo")

    return encontrados


def conferir(env: Mapping[str, str] | None = None) -> None:
    """Em produção, levanta RuntimeError se houver segredo fraco. Chamada ao subir o serviço."""
    env = os.environ if env is None else env
    if env.get("APP_ENV", "").strip().lower() != "production":
        return
    encontrados = problemas(env)
    if encontrados:
        raise RuntimeError(
            "Agente não sobe em produção com segredo fraco: " + "; ".join(encontrados)
            + ". Gere valores novos no .env (ex.: openssl rand -hex 32)."
        )
