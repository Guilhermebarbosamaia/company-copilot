#!/usr/bin/env python3
"""Regra 3: planilhas (.csv, .xlsx, .xls) só podem ser lidas ou copiadas dentro de fixtures/.

Planilhas fora de fixtures/ podem ser dados reais de clientes.
"""

import re

from _comum import bloquear, dentro_de, diretorio_atual, ler_entrada, raiz_projeto, resolver

# Caminho cujo nome tem ao menos um caractere antes da extensão (ignora ".csv" solto, ex. em grep).
PLANILHA = re.compile(r"""((?:[\w.~/\-*]*/)?[\w\-*][\w.\-*]*\.(?:csv|xlsx|xls))(?![\w])""", re.IGNORECASE)
MOTIVO = (
    "acesso a planilha fora de fixtures/ ({}). Planilhas fora de fixtures/ podem ser dados reais "
    "de clientes; use dados de teste em fixtures/."
)


def verificar(caminho: str, base, fixtures) -> None:
    if PLANILHA.fullmatch(caminho.strip()) and not dentro_de(resolver(caminho.strip(), base), fixtures):
        bloquear(MOTIVO.format(caminho))


def main() -> None:
    dados = ler_entrada()
    ferramenta = dados.get("tool_name")
    entrada = dados.get("tool_input", {})
    base = diretorio_atual(dados)
    fixtures = raiz_projeto() / "fixtures"

    if ferramenta == "Read":
        verificar(entrada.get("file_path", ""), base, fixtures)
    elif ferramenta == "Grep" and entrada.get("path"):
        verificar(entrada["path"], base, fixtures)
    elif ferramenta == "Bash":
        for m in PLANILHA.finditer(entrada.get("command", "")):
            verificar(m.group(1), base, fixtures)


if __name__ == "__main__":
    main()
