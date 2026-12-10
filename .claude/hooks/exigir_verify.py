#!/usr/bin/env python3
"""Hook Stop: não encerra o turno com código alterado depois do último `make verify` que passou.

`make verify` grava .verify-ok ao terminar com sucesso. Se algum arquivo de código alterado
(git status) for mais novo que ele, o turno continua com o pedido de rodar `make verify`.
Para não entrar em laço, só cobra uma vez seguida (stop_hook_active).
"""

import subprocess

from _comum import bloquear, ler_entrada, raiz_projeto

MARCA = ".verify-ok"
SEM_TESTE = (".md",)  # documentação não exige verify
MOTIVO = ("há código alterado depois do último `make verify` que passou ({}). "
          "Rode `make verify` e corrija até passar antes de encerrar.")


def alterados(raiz) -> list[str]:
    try:
        r = subprocess.run(["git", "status", "--porcelain", "-uall"], cwd=raiz,
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
    arquivos = []
    for linha in r.stdout.splitlines():
        caminho = linha[3:].split(" -> ")[-1].strip('"')
        if not caminho.endswith(SEM_TESTE) and caminho != MARCA:
            arquivos.append(caminho)
    return arquivos


def main() -> None:
    dados = ler_entrada()
    if dados.get("stop_hook_active"):
        return
    raiz = raiz_projeto()
    marca = raiz / MARCA
    limite = marca.stat().st_mtime if marca.exists() else 0
    novos = [a for a in alterados(raiz) if (raiz / a).exists() and (raiz / a).stat().st_mtime > limite]
    if novos:
        bloquear(MOTIVO.format(", ".join(novos[:5]) + (" …" if len(novos) > 5 else "")))


if __name__ == "__main__":
    main()
