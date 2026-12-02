#!/usr/bin/env python3
"""Regra 2: `git add`/`git commit` nunca podem incluir .env (segredos). .env.example é permitido."""

from pathlib import PurePosixPath

from _comum import analisar_git, bloquear, diretorio_atual, git, ler_entrada, segmentos, separar_ambiente

MOTIVO = "o arquivo {} contém segredos e não pode ir para o git. Use .env.example para documentar variáveis."
ABRANGENTES = {".", "-A", "--all", ":/", "*"}


def eh_env(caminho: str) -> bool:
    nome = PurePosixPath(caminho).name
    return nome == ".env" or (nome.startswith(".env.") and nome != ".env.example")


def main() -> None:
    dados = ler_entrada()
    if dados.get("tool_name") != "Bash":
        return
    cwd = diretorio_atual(dados)
    for seg in segmentos(dados.get("tool_input", {}).get("command", "")):
        _, resto = separar_ambiente(seg)
        g = analisar_git(resto, cwd)
        if not g or g[0] not in ("add", "commit", "stage"):
            continue
        sub, args, diretorio = g

        for a in args:
            if not a.startswith("-") and eh_env(a):
                bloquear(MOTIVO.format(a))

        if sub in ("add", "stage"):
            forcado = bool({"-f", "--force"} & set(args))
            if forcado and ABRANGENTES & set(args):
                bloquear("git add --force com '.'/-A ignora o .gitignore e pegaria o .env. Liste os arquivos explicitamente.")
            continue

        # commit: confere o que já está no índice e, com -a, o que está rastreado.
        preparados = git(diretorio, "diff", "--cached", "--name-only").splitlines()
        if {"-a", "--all"} & set(args) or any(a.startswith("-") and not a.startswith("--") and "a" in a[1:] and a[1:].isalpha() for a in args):
            preparados += git(diretorio, "ls-files", "--modified").splitlines()
        for arquivo in preparados:
            if eh_env(arquivo):
                bloquear(MOTIVO.format(arquivo) + " Remova do índice com: git restore --staged " + arquivo)


if __name__ == "__main__":
    main()
