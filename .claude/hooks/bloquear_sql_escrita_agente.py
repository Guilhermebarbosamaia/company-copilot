#!/usr/bin/env python3
"""Regra 4: código em agente/ não pode conter SQL de escrita em strings (o agente é só leitura).

Exceção: arquivos de teste (agente/tests/, test_*.py, *_test.py), que precisam desse SQL
para verificar justamente que ele é recusado.
"""

import io
import re
import tokenize
from pathlib import Path

from _comum import bloquear, dentro_de, diretorio_atual, ler_entrada, raiz_projeto, resolver

OBJETOS = r"(?:table|view|schema|database|index|function|role|user|policy|sequence|trigger|type|extension|materialized\s+view)"
SQL_ESCRITA = re.compile(
    r"(?i:\binsert\s+into\b)"
    r"|(?i:\bupdate\s+[\w.\"]+\s+set\b)"
    r"|(?i:\bdelete\s+from\b)"
    rf"|(?i:\bdrop\s+{OBJETOS}\b)"
    rf"|(?i:\balter\s+{OBJETOS}\b)"
    r"|\bTRUNCATE\b|(?i:\btruncate\s+table\b)"
)
STRING_REGEX = re.compile(r"(?s)(\"\"\"|'''|\"|')(.*?)(?<!\\)\1")
MOTIVO = (
    "SQL de escrita ({}) em {}. O agente é só leitura (regra 1 do CLAUDE.md); "
    "só os conectores escrevem. Testes que verificam a recusa desse SQL ficam em agente/tests/."
)


def eh_teste(relativo: Path) -> bool:
    return "tests" in relativo.parts or relativo.name.startswith("test_") or relativo.stem.endswith("_test")


def strings_python(codigo: str) -> list[str]:
    try:
        tipos = {tokenize.STRING}
        if hasattr(tokenize, "FSTRING_MIDDLE"):
            tipos.add(tokenize.FSTRING_MIDDLE)
        return [t.string for t in tokenize.generate_tokens(io.StringIO(codigo).readline) if t.type in tipos]
    except (tokenize.TokenError, SyntaxError, IndentationError):
        # Trecho de Edit pode não ser Python completo: cai para regex.
        return [m.group(2) for m in STRING_REGEX.finditer(codigo)]


def textos_novos(ferramenta: str, entrada: dict) -> list[str]:
    if ferramenta == "Write":
        return [entrada.get("content", "")]
    if ferramenta == "Edit":
        return [entrada.get("new_string", "")]
    if ferramenta == "MultiEdit":
        return [e.get("new_string", "") for e in entrada.get("edits", [])]
    return []


def main() -> None:
    dados = ler_entrada()
    ferramenta = dados.get("tool_name")
    entrada = dados.get("tool_input", {})
    textos = textos_novos(ferramenta, entrada)
    if not textos:
        return

    agente = raiz_projeto() / "agente"
    caminho = resolver(entrada.get("file_path", ""), diretorio_atual(dados))
    if not dentro_de(caminho, agente):
        return
    relativo = caminho.relative_to(agente)
    if eh_teste(relativo):
        return

    for texto in textos:
        if caminho.suffix == ".sql":
            trechos = [texto]
        elif caminho.suffix == ".py":
            trechos = strings_python(texto)
        else:
            trechos = [m.group(2) for m in STRING_REGEX.finditer(texto)]
        for trecho in trechos:
            achado = SQL_ESCRITA.search(trecho)
            if achado:
                bloquear(MOTIVO.format(achado.group(0).strip(), f"agente/{relativo}"))


if __name__ == "__main__":
    main()
