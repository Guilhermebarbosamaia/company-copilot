#!/usr/bin/env python3
"""Regra 1: nada de `git push` para a branch main (direto, via origin main, HEAD:main...)."""

from _comum import analisar_git, bloquear, diretorio_atual, git, ler_entrada, segmentos, separar_ambiente

# Opções de `git push` que consomem o próximo argumento.
OPCOES_COM_VALOR = {"--repo", "-o", "--push-option", "--receive-pack", "--exec"}
ALVOS_MAIN = {"main", "refs/heads/main"}
MOTIVO = "git push para a branch main é proibido. Use uma branch de feature e abra um PR."


def branch_atual(diretorio) -> str:
    return git(diretorio, "symbolic-ref", "--short", "HEAD")


def main() -> None:
    dados = ler_entrada()
    if dados.get("tool_name") != "Bash":
        return
    cwd = diretorio_atual(dados)
    for seg in segmentos(dados.get("tool_input", {}).get("command", "")):
        _, resto = separar_ambiente(seg)
        g = analisar_git(resto, cwd)
        if not g or g[0] != "push":
            continue
        _, args, diretorio = g
        opcoes = [a for a in args if a.startswith("-")]
        posicionais, pular = [], False
        for a in args:
            if pular:
                pular = False
            elif a in OPCOES_COM_VALOR:
                pular = True
            elif not a.startswith("-"):
                posicionais.append(a)

        if {"--all", "--mirror", "--branches"} & set(opcoes):
            bloquear(MOTIVO + " (--all/--mirror incluem main)")

        refspecs = posicionais[1:]  # o primeiro posicional é o remoto
        if not refspecs:
            if branch_atual(diretorio) == "main":
                bloquear(MOTIVO + " (você está na branch main)")
            continue
        for ref in refspecs:
            destino = ref.lstrip("+").split(":")[-1]
            if destino in ALVOS_MAIN:
                bloquear(MOTIVO)
            if ":" not in ref and ref.lstrip("+") == "HEAD" and branch_atual(diretorio) == "main":
                bloquear(MOTIVO + " (HEAD aponta para main)")


if __name__ == "__main__":
    main()
