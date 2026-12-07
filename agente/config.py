"""Configuração do agente, lida do ambiente (.env via docker compose)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# Escolhido pelas evals de 07/12/2026: Haiku e Sonnet acertaram 22/22; o Haiku custa ~18x menos
# (~US$ 0,0005 por pergunta). Para um cliente que precise de mais, use AGENTE_MODELO=claude-sonnet-5-5.
MODELO_PADRAO = "claude-haiku-5-5"


def _int(nome: str, padrao: int) -> int:
    valor = os.environ.get(nome, "").strip()
    return int(valor) if valor else padrao


@dataclass(frozen=True)
class Config:
    modelo: str = field(default_factory=lambda: os.environ.get("AGENTE_MODELO") or MODELO_PADRAO)
    max_tokens: int = field(default_factory=lambda: _int("AGENTE_MAX_TOKENS", 8000))
    max_passos: int = field(default_factory=lambda: _int("AGENTE_MAX_PASSOS", 6))
    fuso: str = field(default_factory=lambda: os.environ.get("FUSO_CLIENTE") or "America/Sao_Paulo")
    prompt_cliente: str = field(default_factory=lambda: _ler_prompt_cliente(os.environ.get("AGENTE_PROMPT_CLIENTE")))


def _ler_prompt_cliente(caminho: str | None) -> str:
    """Complemento do prompt com o vocabulário e as regras do cliente (preenchido na tarefa 4)."""
    if not caminho:
        return ""
    arquivo = Path(caminho)
    if not arquivo.is_file():
        raise RuntimeError(f"AGENTE_PROMPT_CLIENTE aponta para um arquivo que não existe: {caminho}")
    return arquivo.read_text(encoding="utf-8").strip()
