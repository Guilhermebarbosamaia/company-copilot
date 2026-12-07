"""Conversão de textos de planilha (formato brasileiro) para valores do banco."""

from __future__ import annotations

import unicodedata
from datetime import datetime
from decimal import Decimal, InvalidOperation

FORMATOS_DATA = (
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)
VERDADEIRO = {"sim", "s", "true", "t", "1", "verdadeiro", "ativo", "x"}
FALSO = {"nao", "n", "false", "f", "0", "falso", "inativo"}
STATUS = {"concluida", "cancelada", "pendente"}


def sem_acento(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))


def normalizar_nome(texto: str) -> str:
    """'Preço de Venda ' -> 'preco_de_venda' (para comparar nomes de colunas e arquivos)."""
    base = sem_acento(str(texto)).strip().lower()
    for ch in " -./":
        base = base.replace(ch, "_")
    while "__" in base:
        base = base.replace("__", "_")
    return base.strip("_")


def para_decimal(texto: str) -> Decimal:
    """Aceita '49,90', '1.234,56', 'R$ 10,00', '49.90' e números vindos do Excel."""
    s = texto.strip().replace("R$", "").replace(" ", "").replace(" ", "")
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        valor = Decimal(s)
    except InvalidOperation:
        raise ValueError(f"número inválido: {texto!r}") from None
    if not valor.is_finite():
        raise ValueError(f"número inválido: {texto!r}")
    return valor


def para_data(texto: str) -> datetime:
    """Aceita dd/mm/aaaa (com ou sem hora) e o formato ISO que o Excel gera."""
    s = texto.strip()
    for formato in FORMATOS_DATA:
        try:
            return datetime.strptime(s, formato)
        except ValueError:
            continue
    raise ValueError(f"data inválida: {texto!r} (use dd/mm/aaaa)")


def para_booleano(texto: str) -> bool:
    s = sem_acento(texto).strip().lower()
    if s in VERDADEIRO:
        return True
    if s in FALSO:
        return False
    raise ValueError(f"valor sim/não inválido: {texto!r}")


def para_status(texto: str) -> str:
    s = sem_acento(texto).strip().lower()
    if s not in STATUS:
        raise ValueError(f"status inválido: {texto!r} (use concluída, cancelada ou pendente)")
    return s


def para_texto(texto: str) -> str:
    return texto.strip()
